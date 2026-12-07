"""
Writes test case workbooks (.xlsx) in the layout the import reads: one tab per service, a summary card in rows 1-9,
the header in row 10 and the cases from row 11, section headings as rows without a Test ID.

build_template() is the empty workbook QAs fill in; build_export() is a project's cases, with a run's results.
A workbook from either can be imported again.
"""

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .results import BLOCKED, BUILTIN, EXECUTED, FAILED, NOT_RUN, PASSED

HEADER_ROW = 10
FIRST_CASE_ROW = 11
LAST_ROW = 2000

COLUMNS = [
    ("Test ID", 9),
    ("Title", 40),
    ("Description", 40),
    ("Category", 12),
    ("Automation", 12),
    ("Precondition", 30),
    ("Steps to Reproduce", 45),
    ("Expected Result", 40),
    ("Test Result", 16),
    ("Remark", 30),
    ("Assigned QA", 18),
    ("Smoke Set", 11),
]
COL = {name: index + 1 for index, (name, _) in enumerate(COLUMNS)}


HEADER_FILL = PatternFill("solid", fgColor="A03A43")
HEADER_FONT = Font(bold=True, color="FFFFFF")
SECTION_FILL = PatternFill("solid", fgColor="F3E6E7")
CARD_FONT = Font(bold=True)

INSTRUCTIONS = [
    ("Service tabs", "One tab per service (for example Unlink Device). The tab name becomes the service name."),
    ("Sample tab", "An example to copy from: it is not imported. Rename New Service, or copy it for more services."),
    ("Where", "Row 10 is the header; write test cases from row 11 down. Rows 1-9 are the summary."),
    ("Test ID", "A plain number: 1, 2, 3 ... Only rows with a number are test cases. Keep each number once per tab."),
    ("Section titles", "To group cases, write a heading in Title and leave Test ID empty."),
    ("Title", "A short name for the test case. Required."),
    ("Category", "Choose from the list (the workspace's severities). When a case fails it becomes the bug's severity."),
    ("Automation", "Yes or No."),
    ("Test Result", "Choose from the list. Leave it empty for cases not run yet."),
    ("Assigned QA", "Optional: the QA who runs the case. Names are matched to eagleup members on import."),
    ("Smoke Set", "Yes for cases in the smoke set."),
    ("Import", "In eagleup: Project → QA → Test cases → Import from Excel. Importing again updates cases by Test ID."),
]


def _safe_title(name, used):
    """An Excel tab name: at most 31 characters, none of []:*?/\\, and unique in the workbook."""
    title = re.sub(r"[\[\]:*?/\\]", " ", name).strip()[:31] or "Service"
    candidate, n = title, 2
    while candidate.lower() in used:
        suffix = f" ({n})"
        candidate = title[: 31 - len(suffix)] + suffix
        n += 1
    used.add(candidate.lower())
    return candidate


def _result_labels(scheme):
    """The result labels a QA picks from, the not-run ones last."""
    return [label for _, label, kind in scheme.values if kind != NOT_RUN] + [
        label for _, label, kind in scheme.values if kind == NOT_RUN
    ]


def _results_range(scheme):
    """Where the Instructions tab lists the result labels: the Test Result dropdown reads them from there."""
    first = len(INSTRUCTIONS) + 7
    return f"Instructions!$C${first}:$C${first + len(_result_labels(scheme)) - 1}"


def _instructions_sheet(workbook, scheme):
    sheet = workbook.active
    sheet.title = "Instructions"
    sheet["B2"] = "Test case workbook: how to fill it in"
    sheet["B2"].font = Font(bold=True, size=14)
    for offset, (label, text) in enumerate(INSTRUCTIONS, start=4):
        sheet.cell(row=offset, column=2, value=label).font = CARD_FONT
        sheet.cell(row=offset, column=3, value=text).alignment = Alignment(wrap_text=True, vertical="top")
    row = len(INSTRUCTIONS) + 6
    sheet.cell(row=row, column=2, value="Test Result values").font = CARD_FONT
    for offset, label in enumerate(_result_labels(scheme), start=row + 1):
        sheet.cell(row=offset, column=3, value=label)
    sheet.column_dimensions["B"].width = 20
    sheet.column_dimensions["C"].width = 100


def _service_sheet(workbook, title, scheme):
    sheet = workbook.create_sheet(title)
    id_col = get_column_letter(COL["Test ID"])
    result_col = get_column_letter(COL["Test Result"])
    ids = f"{id_col}{FIRST_CASE_ROW}:{id_col}{LAST_ROW}"
    results = f"{result_col}{FIRST_CASE_ROW}:{result_col}{LAST_ROW}"

    def count(label):
        escaped = label.replace('"', '""')
        return f'=COUNTIFS({ids},">0",{results},"{escaped}")'

    def total(kinds):
        labels = [label for _, label, kind in scheme.values if kind in kinds]
        return "=" + ("+".join(count(label)[1:] for label in labels) or "0")

    card = [
        ("Total Test Cases", f'=COUNTIF({ids},">0")'),
        ("Executed Test Cases", total({PASSED, FAILED, EXECUTED})),
        ("Blocked Test Cases", total({BLOCKED})),
    ] + [(label, count(label)) for _, label, kind in scheme.values if kind in (PASSED, FAILED, EXECUTED)]
    sheet["B1"] = "Results"
    sheet["B1"].font = CARD_FONT
    for offset, (label, formula) in enumerate(card, start=2):
        sheet.cell(row=offset, column=2, value=label)
        sheet.cell(row=offset, column=3, value=formula)

    for index, (name, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=HEADER_ROW, column=index, value=name)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = f"C{FIRST_CASE_ROW}"

    for column, options in (
        ("Category", '"' + ",".join(name.replace(",", " ") for _, name in scheme.categories) + '"'),
        ("Automation", '"Yes,No"'),
        ("Test Result", _results_range(scheme)),
        ("Smoke Set", '"Yes,No"'),
    ):
        letter = get_column_letter(COL[column])
        validation = DataValidation(type="list", formula1=options, allow_blank=True)
        validation.error = f"Choose a {column} from the list."
        validation.showErrorMessage = True
        sheet.add_data_validation(validation)
        validation.add(f"{letter}{FIRST_CASE_ROW}:{letter}{LAST_ROW}")
    return sheet


def _write_rows(sheet, rows):
    """rows: ("section", name) or ("case", {column name: value})."""
    for row_number, (kind, data) in enumerate(rows, start=FIRST_CASE_ROW):
        if kind == "section":
            cell = sheet.cell(row=row_number, column=COL["Title"], value=data)
            cell.font = CARD_FONT
            for col in range(1, len(COLUMNS) + 1):
                sheet.cell(row=row_number, column=col).fill = SECTION_FILL
            continue
        for column, value in data.items():
            if value not in (None, ""):
                cell = sheet.cell(row=row_number, column=COL[column], value=value)
                cell.alignment = Alignment(wrap_text=True, vertical="top")


def _save(workbook):
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def build_template(scheme=None):
    """
    The empty workbook, with one example service tab filled in to copy from. scheme: the project's result values
    (the built-in ones when left out).
    """
    scheme = scheme or BUILTIN
    workbook = Workbook()
    _instructions_sheet(workbook, scheme)
    sheet = _service_sheet(workbook, "Sample", scheme)
    _write_rows(
        sheet,
        [
            ("section", "Search"),
            (
                "case",
                {
                    "Test ID": 1,
                    "Title": "Search a customer by phone number",
                    "Description": "A registered phone number finds the customer.",
                    "Category": "Major",
                    "Automation": "No",
                    "Precondition": "Signed in as a branch user",
                    "Steps to Reproduce": "1. Open Search\n2. Enter a registered phone number\n3. Press Search",
                    "Expected Result": "The customer's details are shown.",
                    "Smoke Set": "Yes",
                },
            ),
            (
                "case",
                {
                    "Test ID": 2,
                    "Title": "Search with an unregistered number",
                    "Category": "Minor",
                    "Automation": "No",
                    "Steps to Reproduce": "1. Open Search\n2. Enter 0900000000\n3. Press Search",
                    "Expected Result": 'The message "Customer not found" is shown.',
                },
            ),
        ],
    )
    _service_sheet(workbook, "New Service", scheme)
    return _save(workbook)


def _pct(part, whole):
    return round(part * 100 / whole, 1) if whole else 0.0


def _tracker_sheet(workbook, report):
    """Overall_Tracker: one row per service with its totals, remark and QA, as the workbook had it."""
    sheet = workbook.create_sheet("Overall_Tracker")
    headers = [
        ("S/N", 6), ("Service Name", 30), ("Total Test Case", 14), ("Executed Test Case", 16),
        ("Passed + Pass/remark", 18), ("Failed", 9), ("Blocked", 9), ("N/A", 8), ("Deferred", 10),
        ("Not Started", 12), ("Remark", 30), ("Assigned QA", 24),
    ]  # fmt: skip
    for col, (name, width) in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=col, value=name)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        sheet.column_dimensions[get_column_letter(col)].width = width
    summary, names = report["summary"], report["qa_names"]
    keys = ["total", "executed", "passed", "failed", "blocked", "not_applicable", "deferred", "not_run"]
    for n, service in enumerate(summary["services"], start=1):
        qa = ", ".join(names.get(q, "") for q in service["qa_ids"] if names.get(q))
        values = [n, service["name"], *[service[k] for k in keys], report["remarks"].get(service["service_id"], ""), qa]
        for col, value in enumerate(values, start=1):
            sheet.cell(row=n + 1, column=col, value=value)
    totals_row = len(summary["services"]) + 2
    for col, key in enumerate(keys, start=3):
        cell = sheet.cell(row=totals_row, column=col, value=summary["totals"][key])
        cell.font = CARD_FONT
    sheet.freeze_panes = "C2"


def _report_sheet(workbook, report, scheme):
    """Test Report: the totals with their rates, the QA table and the blocked root causes, as values."""
    sheet = workbook.create_sheet("Test Report")
    t = report["summary"]["totals"]
    total = t["total"]
    not_ready = t["blocked"] + t["deferred"]
    sheet["B2"] = report["title"]
    sheet["B2"].font = Font(bold=True, size=14)
    rows = [
        ("Total Number of Test Cases", total, 100.0),
        ("Test Cases Executed", t["executed"], _pct(t["executed"], total)),
        ("Test Cases Passed (Combined)", t["passed"], t["pass_rate"]),
        ("Test Cases Failed", t["failed"], _pct(t["failed"], total)),
        ("Test Cases Blocked", t["blocked"], _pct(t["blocked"], total)),
        ("Not Applicable (N/A)", t["not_applicable"], _pct(t["not_applicable"], total)),
        ("Test Cases Deferred", t["deferred"], _pct(t["deferred"], total)),
        ("Not Started (Remaining)", t["not_run"], _pct(t["not_run"], total)),
        ("Not Ready for Test (Blocked + Deferred)", not_ready, _pct(not_ready, total)),
        ("Quality Gate Clearance (Passed / Total)", t["passed"], _pct(t["passed"], total)),
    ]  # fmt: skip
    sheet["B4"], sheet["C4"], sheet["D4"] = "Release metrics", "Count", "%"
    for cell in (sheet["B4"], sheet["C4"], sheet["D4"]):
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for offset, (label, count, pct) in enumerate(rows, start=5):
        sheet.cell(row=offset, column=2, value=label)
        sheet.cell(row=offset, column=3, value=count)
        sheet.cell(row=offset, column=4, value=pct)
    start = len(rows) + 7
    reasons = t["blocked_reasons"]
    blocked = [(f"{scheme.label(key)}: {description}", reasons.get(key, 0)) for key, description in _blocked(scheme)]
    sheet.cell(row=start, column=2, value="Blocked root cause").font = CARD_FONT
    for offset, (label, count) in enumerate(blocked, start=start + 1):
        sheet.cell(row=offset, column=2, value=label)
        sheet.cell(row=offset, column=3, value=count)
        sheet.cell(row=offset, column=4, value=_pct(count, t["blocked"]))
    main_row = start + len(blocked) + 2
    main = max(blocked, key=lambda item: item[1]) if blocked else ("", 0)
    if main[1]:
        sheet.cell(row=main_row, column=2, value="Main root cause").font = CARD_FONT
        sheet.cell(row=main_row, column=3, value=main[0])
    qa_start = main_row + 3
    for col, name in enumerate(["Assigned QA", "Total", "Executed", "Passed", "Failed", "Blocked", "Not Started"], 2):
        cell = sheet.cell(row=qa_start, column=col, value=name)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for offset, row in enumerate(report["summary"]["qa"], start=qa_start + 1):
        name = report["qa_names"].get(row["assigned_qa_id"] or "", "") or "Not assigned"
        for col, value in enumerate(
            [name, row["total"], row["executed"], row["passed"], row["failed"], row["blocked"], row["not_run"]], 2
        ):
            sheet.cell(row=offset, column=col, value=value)
    sheet.column_dimensions["B"].width = 42
    for letter in "CDEFGH":
        sheet.column_dimensions[letter].width = 13


def _blocked(scheme):
    """The blocked result values: (key, what blocks the case)."""
    return [(key, scheme.descriptions.get(key) or "Blocked") for key in scheme.keys(BLOCKED)]


def build_export(services, report=None, scheme=None):
    """
    services: [(service name, rows)], the rows made by export_rows(). report (optional): the run's summary, to add
    the Overall_Tracker and Test Report tabs (the import skips both). Returns the .xlsx bytes.
    """
    scheme = scheme or BUILTIN
    workbook = Workbook()
    _instructions_sheet(workbook, scheme)
    if report is not None:
        _report_sheet(workbook, report, scheme)
        _tracker_sheet(workbook, report)
    used = {"instructions", "sample", "overall_tracker", "test report"}
    for name, rows in services:
        sheet = _service_sheet(workbook, _safe_title(name, used), scheme)
        _write_rows(sheet, rows)
    return _save(workbook)


def export_rows(cases, sections, results, qa_names, scheme=None):
    """
    The rows of one service tab. cases are ordered; sections maps id → name; results maps case id → result row
    (or is empty when no run is chosen); qa_names maps user id → name.
    """
    scheme = scheme or BUILTIN
    rows = []
    current = None
    for case in cases:
        if case.section_id != current:
            current = case.section_id
            if current and current in sections:
                rows.append(("section", sections[current]))
        result = results.get(case.id)
        value = result.result if result else ""
        rows.append(
            (
                "case",
                {
                    "Test ID": case.number,
                    "Title": case.title,
                    "Description": case.description,
                    "Category": scheme.category_label(case.category),
                    "Automation": "Yes" if case.automation else "No",
                    "Precondition": case.precondition,
                    "Steps to Reproduce": case.steps,
                    "Expected Result": case.expected_result,
                    "Test Result": scheme.label(value) if value and scheme.kind(value) != NOT_RUN else "",
                    "Remark": result.remark if result else "",
                    "Assigned QA": qa_names.get(result.assigned_qa_id, "") if result else "",
                    "Smoke Set": "Yes" if case.is_smoke else "",
                },
            )
        )
    return rows
