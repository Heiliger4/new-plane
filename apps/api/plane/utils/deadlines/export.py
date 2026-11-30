"""Delay cases for audits: a CSV of every decision, or an Excel workbook with a Cases sheet and a History sheet."""

# Python imports
import csv
import io

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import DelayCaseStatus, DelayCategory, DelayDecision


STATUS_LABELS = dict(DelayCaseStatus.choices)
CATEGORY_LABELS = dict(DelayCategory.choices)

HISTORY_HEADERS = [
    "Work item",
    "Title",
    "Developer",
    "Teamspace",
    "Missed deadline",
    "Case status",
    "When",
    "Step",
    "Decision",
    "By",
    "Acting as",
    "Comment",
    "Justification",
    "Category",
]
CASE_HEADERS = [
    "Work item",
    "Title",
    "Developer",
    "Teamspace",
    "Missed deadline",
    "Days late",
    "Status",
    "Waiting on",
    "Category",
    "Justification",
    "Sent back",
    "Opened",
    "Justified",
    "Closed",
]


def _when(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M") if value else ""


def history_rows(cases):
    from .serialize import developer_teamspace, role_label

    decisions = (
        DelayDecision.objects.filter(case__in=cases).select_related("case").order_by("case__created_at", "created_at")
    )
    teamspaces = {}
    for row in decisions.iterator(chunk_size=500):
        case = row.case
        if case.id not in teamspaces:
            teamspaces[case.id] = developer_teamspace(case)
        teamspace = teamspaces[case.id]
        yield [
            case.issue_identifier,
            case.issue_name,
            case.developer_name,
            teamspace,
            case.missed_date.isoformat(),
            STATUS_LABELS.get(case.status, case.status),
            _when(row.created_at),
            role_label(case, row.step, teamspace),
            row.get_decision_display(),
            row.actor_name,
            role_label(case, row.acting_as, teamspace),
            row.comment,
            row.justification,
            CATEGORY_LABELS.get(row.category, row.category),
        ]


def case_rows(cases):
    from .cases import current_step
    from .serialize import developer_teamspace, role_label

    for case in cases.order_by("-created_at"):
        step = current_step(case)
        teamspace = developer_teamspace(case)
        yield [
            case.issue_identifier,
            case.issue_name,
            case.developer_name,
            teamspace,
            case.missed_date.isoformat(),
            case.days_late,
            STATUS_LABELS.get(case.status, case.status),
            role_label(case, step, teamspace) if case.is_open and step else "",
            CATEGORY_LABELS.get(case.category, case.category),
            case.justification,
            case.return_count,
            _when(case.created_at),
            _when(case.submitted_at),
            _when(case.closed_at),
        ]


def to_csv(cases):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HISTORY_HEADERS)
    writer.writerows(history_rows(cases))
    return buffer.getvalue()


def to_xlsx(cases, title):
    """A workbook with the cases and their whole history, readable as is: bold frozen headers, widths, filters."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="9D2A2F")
    status_fills = {
        "Approved": "E6F4EA",
        "Rejected": "FCE8E6",
        "Cancelled": "F1F3F4",
    }

    def fill_sheet(sheet, headers, rows, wide_columns):
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center")
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, header in enumerate(headers, start=1):
            longest = max([len(str(cell.value or "")) for cell in sheet[get_column_letter(index)]] + [len(header)])
            sheet.column_dimensions[get_column_letter(index)].width = min(
                60 if header in wide_columns else 28, longest + 2
            )
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=headers[cell.column - 1] in wide_columns)

    cases_sheet = workbook.active
    cases_sheet.title = "Cases"
    fill_sheet(cases_sheet, CASE_HEADERS, case_rows(cases), {"Title", "Justification"})
    status_column = CASE_HEADERS.index("Status") + 1
    for row in cases_sheet.iter_rows(min_row=2):
        colour = status_fills.get(row[status_column - 1].value) or ("FEF7E0" if row[status_column - 1].value else None)
        if colour:
            row[status_column - 1].fill = PatternFill("solid", fgColor=colour)

    history_sheet = workbook.create_sheet("History")
    fill_sheet(history_sheet, HISTORY_HEADERS, history_rows(cases), {"Title", "Comment", "Justification"})

    workbook.properties.title = title
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
