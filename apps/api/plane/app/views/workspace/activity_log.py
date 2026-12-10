# Python imports
import csv
import io
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.apps import apps
from django.core.exceptions import FieldError
from django.db import DatabaseError
from django.db.models import Count, F, Q
from django.http import HttpResponse
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from openpyxl import Workbook
from openpyxl.styles import Font
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    Cycle,
    GlobalTeam,
    Issue,
    Label,
    Module,
    Project,
    QaDefectStatus,
    State,
    User,
    Workspace,
    WorkspaceActivityLog,
    WorkspaceMember,
    WorkspaceRole,
)
from plane.utils.activity_log import RETENTION_MONTHS, is_uuid, retention_cutoff
from plane.utils.csv_utils import sanitize_csv_row
from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import ACTIVITY_LOG_VIEW

from .. import BaseAPIView

DEFAULT_TIMEZONE = "Africa/Addis_Ababa"
PAGE_SIZE = 200
ROLE_LABELS = {20: "Admin", 15: "Member", 5: "Guest"}

FIELD_LABELS = {
    "name": "Name",
    "title": "Title",
    "state": "State",
    "state_id": "State",
    "priority": "Priority",
    "assignee_ids": "Assignees",
    "assignees": "Assignees",
    "label_ids": "Labels",
    "labels": "Labels",
    "target_date": "Due date",
    "start_date": "Start date",
    "end_date": "End date",
    "description_html": "Description",
    "description": "Description",
    "comment_html": "Comment",
    "estimate_point": "Estimate",
    "cycle_id": "Cycle",
    "cycle": "Cycle",
    "module_ids": "Modules",
    "modules": "Modules",
    "parent_id": "Parent",
    "parent": "Parent",
    "role": "Role",
    "member": "Member",
    "member_id": "Member",
    "members": "Members",
    "lead": "Lead",
    "lead_id": "Lead",
    "default_assignee": "Default assignee",
    "project_id": "Project",
    "project_ids": "Projects",
    "issue": "Work item",
    "issue_id": "Work item",
    "role_id": "Role",
    "tracker": "Tracker",
    "tracker_id": "Tracker",
    "issues": "Work items",
    "issue_ids": "Work items",
    "is_active": "Active",
    "archived_at": "Archived",
    "identifier": "Identifier",
    "network": "Visibility",
    "emails": "Invited",
    "email": "Email",
    "logo_props": "Logo",
    "color": "Colour",
    "group": "Group",
    "url": "URL",
    "access": "Access",
}
USER_FIELDS = {
    "assignee_ids",
    "assignees",
    "member",
    "member_id",
    "members",
    "member_ids",
    "lead",
    "lead_id",
    "lead_ids",
    "default_assignee",
    "assigned_qa_id",
    "assignee_id",
    "owner_id",
    "manager_id",
    "project_managers",
}
STATE_FIELDS = {"state", "state_id", "defect_from_work_item_state_ids"}
STATUS_FIELDS = {"status_id"}
TEAM_FIELDS = {"team_id", "team_ids", "set_team_ids", "edit_team_ids", "global_team_id"}
LABEL_FIELDS = {"label_ids", "labels"}
CYCLE_FIELDS = {"cycle_id", "cycle"}
MODULE_FIELDS = {"module_ids", "modules"}
ISSUE_FIELDS = {"parent", "parent_id", "issue", "issue_id", "issues", "issue_ids"}
PROJECT_FIELDS = {"project_id", "project_ids"}
ROLE_FIELDS = {"role", "role_id", "custom_role_id"}
KNOWN_FIELDS = (
    USER_FIELDS
    | STATE_FIELDS
    | LABEL_FIELDS
    | CYCLE_FIELDS
    | MODULE_FIELDS
    | ISSUE_FIELDS
    | PROJECT_FIELDS
    | ROLE_FIELDS
    | STATUS_FIELDS
    | TEAM_FIELDS
)
# any other id in a change is looked up in these, in order: (app model name, field shown)
OTHER_MODELS = (
    ("ProjectTeam", "name"),
    ("GlobalTeam", "name"),
    ("ProjectRelease", "name"),
    ("Page", "name"),
    ("IssueView", "name"),
    ("Estimate", "name"),
    ("EstimatePoint", "value"),
    ("Intake", "name"),
    ("Workspace", "name"),
    ("QaTracker", "name"),
    ("QaTestCase", "title"),
    ("QaTestRun", "name"),
    ("QaBug", "title"),
    ("QaDefectStatus", "name"),
    ("QaService", "name"),
    ("QaSection", "name"),
    ("QaOption", "name"),
    ("QaResultValue", "label"),
    ("QaMacro", "name"),
    ("PlanPhase", "name"),
    ("PlanDeliverable", "name"),
    ("PlanAction", "title"),
    ("WorkflowStep", "name"),
    ("WorkflowTeamLabel", "label"),
    ("FileAsset", "attributes__name"),
    ("Issue", None),
    ("Project", "name"),
    ("State", "name"),
    ("Label", "name"),
    ("Cycle", "name"),
    ("Module", "name"),
    ("WorkspaceRole", "name"),
    ("User", "display_name"),
)


def viewer_timezone(user):
    try:
        return ZoneInfo(getattr(user, "user_timezone", None) or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def field_label(field):
    if field in FIELD_LABELS:
        return FIELD_LABELS[field]
    label = field.removesuffix("_ids").removesuffix("_id").replace("_", " ").strip()
    return label[:1].upper() + label[1:]


def _ids(value):
    values = value if isinstance(value, list) else [value]
    return [str(item) for item in values if is_uuid(item)]


class Names:
    """Batch look-ups that turn ids in recorded changes into names, for one page of entries."""

    def __init__(self, entries):
        wanted = defaultdict(set)
        for entry in entries:
            for change in entry.changes or []:
                field = change.get("field")
                for group, fields in (
                    ("role", ROLE_FIELDS),
                    ("status", STATUS_FIELDS),
                    ("team", TEAM_FIELDS),
                    ("user", USER_FIELDS),
                    ("state", STATE_FIELDS),
                    ("label", LABEL_FIELDS),
                    ("cycle", CYCLE_FIELDS),
                    ("module", MODULE_FIELDS),
                    ("issue", ISSUE_FIELDS),
                    ("project", PROJECT_FIELDS),
                ):
                    if field in fields:
                        wanted[group].update(_ids(change.get("value")))
                        wanted[group].update(_ids(change.get("before")))
                if field not in KNOWN_FIELDS:
                    wanted["other"].update(_ids(change.get("value")))
                    wanted["other"].update(_ids(change.get("before")))
        self.users = {
            str(row["id"]): {"name": row["display_name"], "avatar": row["avatar"]}
            for row in User.objects.filter(id__in=wanted["user"]).values("id", "display_name", "avatar")
        }
        self.states = {
            str(row["id"]): {"name": row["name"], "color": row["color"], "group": row["group"]}
            for row in State.all_objects.filter(id__in=wanted["state"]).values("id", "name", "color", "group")
        }
        self.labels = {
            str(row["id"]): {"name": row["name"], "color": row["color"]}
            for row in Label.all_objects.filter(id__in=wanted["label"]).values("id", "name", "color")
        }
        self.cycles = dict(Cycle.all_objects.filter(id__in=wanted["cycle"]).values_list("id", "name"))
        self.modules = dict(Module.all_objects.filter(id__in=wanted["module"]).values_list("id", "name"))
        self.issues = {
            str(row["id"]): f"{row['project__identifier']}-{row['sequence_id']} {row['name']}"
            for row in Issue.all_objects.filter(id__in=wanted["issue"]).values(
                "id", "name", "sequence_id", "project__identifier"
            )
        }
        self.projects = dict(Project.all_objects.filter(id__in=wanted["project"]).values_list("id", "name"))
        self.roles = {
            str(key): value
            for key, value in WorkspaceRole.all_objects.filter(id__in=wanted["role"]).values_list("id", "name")
        }
        self.statuses = {
            str(row["id"]): {"name": row["name"], "color": row["color"], "group": ""}
            for row in QaDefectStatus.all_objects.filter(id__in=wanted["status"]).values("id", "name", "color")
        }
        self.teams = {
            str(key): value
            for key, value in GlobalTeam.all_objects.filter(id__in=wanted["team"]).values_list("id", "name")
        }
        self.others = self._other_names(wanted["other"])
        self.cycles = {str(key): value for key, value in self.cycles.items()}
        self.modules = {str(key): value for key, value in self.modules.items()}
        self.projects = {str(key): value for key, value in self.projects.items()}

    @staticmethod
    def _other_names(ids):
        """Names for ids in any other field, looked up in each kind of thing until found."""
        found, left = {}, set(ids)
        for model_name, column in OTHER_MODELS:
            if not left:
                break
            try:
                model = apps.get_model("db", model_name)
            except LookupError:
                # not in this build
                continue
            manager = getattr(model, "all_objects", model.objects)
            try:
                names = Names._names_in(manager, model_name, column, left)
            except (FieldError, DatabaseError):
                continue
            found.update(names)
            left -= set(names)
        return found

    @staticmethod
    def _names_in(manager, model_name, column, ids):
        """{id: name} for the ids found in one kind of thing."""
        if model_name == "Issue":
            rows = manager.filter(id__in=ids).values("id", "name", "sequence_id", "project__identifier")
            return {str(row["id"]): f"{row['project__identifier']}-{row['sequence_id']} {row['name']}" for row in rows}
        return {str(key): str(value) for key, value in manager.filter(id__in=ids).values_list("id", column)}

    def _named(self, field, value):
        """(kind, value) with ids turned into names (and colours for states and labels)."""
        if field in USER_FIELDS:
            return "people", [self.users.get(item, {"name": "Someone", "avatar": ""}) for item in _ids(value)]
        if field in STATE_FIELDS:
            return "states", [
                self.states.get(item, {"name": "A state", "color": "", "group": ""}) for item in _ids(value)
            ]
        if field in LABEL_FIELDS:
            return "labels", [self.labels.get(item, {"name": "A label", "color": ""}) for item in _ids(value)]
        if field in CYCLE_FIELDS:
            return "list", [self.cycles.get(item, "A cycle") for item in _ids(value)]
        if field in MODULE_FIELDS:
            return "list", [self.modules.get(item, "A module") for item in _ids(value)]
        if field in ISSUE_FIELDS:
            return "list", [self.issues.get(item, "A work item") for item in _ids(value)]
        if field in PROJECT_FIELDS:
            return "list", [self.projects.get(item, "A project") for item in _ids(value)]
        if field in ROLE_FIELDS and isinstance(value, int):
            return "text", ROLE_LABELS.get(value, str(value))
        if field in ROLE_FIELDS and is_uuid(value):
            return "text", self.roles.get(str(value), "A role")
        if field in STATUS_FIELDS and any(item in self.statuses for item in _ids(value)):
            return "states", [self.statuses[item] for item in _ids(value) if item in self.statuses]
        if field in TEAM_FIELDS:
            return "list", [self.teams.get(item, "A teamspace") for item in _ids(value)]
        if field not in KNOWN_FIELDS and isinstance(value, str) and is_uuid(value):
            return "text", self.others.get(value, "Unknown")
        if field not in KNOWN_FIELDS and isinstance(value, list) and value and all(is_uuid(item) for item in value):
            return "list", [self.others.get(str(item), "Unknown") for item in value]
        if isinstance(value, bool):
            return "boolean", value
        if isinstance(value, list):
            return "list", [str(item) for item in value]
        if isinstance(value, dict):
            return "object", value
        return "text", value

    def describe(self, change):
        """
        {field, label, kind, value} with ids turned into names; with the value it had before when it was recorded
        ("before", "has_before"), and "unchanged" when it stayed the same.
        """
        field = change.get("field", "")
        out = {"field": field, "label": field_label(field), "kind": "text", "value": change.get("value")}
        if change.get("opaque"):
            out.update(kind="changed", value=None)
            return out
        kind, value = self._named(field, change.get("value"))
        out.update(kind=kind, value=value)
        if "before" in change:
            _, before = self._named(field, change.get("before"))
            out.update(has_before=True, before=before)
            out["unchanged"] = bool(change.get("unchanged"))
        return out


def serialize_entry(entry, names, tz):
    actor = entry.actor
    return {
        "id": entry.id,
        "created_at": entry.created_at,
        "time": timezone.localtime(entry.created_at, tz).strftime("%H:%M"),
        "seconds": timezone.localtime(entry.created_at, tz).strftime("%S"),
        "action": entry.action,
        "verb": entry.verb,
        "resource_type": entry.resource_type,
        "resource_id": entry.resource_id,
        "resource_name": entry.resource_name,
        "parent_type": entry.parent_type,
        "parent_id": entry.parent_id,
        "parent_name": entry.parent_name,
        "project_id": str(entry.project_id) if entry.project_id else None,
        "project_name": entry.project_name,
        "changes": [names.describe(change) for change in entry.changes or []],
        "method": entry.method,
        "path": entry.path,
        "via_api_token": entry.via_api_token,
        "ip_address": entry.ip_address,
        "user_agent": entry.user_agent,
        "actor": {
            "id": str(actor.id),
            "display_name": actor.display_name,
            "first_name": actor.first_name,
            "last_name": actor.last_name,
            "avatar": actor.avatar,
            "email": actor.email,
        }
        if actor
        else None,
    }


def month_summary(days, tz):
    """
    Every calendar month in the kept window, newest first, with its totals; months with no activity are included
    (with zero) so the log can say so. Dates are in the viewer's time zone.
    """
    today = timezone.localtime(timezone.now(), tz).date()
    first = timezone.localtime(retention_cutoff(), tz).date().replace(day=1)
    totals = defaultdict(lambda: {"total": 0, "days": 0})
    for day in days:
        key = day["date"][:7]
        totals[key]["total"] += day["total"]
        totals[key]["days"] += 1
    months = []
    cursor = today.replace(day=1)
    while cursor >= first:
        key = cursor.strftime("%Y-%m")
        months.append({"month": key, "total": totals[key]["total"], "active_days": totals[key]["days"]})
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    return months


def filtered_logs(request, workspace):
    """The last six months of the workspace's log, narrowed by the `actor`, `type`, `action` and `q` filters."""
    since = retention_cutoff()
    logs = WorkspaceActivityLog.objects.filter(workspace=workspace, created_at__gte=since)

    actor = request.query_params.get("actor")
    if actor and is_uuid(actor):
        logs = logs.filter(actor_id=actor)
    resource_type = request.query_params.get("type")
    if resource_type:
        logs = logs.filter(resource_type=resource_type)
    action = request.query_params.get("action")
    if action in ("create", "update", "delete", "action"):
        logs = logs.filter(action=action)
    query = (request.query_params.get("q") or "").strip()
    if query:
        logs = logs.filter(
            Q(resource_name__icontains=query)
            | Q(parent_name__icontains=query)
            | Q(project_name__icontains=query)
            | Q(actor__display_name__icontains=query)
            | Q(actor__first_name__icontains=query)
            | Q(resource_type__icontains=query)
        )
    return logs


class WorkspaceActivityLogEndpoint(BaseAPIView):
    """
    The workspace's activity log, last six months. Without `date`: one summary per day (newest first) and one per
    calendar month (for grouping days under their month). With `date`
    (YYYY-MM-DD, in the viewer's time zone): that day's entries, newest first, filterable by `actor`, `type`,
    `action` and a search `q`, paged with `offset`.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(ACTIVITY_LOG_VIEW)
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        tz = viewer_timezone(request.user)
        logs = filtered_logs(request, workspace)

        day = request.query_params.get("date")
        if day:
            try:
                start = datetime.combine(date.fromisoformat(day), datetime.min.time(), tzinfo=tz)
            except ValueError:
                return Response({"error": "date must be YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
            try:
                offset = max(0, int(request.query_params.get("offset", 0)))
            except ValueError:
                offset = 0
            day_logs = logs.filter(created_at__gte=start, created_at__lt=start + timedelta(days=1)).select_related(
                "actor"
            )
            total = day_logs.count()
            # newest first; changes made at the same moment keep a stable order (by when they were recorded)
            page = list(day_logs.order_by("-created_at", "-id")[offset : offset + PAGE_SIZE])
            names = Names(page)
            return Response(
                {
                    "date": day,
                    "total": total,
                    "offset": offset,
                    "next_offset": offset + PAGE_SIZE if offset + PAGE_SIZE < total else None,
                    "entries": [serialize_entry(entry, names, tz) for entry in page],
                },
                status=status.HTTP_200_OK,
            )

        rows = logs.annotate(day=TruncDate("created_at", tzinfo=tz)).values("day", "action").annotate(count=Count("id"))
        days = defaultdict(Counter)
        for row in rows:
            days[row["day"]][row["action"]] += row["count"]
        people = defaultdict(Counter)
        for row in (
            logs.exclude(actor=None)
            .annotate(day=TruncDate("created_at", tzinfo=tz))
            .values("day", "actor")
            .annotate(count=Count("id"))
        ):
            people[row["day"]][str(row["actor"])] += row["count"]
        kinds = defaultdict(Counter)
        for row in (
            logs.annotate(day=TruncDate("created_at", tzinfo=tz))
            .values("day", "resource_type")
            .annotate(count=Count("id"))
        ):
            kinds[row["day"]][row["resource_type"]] += row["count"]
        actor_ids = {actor_id for counter in people.values() for actor_id in counter}
        users = {
            str(row["id"]): row
            for row in User.objects.filter(id__in=actor_ids).values("id", "display_name", "avatar", "first_name")
        }
        summary = []
        for day_value in sorted(days, reverse=True):
            counts = days[day_value]
            summary.append(
                {
                    "date": day_value.isoformat(),
                    "total": sum(counts.values()),
                    "creates": counts.get("create", 0),
                    "updates": counts.get("update", 0),
                    "deletes": counts.get("delete", 0),
                    "actions": counts.get("action", 0),
                    "people": [
                        {
                            "id": actor_id,
                            "display_name": users.get(actor_id, {}).get("display_name", ""),
                            "avatar": users.get(actor_id, {}).get("avatar", ""),
                            "count": count,
                        }
                        for actor_id, count in people[day_value].most_common(6)
                    ],
                    "people_count": len(people[day_value]),
                    "top_types": [{"type": kind, "count": count} for kind, count in kinds[day_value].most_common(4)],
                }
            )
        # when each member last signed in and was last active, most recent first
        members = [
            {
                "id": str(row["member__id"]),
                "display_name": row["member__display_name"],
                "first_name": row["member__first_name"],
                "last_name": row["member__last_name"],
                "avatar": row["member__avatar"],
                "role": ROLE_LABELS.get(row["role"], ""),
                "last_login": row["member__last_login"],
                "last_login_medium": row["member__last_login_medium"],
                "last_login_ip": row["member__last_login_ip"],
                "last_login_device": row["member__last_login_uagent"][:300] if row["member__last_login_uagent"] else "",
                "last_active": row["member__last_active"],
                "last_logout": row["member__last_logout_time"],
                # when the account itself was created (not when they last signed in or were active)
                "account_created": row["member__date_joined"],
            }
            for row in WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False)
            .values(
                "role",
                "member__id",
                "member__display_name",
                "member__first_name",
                "member__last_name",
                "member__avatar",
                "member__last_login",
                "member__last_login_medium",
                "member__last_login_ip",
                "member__last_login_uagent",
                "member__last_active",
                "member__last_logout_time",
                "member__date_joined",
            )
            .order_by(F("member__last_login").desc(nulls_last=True))
        ]
        return Response(
            {
                "retention_months": RETENTION_MONTHS,
                "since": timezone.localtime(retention_cutoff(), tz).date().isoformat(),
                "timezone": str(tz),
                "months": month_summary(summary, tz),
                "days": summary,
                "members": members,
            },
            status=status.HTTP_200_OK,
        )


EXPORT_COLUMNS = [
    "Date",
    "Time",
    "Person",
    "Email",
    "Action",
    "What",
    "Item",
    "In",
    "Project",
    "Details",
    "IP address",
    "Device",
]
EXPORT_LIMIT = 50000
ACTION_LABELS = {"create": "Created", "update": "Updated", "delete": "Deleted", "action": "Action"}


def value_text(kind, value):
    if kind == "changed":
        return "changed"
    if kind in ("people", "states", "labels"):
        return ", ".join(item.get("name", "") for item in value or []) or "none"
    if kind == "list":
        return ", ".join(str(item) for item in value or []) or "none"
    if kind == "boolean":
        return "Yes" if value else "No"
    if kind == "object":
        return "updated"
    return "none" if value in (None, "") else str(value)


def change_text(change):
    """
    One recorded change as a sentence: "Due date updated from 2026-12-10 to 2026-12-12", "Due date removed (was
    2026-12-10)", "Priority stayed High", or "State: Done" when its old value wasn't recorded.
    """
    kind, label = change["kind"], change["label"]
    after = value_text(kind, change["value"])
    if kind == "changed":
        return f"{label} updated"
    if change.get("unchanged"):
        return f"{label} stayed {after}"
    before = value_text(kind, change.get("before")) if change.get("has_before") else "none"
    if before != "none" and after == "none":
        return f"{label} removed (was {before})"
    if before != "none":
        return f"{label} updated from {before} to {after}"
    if change.get("has_before"):
        return f"{label} set to {after}"
    return f"{label}: {after}"


def export_rows(entries, tz):
    names = Names(entries)
    for entry in entries:
        moment = timezone.localtime(entry.created_at, tz)
        actor = entry.actor
        action = entry.verb.replace("-", " ").capitalize() if entry.verb else ACTION_LABELS.get(entry.action, "")
        yield [
            moment.strftime("%Y-%m-%d"),
            moment.strftime("%H:%M:%S"),
            actor.display_name if actor else "",
            actor.email if actor else "",
            action,
            entry.resource_type.replace("_", " "),
            entry.resource_name,
            entry.parent_name,
            entry.project_name,
            "; ".join(change_text(names.describe(change)) for change in entry.changes or []),
            entry.ip_address or "",
            (entry.user_agent or "")[:200],
        ]


class WorkspaceActivityLogExportEndpoint(BaseAPIView):
    """
    Download the activity log as CSV (`file=csv`) or Excel (`file=xlsx`), or as rows (`file=json`) that the app turns
    into a PDF. `from` and `to` (YYYY-MM-DD, viewer's time zone) pick the days; the log's filters apply as well.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(ACTIVITY_LOG_VIEW)
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        tz = viewer_timezone(request.user)
        kind = request.query_params.get("file", "csv")
        if kind not in ("csv", "xlsx", "json"):
            return Response({"error": "file must be csv, xlsx or json."}, status=status.HTTP_400_BAD_REQUEST)
        logs = filtered_logs(request, workspace)
        try:
            first = request.query_params.get("from")
            last = request.query_params.get("to")
            if first:
                logs = logs.filter(
                    created_at__gte=datetime.combine(date.fromisoformat(first), datetime.min.time(), tzinfo=tz)
                )
            if last:
                end = datetime.combine(date.fromisoformat(last), datetime.min.time(), tzinfo=tz) + timedelta(days=1)
                logs = logs.filter(created_at__lt=end)
        except ValueError:
            return Response({"error": "from and to must be YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        entries = list(logs.select_related("actor").order_by("-created_at", "-id")[:EXPORT_LIMIT])
        rows = list(export_rows(entries, tz))
        filename = f"activity-log-{workspace.slug}-{timezone.localdate(timezone.now(), tz).isoformat()}"

        if kind == "json":
            return Response({"columns": EXPORT_COLUMNS, "rows": rows, "timezone": str(tz)}, status=status.HTTP_200_OK)
        if kind == "csv":
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(EXPORT_COLUMNS)
            writer.writerows(sanitize_csv_row(row) for row in rows)
            # a byte-order mark so Excel opens Amharic and other non-Latin text correctly
            response = HttpResponse("\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
        else:
            book = Workbook()
            sheet = book.active
            sheet.title = "Activity log"
            sheet.append(EXPORT_COLUMNS)
            for cell in sheet[1]:
                cell.font = Font(bold=True)
            for row in rows:
                sheet.append(sanitize_csv_row(row))
            for column, width in zip("ABCDEFGHIJKL", [11, 9, 20, 28, 16, 14, 40, 30, 20, 60, 15, 40]):
                sheet.column_dimensions[column].width = width
            sheet.freeze_panes = "A2"
            out = io.BytesIO()
            book.save(out)
            response = HttpResponse(
                out.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        response["Content-Disposition"] = f'attachment; filename="{filename}.{kind}"'
        return response
