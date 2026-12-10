"""
The one-time move of an ELST test case workbook (.xlsx) into QA test management.

parse_workbook reads the file and reports what it found, without saving anything.
apply_import saves the services, sections and cases (and, if asked, the results as a test run).
Importing the same file again updates the cases, matched by service and Test ID, and adds no duplicates.
"""

import re
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from plane.db.models import QaResult, QaSection, QaService, QaTestCase, QaTestResult, QaTestRun

from .results import BUILTIN, add_result, empty_counts, parse_result_label

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_SHEETS = 100
MAX_ROWS_PER_SHEET = 5000
MAX_COLUMNS = 40
HEADER_SEARCH_ROWS = 25

# tabs the workbook's script builds or that hold no test cases
SKIPPED_TABS = {"instructions", "test report", "overall_tracker", "qa_tracker", "blocked_tracker", "sample"}

# header text (lower case, single spaces) → field
HEADERS = {
    "test id": "test_id",
    "title": "title",
    "description": "description",
    "category": "category",
    "priority": "category",
    "automation": "automation",
    "precondition": "precondition",
    "preconditions": "precondition",
    "steps to reproduce": "steps",
    "step to reproduce": "steps",
    "steps": "steps",
    "test steps": "steps",
    "expected result": "expected_result",
    "expected results": "expected_result",
    "test result": "result",
    "remark": "remark",
    "remarks": "remark",
    "assigned qa": "assigned_qa",
    "smoke test result": "smoke_result",
    "smoke set": "smoke_set",
    "smoke": "smoke_set",
}

# summary card labels (rows above the header) → counts key
CARD_LABELS = {
    "total test cases": "total",
    "executed test cases": "executed",
    "blocked test cases": "blocked",
    "failed": "failed",
}


CASE_FIELDS = [
    "title",
    "description",
    "category",
    "automation",
    "precondition",
    "steps",
    "expected_result",
    "is_smoke",
    "section_id",
    "sort_order",
]


class ImportFileError(Exception):
    """The file cannot be read as a test case workbook."""


@dataclass
class ParsedCase:
    number: int
    row: int
    title: str
    section: str = ""
    description: str = ""
    category: str = ""
    automation: bool = False
    precondition: str = ""
    steps: str = ""
    expected_result: str = ""
    result: str = QaResult.NOT_EXECUTED
    remark: str = ""
    assigned_qa: str = ""
    is_smoke: bool = False


@dataclass
class ParsedTab:
    tab: str
    name: str
    columns: list = field(default_factory=list)
    sections: list = field(default_factory=list)
    cases: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    qa_names: list = field(default_factory=list)

    def counts(self):
        with_result = sum(1 for c in self.cases if c.result != QaResult.NOT_EXECUTED)
        return {"cases": len(self.cases), "with_result": with_result, "sections": len(self.sections)}


@dataclass
class ParsedWorkbook:
    tabs: list = field(default_factory=list)
    skipped_tabs: list = field(default_factory=list)

    def qa_names(self):
        names = {}
        for tab in self.tabs:
            for case in tab.cases:
                qa = case.assigned_qa or (tab.qa_names[0] if len(tab.qa_names) == 1 else "")
                if qa:
                    names[qa] = names.get(qa, 0) + 1
        return [{"name": name, "cases": n} for name, n in sorted(names.items())]

    def as_preview(self):
        return {
            "services": [
                {
                    "tab": tab.tab,
                    "name": tab.name,
                    "columns": tab.columns,
                    "warnings": tab.warnings,
                    "qa_names": tab.qa_names,
                    **tab.counts(),
                }
                for tab in self.tabs
            ],
            "skipped_tabs": self.skipped_tabs,
            "qa_names": self.qa_names(),
            "totals": {
                "services": len(self.tabs),
                "cases": sum(len(t.cases) for t in self.tabs),
                "with_result": sum(t.counts()["with_result"] for t in self.tabs),
                "warnings": sum(len(t.warnings) for t in self.tabs),
            },
        }


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).replace("\r\n", "\n").strip()


def _key(value):
    return " ".join(_text(value).split()).lower()


def _service_name(tab):
    """Onboarding → Onboarding, Unlink_Device → Unlink Device, Add_another_Account → Add Another Account."""
    words = [w for w in re.split(r"[_\s]+", tab.strip()) if w]
    return " ".join(w[:1].upper() + w[1:] for w in words)[:255] or tab[:255]


def _case_number(value):
    """The Test ID as a whole number, or None. 7, 7.0 and "7" are all 7."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() and value > 0 else None
    text = _text(value)
    if re.fullmatch(r"\d+(\.0+)?", text):
        number = int(float(text))
        return number if number > 0 else None
    return None


def _find_header(rows):
    """The index and column map of the header row: the first row holding both Title and Test Result."""
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        columns = {}
        for col, value in enumerate(row):
            name = HEADERS.get(_key(value))
            if name and name not in columns:
                columns[name] = col
        if "title" in columns and "result" in columns:
            # some tabs leave the Test ID header cell empty: the ID is then the column left of Title
            if "test_id" not in columns and columns["title"] > 0:
                columns["test_id"] = columns["title"] - 1
            return index, columns
    return None, None


def _summary_card(rows, header_index):
    card = {}
    for row in rows[:header_index]:
        for col, value in enumerate(row[:-1]):
            key = CARD_LABELS.get(_key(value))
            if key and key not in card:
                number = row[col + 1]
                if isinstance(number, (int, float)) and not isinstance(number, bool):
                    card[key] = int(number)
    return card


def _parse_tab(tab, rows, qa_names, scheme=None):
    header_index, columns = _find_header(rows)
    if header_index is None:
        return None
    parsed = ParsedTab(tab=tab, name=_service_name(tab), columns=sorted(columns.keys()), qa_names=qa_names)
    unknown_results = {}
    unknown_categories = [0]

    def cell(row, name):
        col = columns.get(name)
        return _text(row[col]) if col is not None and col < len(row) else ""

    def build_case(row, row_number, number, section):
        result_text = cell(row, "result")
        result = parse_result_label(result_text, scheme)
        remark = cell(row, "remark")
        if result is None:
            unknown_results[result_text] = unknown_results.get(result_text, 0) + 1
            result = QaResult.NOT_EXECUTED
            remark = (f"Result in the file: {result_text}\n" + remark).strip()
        category_text = re.sub(r"^\d+\.\s*", "", _key(cell(row, "category")))
        category = (scheme or BUILTIN).parse_category(category_text)
        if category_text and not category:
            unknown_categories[0] += 1
        return ParsedCase(
            number=number,
            row=row_number,
            title=(cell(row, "title") or cell(row, "description") or f"Test case {number}")[:500],
            section=section,
            description=cell(row, "description"),
            category=category,
            automation=_key(cell(row, "automation")) in ("yes", "y", "true", "automated"),
            precondition=cell(row, "precondition"),
            steps=cell(row, "steps"),
            expected_result=cell(row, "expected_result"),
            result=result,
            remark=remark,
            assigned_qa=cell(row, "assigned_qa")[:255],
            is_smoke=bool(cell(row, "smoke_result")) or _key(cell(row, "smoke_set")) in ("yes", "y", "true"),
        )

    first_row = {}
    duplicates = []
    skipped_rows = []
    section = ""
    for row_number, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        if not any(_text(v) for v in row):
            continue
        id_col = columns.get("test_id")
        raw_id = row[id_col] if id_col is not None and id_col < len(row) else None
        number = _case_number(raw_id)
        if number is None:
            id_text = _text(raw_id)
            has_details = any(cell(row, f) for f in ("description", "steps", "expected_result", "result"))
            heading = cell(row, "title") or id_text
            if id_text.startswith("#") or has_details or not heading:
                # an Excel error (#REF!) in Test ID, or a case row without a number: not counted, as in the workbook
                skipped_rows.append(row_number)
            else:
                # a section heading: Title filled in (or the heading typed in Test ID) and nothing else
                section = " ".join(heading.split())[:500]
                parsed.sections.append(section)
            continue
        case = build_case(row, row_number, number, section)
        if number in first_row:
            duplicates.append((case, first_row[number]))
            continue
        first_row[number] = row_number
        parsed.cases.append(case)

    # a repeated Test ID gets the next free number, so no case is lost
    next_number = max(first_row.keys(), default=0)
    for case, first in duplicates:
        next_number += 1
        parsed.warnings.append(
            f"Test ID {case.number} is used twice (rows {first} and {case.row}); the second became {next_number}."
        )
        case.number = next_number
        parsed.cases.append(case)
    if skipped_rows:
        shown = ", ".join(str(r) for r in skipped_rows[:8]) + (" …" if len(skipped_rows) > 8 else "")
        parsed.warnings.append(f"{len(skipped_rows)} rows skipped: the Test ID is not a number (rows {shown}).")
    for text, n in unknown_results.items():
        parsed.warnings.append(f'{n} results are not a known value ("{text}"): imported as Not Executed.')
    if unknown_categories[0]:
        names = ", ".join(name for _, name in (scheme or BUILTIN).categories)
        parsed.warnings.append(f"{unknown_categories[0]} categories are not one of {names}: left empty.")
    if "smoke_result" in columns:
        parsed.warnings.append("Has a Smoke Test Result column: cases with a smoke result join the smoke set.")

    # compare with the tab's own summary card (rows 1-9); the rows win
    counts = empty_counts()
    for case in parsed.cases:
        add_result(counts, case.result, 1, scheme)
    counted = {
        "total": counts["total"],
        "executed": counts["executed"],
        "blocked": counts["blocked"],
        "failed": counts["failed"],
    }
    labels = {"total": "cases", "executed": "executed", "blocked": "blocked", "failed": "failed"}
    for key, value in _summary_card(rows, header_index).items():
        if value != counted[key]:
            parsed.warnings.append(
                f"The summary says {value} {labels[key]}; the rows say {counted[key]}. The rows are used."
            )
    return parsed


def _tracker_qa_names(rows):
    """Overall_Tracker: the Assigned QA names for each service tab."""
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        keys = [_key(v) for v in row]
        if "service name" in keys and "assigned qa" in keys:
            name_col, qa_col = keys.index("service name"), keys.index("assigned qa")
            names = {}
            for data in rows[index + 1 :]:
                tab = _text(data[name_col]) if name_col < len(data) else ""
                qa = _text(data[qa_col]) if qa_col < len(data) else ""
                if tab and qa:
                    names[tab] = [n.strip() for n in re.split(r"[,;\n]", qa) if n.strip()]
            return names
    return {}


def _read_rows(sheet):
    rows = []
    for row in sheet.iter_rows(max_row=MAX_ROWS_PER_SHEET, max_col=MAX_COLUMNS, values_only=True):
        rows.append(list(row))
    return rows


def parse_workbook(file, scheme=None):
    """
    Read an uploaded .xlsx. scheme: the project's result values, to read its own result labels (the built-in ones
    when left out). Raises ImportFileError when it is not a readable workbook.
    """
    from openpyxl import load_workbook

    size = getattr(file, "size", None)
    if size is not None and size > MAX_FILE_BYTES:
        raise ImportFileError("The file is larger than 20 MB.")
    try:
        workbook = load_workbook(file, read_only=True, data_only=True)
    except Exception as e:
        raise ImportFileError("The file could not be read as an Excel workbook (.xlsx).") from e
    try:
        sheets = workbook.worksheets[:MAX_SHEETS]
        tracker = next((s for s in sheets if _key(s.title) == "overall_tracker"), None)
        qa_names = _tracker_qa_names(_read_rows(tracker)) if tracker is not None else {}
        parsed = ParsedWorkbook()
        for sheet in sheets:
            title = sheet.title
            if title.startswith("_") or _key(title) in SKIPPED_TABS:
                parsed.skipped_tabs.append(title)
                continue
            tab = _parse_tab(title, _read_rows(sheet), qa_names.get(title, []), scheme)
            if tab is None:
                parsed.skipped_tabs.append(title)
            else:
                parsed.tabs.append(tab)
    finally:
        workbook.close()
    if not parsed.tabs:
        raise ImportFileError("No service tabs were found: a tab needs a header row with Title and Test Result.")
    return parsed


@transaction.atomic
def apply_import(project, actor, parsed, *, module, tracker, include_tabs=None, names=None, qa_users=None, run_name=""):
    """
    Save the parsed workbook into one module of the project (a workbook is one module).
    include_tabs: the tab names to import (all when None). names: tab → service name.
    qa_users: workbook QA name → user id. run_name: when set, the file's results become that test run.
    Returns counts of what was created and updated.
    """
    names = names or {}
    qa_users = qa_users or {}
    stats = {"services_created": 0, "services_updated": 0, "cases_created": 0, "cases_updated": 0, "results": 0}
    run = None
    if run_name:
        run = QaTestRun.objects.create(
            project=project,
            module=module,
            tracker=tracker,
            name=run_name[:255],
            scope=QaTestRun.Scope.ALL,
            status=QaTestRun.Status.ACTIVE,
            started_at=timezone.now(),
            created_by=actor,
        )
    next_service_order = (
        QaService.objects.filter(module=module, tracker=tracker).aggregate(m=Max("sort_order"))["m"] or 0
    ) + 1000
    common = {"project_id": project.id, "workspace_id": project.workspace_id}
    for tab in parsed.tabs:
        if include_tabs is not None and tab.tab not in include_tabs:
            continue
        name = (names.get(tab.tab) or tab.name).strip()[:255] or tab.name
        service = (
            QaService.objects.filter(module=module, tracker=tracker, source_tab=tab.tab).first()
            or QaService.objects.filter(module=module, tracker=tracker, name__iexact=name).first()
        )
        if service is None:
            service = QaService.objects.create(
                project=project,
                module=module,
                tracker=tracker,
                name=name,
                source_tab=tab.tab,
                sort_order=next_service_order,
                created_by=actor,
            )
            next_service_order += 1000
            stats["services_created"] += 1
        else:
            service.source_tab = tab.tab
            fields = ["source_tab", "updated_at"]
            # a name typed on the import screen renames the service (unless another service has it)
            if (
                names.get(tab.tab)
                and name != service.name
                and not QaService.objects.filter(module=module, tracker=tracker, name__iexact=name)
                .exclude(pk=service.pk)
                .exists()
            ):
                service.name = name
                fields.append("name")
            service.save(update_fields=fields)
            stats["services_updated"] += 1

        sections = {s.name: s for s in QaSection.objects.filter(service=service)}
        for order, section_name in enumerate(tab.sections):
            if section_name not in sections:
                sections[section_name] = QaSection.objects.create(
                    project=project, service=service, name=section_name, sort_order=(order + 1) * 1000, created_by=actor
                )
        existing = {c.number: c for c in QaTestCase.objects.filter(service=service)}
        saved = {}
        to_create, to_update = [], []
        for order, item in enumerate(tab.cases):
            values = {
                "title": item.title,
                "description": item.description,
                "category": item.category,
                "automation": item.automation,
                "precondition": item.precondition,
                "steps": item.steps,
                "expected_result": item.expected_result,
                "is_smoke": item.is_smoke,
                "section_id": sections[item.section].id if item.section in sections else None,
                "sort_order": (order + 1) * 1000,
            }
            case = existing.get(item.number)
            if case is None:
                case = QaTestCase(service=service, number=item.number, created_by=actor, **common, **values)
                to_create.append(case)
            else:
                for key, value in values.items():
                    setattr(case, key, value)
                case.updated_by = actor
                to_update.append(case)
            saved[item.number] = case
        QaTestCase.objects.bulk_create(to_create, batch_size=1000)
        if to_update:
            QaTestCase.objects.bulk_update(to_update, CASE_FIELDS + ["updated_by"], batch_size=1000)
        stats["cases_created"] += len(to_create)
        stats["cases_updated"] += len(to_update)

        if run is not None:
            fallback_qa = tab.qa_names[0] if len(tab.qa_names) == 1 else ""
            now = timezone.now()
            rows = []
            for item in tab.cases:
                executed = item.result != QaResult.NOT_EXECUTED
                rows.append(
                    QaTestResult(
                        run=run,
                        case=saved[item.number],
                        result=item.result,
                        remark=item.remark,
                        assigned_qa_id=qa_users.get(item.assigned_qa or fallback_qa),
                        executed_by=actor if executed else None,
                        executed_at=now if executed else None,
                        created_by=actor,
                        **common,
                    )
                )
            QaTestResult.objects.bulk_create(rows, batch_size=1000)
            stats["results"] += sum(1 for r in rows if r.result != QaResult.NOT_EXECUTED)
    if run is not None:
        stats["run_id"] = str(run.id)
    return stats
