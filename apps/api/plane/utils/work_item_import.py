"""
Work items from a spreadsheet (.xlsx or .csv): one row per work item. A row without an ID creates a new work item,
always in the project's Backlog; a row with an ID (WAL-12, or just 12) updates that work item, and only the cells that
are filled in and differ from it. An import never changes a state, cycle, module or release: those columns are ignored.

Who may: new work items need the teamspace's "create" and "import" boxes; updates need "import updates" for their own
or others' work items, and the edit boxes of every field they change (as editing in the app does), and a locked due
date stays locked.
"""

# Python imports
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from html import escape

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import Issue, IssueAssignee, IssueLabel, Label, ProjectMember, State, StateGroup
from plane.utils.permissions.work_items import (
    IMPORT_CREATE_DENIED,
    IMPORT_EDIT_DENIED,
    is_own_work_item,
    work_item_permissions,
    work_item_update_denied,
)

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 2000
MAX_COLUMNS = 40
HEADER_SEARCH_ROWS = 10

PRIORITIES = ("urgent", "high", "medium", "low", "none")

# the columns the import reads, and the headings it knows them by (lower case, spaces and punctuation squeezed)
COLUMNS = {
    "id": ("id", "key", "work item id", "work item key", "issue id", "item id"),
    "title": ("title", "name", "work item", "work item title", "summary", "issue"),
    "description": ("description", "details", "notes"),
    "priority": ("priority",),
    "assignees": ("assignees", "assignee", "assigned to", "owner"),
    "labels": ("labels", "label", "tags"),
    "start_date": ("start date", "start", "starts"),
    "target_date": ("due date", "due", "target date", "end date", "deadline"),
    "parent": ("parent", "parent id", "parent key", "parent work item"),
}
# columns people often have that an import never applies: new work items go to the Backlog
IGNORED_COLUMNS = ("state", "status", "cycle", "sprint", "module", "modules", "release", "releases", "estimate")
TEMPLATE_HEADINGS = (
    "ID",
    "Title",
    "Description",
    "Priority",
    "Assignees",
    "Labels",
    "Start date",
    "Due date",
    "Parent ID",
)
FIELD_NAMES = {
    "name": "Title",
    "description_html": "Description",
    "priority": "Priority",
    "assignee_ids": "Assignees",
    "label_ids": "Labels",
    "start_date": "Start date",
    "target_date": "Due date",
    "parent_id": "Parent",
}


class ImportFileError(Exception):
    """The file can't be read as a work item sheet; the message says why, for the person importing."""


def _squeeze(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


HEADING_OF = {heading: column for column, headings in COLUMNS.items() for heading in headings}


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).replace("\r\n", "\n").strip()


# --- reading the file ------------------------------------------------------------------------------------------------


def _xlsx_rows(file):
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(file, read_only=True, data_only=True)
    except Exception as e:
        raise ImportFileError("The file could not be read as an Excel workbook (.xlsx).") from e
    try:
        # the first sheet that has a Title column; else the first sheet
        sheets = [sheet for sheet in workbook.worksheets if not sheet.title.startswith("_")] or workbook.worksheets
        for sheet in sheets:
            rows = [
                list(row)
                for row in sheet.iter_rows(
                    max_row=MAX_ROWS + HEADER_SEARCH_ROWS + 1, max_col=MAX_COLUMNS, values_only=True
                )
            ]
            if _find_header(rows) is not None:
                return rows
        return []
    finally:
        workbook.close()


def _csv_rows(file):
    raw = file.read()
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ImportFileError("The CSV file is not in a text encoding the import can read (use UTF-8).")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for row in csv.reader(io.StringIO(text), dialect):
        rows.append(row[:MAX_COLUMNS])
        if len(rows) > MAX_ROWS + HEADER_SEARCH_ROWS + 1:
            break
    return rows


def _find_header(rows):
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        if any(HEADING_OF.get(_squeeze(cell)) == "title" for cell in row):
            return index
    return None


@dataclass
class SheetRow:
    number: int  # the row number in the sheet, as people see it
    values: dict  # column -> text


@dataclass
class Sheet:
    rows: list = field(default_factory=list)
    columns: list = field(default_factory=list)  # the columns found, in the import's names
    ignored: list = field(default_factory=list)  # headings the import doesn't apply
    too_many: bool = False


def read_sheet(file):
    """The work item rows of an uploaded .xlsx or .csv. Raises ImportFileError when it can't be read."""
    name = (getattr(file, "name", "") or "").lower()
    size = getattr(file, "size", None)
    if size is not None and size > MAX_FILE_BYTES:
        raise ImportFileError("The file is larger than 10 MB.")
    if name.endswith((".xlsx", ".xlsm")):
        rows = _xlsx_rows(file)
    elif name.endswith(".csv"):
        rows = _csv_rows(file)
    else:
        raise ImportFileError("Choose an Excel (.xlsx) or CSV file.")

    header_index = _find_header(rows)
    if header_index is None:
        raise ImportFileError("No header row with a Title column was found. Start from the template.")
    header = rows[header_index]
    sheet = Sheet()
    positions = {}
    for position, cell in enumerate(header):
        heading = _squeeze(cell)
        column = HEADING_OF.get(heading)
        if column and column not in positions:
            positions[column] = position
        elif heading in IGNORED_COLUMNS:
            sheet.ignored.append(_text(cell))
    sheet.columns = [column for column in COLUMNS if column in positions]

    body = rows[header_index + 1 :]
    for offset, row in enumerate(body):
        values = {column: _text(row[position]) if position < len(row) else "" for column, position in positions.items()}
        if not any(values.values()):
            continue
        if len(sheet.rows) >= MAX_ROWS:
            sheet.too_many = True
            break
        sheet.rows.append(SheetRow(number=header_index + offset + 2, values=values))
    return sheet


# --- understanding the values ----------------------------------------------------------------------------------------

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%Y-%m-%d %H:%M:%S")


def _date(text):
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError


def _split(text):
    return [part.strip() for part in re.split(r"[,;\n]+", text or "") if part.strip()]


def _description_html(text):
    lines = [line.strip() for line in text.split("\n")]
    return "".join(f"<p>{escape(line)}</p>" for line in lines if line) or "<p></p>"


def _same_text(a, b):
    return " ".join((a or "").split()) == " ".join((b or "").split())


class Context:
    """What the rows are checked against: the project, its people, labels and work items, and the person's grid."""

    def __init__(self, project, user, slug):
        self.project = project
        self.user = user
        self.slug = slug
        self.grid = work_item_permissions(user, workspace_slug=slug)
        self.backlog = (
            State.objects.filter(project=project, group=StateGroup.BACKLOG.value)
            .order_by("-default", "sequence")
            .first()
        )
        self.people = {}
        for member in ProjectMember.objects.filter(
            project=project, is_active=True, member__is_bot=False, deleted_at__isnull=True
        ).select_related("member"):
            person = member.member
            names = {person.email, person.display_name, f"{person.first_name} {person.last_name}", person.first_name}
            for name in names:
                if name and name.strip():
                    self.people.setdefault(name.strip().lower(), person.id)
        self.labels = {}
        for label in Label.objects.filter(project=project, deleted_at__isnull=True).only("id", "name"):
            self.labels.setdefault(label.name.strip().lower(), label.id)
        self.identifier = project.identifier.upper()

    def find(self, text):
        """The work item a key (WAL-12) or number (12) names in the workspace; None when there's none."""
        match = re.fullmatch(r"\s*(?:([A-Za-z0-9]+)\s*-\s*)?#?(\d+)\s*", text or "")
        if not match:
            return None
        identifier = (match.group(1) or self.identifier).upper()
        return (
            Issue.issue_objects.filter(
                workspace_id=self.project.workspace_id,
                project__identifier__iexact=identifier,
                sequence_id=int(match.group(2)),
            )
            .select_related("project")
            .first()
        )


@dataclass
class RowPlan:
    number: int
    action: str = "create"  # create | update | unchanged | error
    title: str = ""
    key: str = ""
    issue: object = None
    data: dict = field(default_factory=dict)  # what is sent to the serializer
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def as_preview(self):
        return {
            "row": self.number,
            "action": self.action,
            "title": self.title,
            "key": self.key,
            "changes": [FIELD_NAMES[name] for name in self.data if name in FIELD_NAMES],
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _key_of(issue):
    return f"{issue.project.identifier}-{issue.sequence_id}"


def _current(issue):
    """The work item's values that an import may change, in the shape the activity log reads."""
    return {
        "name": issue.name,
        "description_html": issue.description_html,
        "priority": issue.priority,
        "start_date": issue.start_date.isoformat() if issue.start_date else None,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "parent_id": str(issue.parent_id) if issue.parent_id else None,
        "assignee_ids": [
            str(i)
            for i in IssueAssignee.objects.filter(issue=issue, deleted_at__isnull=True).values_list(
                "assignee_id", flat=True
            )
        ],
        "label_ids": [
            str(i)
            for i in IssueLabel.objects.filter(issue=issue, deleted_at__isnull=True).values_list("label_id", flat=True)
        ],
    }


def _read_values(ctx, values, plan, *, creating):
    """The row's filled-in cells as serializer values. Problems go into plan.errors / plan.warnings."""
    data = {}
    title = " ".join(values.get("title", "").split())
    if title:
        if len(title) > 255:
            plan.errors.append("The title is longer than 255 characters.")
        data["name"] = title[:255]
    elif creating:
        plan.errors.append("A new work item needs a title.")

    description = values.get("description", "")
    if description:
        data["description_html"] = _description_html(description)

    priority = values.get("priority", "").strip().lower()
    if priority:
        if priority in PRIORITIES:
            data["priority"] = priority
        else:
            plan.errors.append(f'Priority "{values["priority"]}" is not one of Urgent, High, Medium, Low or None.')

    for column, name in (("start_date", "Start date"), ("target_date", "Due date")):
        text = values.get(column, "")
        if not text:
            continue
        try:
            data[column] = _date(text)
        except ValueError:
            plan.errors.append(f'{name} "{text}" is not a date. Write it like 2026-12-31.')
    if data.get("start_date") and data.get("target_date") and data["start_date"] > data["target_date"]:
        plan.errors.append("The start date is after the due date.")

    if values.get("assignees"):
        found, unknown = [], []
        for name in _split(values["assignees"]):
            person = ctx.people.get(name.lower())
            (found.append(person) if person else unknown.append(name))
        if unknown:
            plan.warnings.append(f"Not a member of this project, left out: {', '.join(unknown)}.")
        if found:
            data["assignee_ids"] = list(dict.fromkeys(found))

    if values.get("labels"):
        found, unknown = [], []
        for name in _split(values["labels"]):
            label = ctx.labels.get(name.lower())
            (found.append(label) if label else unknown.append(name))
        if unknown:
            plan.warnings.append(f"No such label in this project, left out: {', '.join(unknown)}.")
        if found:
            data["label_ids"] = list(dict.fromkeys(found))

    if values.get("parent"):
        parent = ctx.find(values["parent"])
        if parent is None:
            plan.errors.append(f'Parent "{values["parent"]}" is not a work item in this workspace.')
        else:
            data["parent_id"] = parent.id
    return data


def _changed(issue, data):
    """Only the values that differ from the work item."""
    current = _current(issue)
    changes = {}
    for name, value in data.items():
        if name == "description_html":
            if not _same_text(re.sub(r"<[^>]+>", " ", value), issue.description_stripped or ""):
                changes[name] = value
        elif name in ("assignee_ids", "label_ids"):
            if {str(v) for v in value} != set(current[name]):
                changes[name] = value
        elif name in ("start_date", "target_date"):
            if value != getattr(issue, name):
                changes[name] = value
        elif name == "parent_id":
            if str(value) != (current["parent_id"] or ""):
                changes[name] = value
        elif value != current[name]:
            changes[name] = value
    return changes


def _parent_loop(issue, parent_id):
    """True when making parent_id the parent of issue would make it its own ancestor."""
    seen = 0
    current = parent_id
    while current and seen < 100:
        if str(current) == str(issue.id):
            return True
        current = Issue.all_objects.filter(pk=current).values_list("parent_id", flat=True).first()
        seen += 1
    return False


def plan_rows(ctx, sheet):
    """What each row would do. Nothing is saved."""
    from plane.utils.deadlines.history import deadline_edit_denied

    plans = []
    seen_ids = {}
    whose_cache = {}
    for row in sheet.rows:
        values = row.values
        plan = RowPlan(number=row.number, title=" ".join(values.get("title", "").split()))
        plans.append(plan)
        ref = values.get("id", "")
        if not ref:
            plan.action = "create"
            plan.data = _read_values(ctx, values, plan, creating=True)
            if ctx.backlog is None:
                plan.errors.append("This project has no Backlog state for new work items.")
            if not (ctx.grid["create"] and ctx.grid["import_create"]):
                plan.errors.append(IMPORT_CREATE_DENIED)
        else:
            plan.action = "update"
            issue = ctx.find(ref)
            if issue is None or issue.project_id != ctx.project.id:
                plan.errors.append(f'"{ref}" is not a work item in this project. Leave the ID empty to add a new one.')
            else:
                plan.issue = issue
                plan.key = _key_of(issue)
                plan.title = plan.title or issue.name
                if plan.key in seen_ids:
                    plan.errors.append(f"{plan.key} is already on row {seen_ids[plan.key]}.")
                else:
                    seen_ids[plan.key] = row.number
                data = _read_values(ctx, values, plan, creating=False)
                if data.get("parent_id") and _parent_loop(issue, data["parent_id"]):
                    plan.errors.append("A work item can't be its own parent or sit under its own sub-work item.")
                # dates checked against what stays the same
                start = data.get("start_date", issue.start_date)
                due = data.get("target_date", issue.target_date)
                if start and due and start > due and "The start date is after the due date." not in plan.errors:
                    plan.errors.append("The start date would be after the due date.")
                plan.data = _changed(issue, data)
                if not plan.data:
                    plan.action = "unchanged"
                elif not plan.errors:
                    if issue.id not in whose_cache:
                        whose_cache[issue.id] = "own" if is_own_work_item(ctx.user, issue.id) else "others"
                    whose = whose_cache[issue.id]
                    if not ctx.grid[f"import_edit_{whose}"]:
                        plan.errors.append(IMPORT_EDIT_DENIED)
                    else:
                        denied = work_item_update_denied(
                            ctx.user, ctx.slug, ctx.project.id, dict.fromkeys(plan.data), issue_id=issue.id
                        )
                        if denied is not None:
                            plan.errors.append(denied.data.get("error"))
                        elif "target_date" in plan.data:
                            refusal = deadline_edit_denied(ctx.user, issue)
                            if refusal:
                                plan.errors.append(refusal)
        if plan.errors:
            plan.action = "error"
    return plans


def preview(ctx, sheet):
    plans = plan_rows(ctx, sheet)
    counts = {action: 0 for action in ("create", "update", "unchanged", "error")}
    for plan in plans:
        counts[plan.action] += 1
    return {
        "rows": [plan.as_preview() for plan in plans],
        "counts": counts,
        "columns": sheet.columns,
        "ignored_columns": sheet.ignored,
        "too_many_rows": sheet.too_many,
        "max_rows": MAX_ROWS,
        "backlog": ctx.backlog.name if ctx.backlog else None,
        "can_create": bool(ctx.grid["create"] and ctx.grid["import_create"]),
        "can_update": bool(ctx.grid["import_edit_own"] or ctx.grid["import_edit_others"]),
    }


def _serializable(data):
    """Serializer values in JSON form (ids and dates as text), for the serializer and the activity log."""
    result = {}
    for name, value in data.items():
        if isinstance(value, list):
            result[name] = [str(v) for v in value]
        elif isinstance(value, date):
            result[name] = value.isoformat()
        elif name == "parent_id" and value is not None:
            result[name] = str(value)
        else:
            result[name] = value
    return result


def apply_rows(ctx, sheet, *, on_created, on_updated):
    """
    Create and update the rows that have no problems; rows with problems are left out. Each row is saved on its own,
    so one that the database refuses doesn't undo the others. on_created(issue, data) and on_updated(issue, data,
    current) run after the import is saved, to log the activity.
    """
    from plane.app.serializers import IssueCreateSerializer

    plans = plan_rows(ctx, sheet)
    created, updated, failed = [], [], []
    after = []
    with transaction.atomic():
        for plan in plans:
            if plan.action not in ("create", "update"):
                continue
            data = _serializable(plan.data)
            try:
                with transaction.atomic():
                    if plan.action == "create":
                        data["state_id"] = str(ctx.backlog.id)
                        serializer = IssueCreateSerializer(
                            data=data,
                            context={
                                "project_id": ctx.project.id,
                                "workspace_id": ctx.project.workspace_id,
                                "default_assignee_id": ctx.project.default_assignee_id,
                            },
                        )
                        if not serializer.is_valid():
                            raise ValueError(_first_error(serializer.errors))
                        issue = serializer.save()
                        created.append({"row": plan.number, "id": str(issue.id), "key": _key_of(issue)})
                        after.append((on_created, (issue, data)))
                    else:
                        issue = plan.issue
                        current = _current(issue)
                        serializer = IssueCreateSerializer(
                            issue, data=data, partial=True, context={"project_id": ctx.project.id}
                        )
                        if not serializer.is_valid():
                            raise ValueError(_first_error(serializer.errors))
                        serializer.save()
                        Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now())
                        updated.append({"row": plan.number, "id": str(issue.id), "key": plan.key})
                        after.append((on_updated, (issue, data, current)))
            except ValueError as e:
                failed.append({"row": plan.number, "error": str(e)})
        for callback, args in after:
            transaction.on_commit(lambda callback=callback, args=args: callback(*args))
    skipped = sum(1 for plan in plans if plan.action == "error")
    unchanged = sum(1 for plan in plans if plan.action == "unchanged")
    return {
        "created": created,
        "updated": updated,
        "failed": failed,
        "skipped": skipped,
        "unchanged": unchanged,
    }


def _first_error(errors):
    if isinstance(errors, dict):
        for value in errors.values():
            return _first_error(value)
    if isinstance(errors, list) and errors:
        return _first_error(errors[0])
    return str(errors) or "The row could not be saved."


# --- the template ----------------------------------------------------------------------------------------------------


def build_template(project, issues=()):
    """The sheet to fill in: the columns the import reads, an example, and (when given) the project's work items."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Work items"
    sheet.append(list(TEMPLATE_HEADINGS))
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(vertical="center")
    widths = (12, 42, 50, 11, 30, 24, 13, 13, 12)
    for index, width in enumerate(widths):
        sheet.column_dimensions[chr(ord("A") + index)].width = width
    sheet.freeze_panes = "A2"

    rows = list(issues)
    if rows:
        for row in rows:
            sheet.append(row)
    else:
        sheet.append(["", "Example: Add a sign-in page", "What needs doing", "Medium", "", "", "", "", ""])
    for row in sheet.iter_rows(min_row=2, min_col=7, max_col=8):
        for cell in row:
            cell.number_format = "yyyy-mm-dd"

    priorities = DataValidation(type="list", formula1='"Urgent,High,Medium,Low,None"', allow_blank=True)
    sheet.add_data_validation(priorities)
    priorities.add(f"D2:D{MAX_ROWS + 1}")

    notes = workbook.create_sheet("How to fill")
    lines = (
        "How the import reads this sheet",
        "",
        "Leave ID empty to add a new work item. New work items always go to the Backlog.",
        f"Put an ID (for example {project.identifier}-12) to update that work item. Only the cells you fill in are "
        "changed; empty cells leave it as it is.",
        "State, cycle, module and release are never changed by an import.",
        "Assignees: emails or display names of project members, separated by commas.",
        "Labels: names of the project's labels, separated by commas.",
        "Dates: Excel dates, or written like 2026-12-31.",
        "Parent ID: the ID of an existing work item.",
        "Priority: Urgent, High, Medium, Low or None.",
        f"Up to {MAX_ROWS} rows per import. Delete the example row before importing.",
    )
    for line in lines:
        notes.append([line])
    notes["A1"].font = Font(bold=True, size=13)
    notes.column_dimensions["A"].width = 110

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def template_rows(project):
    """The project's work items as template rows, so they can be edited and imported again."""
    issues = (
        Issue.issue_objects.filter(project=project)
        .select_related("project", "parent__project")
        .order_by("sequence_id")[:MAX_ROWS]
    )
    issues = list(issues)
    ids = [issue.id for issue in issues]
    people = {}
    for issue_id, email in IssueAssignee.objects.filter(issue_id__in=ids, deleted_at__isnull=True).values_list(
        "issue_id", "assignee__email"
    ):
        people.setdefault(issue_id, []).append(email)
    labels = {}
    for issue_id, name in IssueLabel.objects.filter(issue_id__in=ids, deleted_at__isnull=True).values_list(
        "issue_id", "label__name"
    ):
        labels.setdefault(issue_id, []).append(name)
    for issue in issues:
        yield [
            _key_of(issue),
            issue.name,
            issue.description_stripped or "",
            (issue.priority or "none").capitalize(),
            ", ".join(sorted(people.get(issue.id, []))),
            ", ".join(sorted(labels.get(issue.id, []))),
            issue.start_date,
            issue.target_date,
            _key_of(issue.parent) if issue.parent_id and issue.parent else "",
        ]
