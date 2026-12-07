"""
Turning a write request to a workspace's API into a readable activity log entry: what was acted on, its name, the
project, and the fields that changed (secrets removed). Used by plane.middleware.activity_log.
"""

# Python imports
import json
import re
import uuid

# Kept for six calendar months (e.g. everything since 16 April on 16 October), across month and year ends
RETENTION_MONTHS = 6
MAX_BODY_BYTES = 200_000
MAX_VALUE_CHARS = 300
MAX_LIST_ITEMS = 25

WORKSPACE_PATH = re.compile(r"^/api/(?P<v1>v1/)?workspaces/(?P<slug>[^/]+)/?(?P<rest>.*)$")

# Personal preferences, reads disguised as POSTs, and the activity log itself: not workspace activity
SKIPPED_SEGMENTS = {
    "user-properties",
    "user-favorites",
    "user-favorite-projects",
    "recent-visits",
    "permissions",
    "assistant",
    "notifications",
    "user-activity",
    "user-stats",
    "user-profile",
    "home-preferences",
    "sidebar-preferences",
    "quick-links",
    "stickies",
    "search",
    "entity-search",
    "project-identifiers",
    "activity-log",
    "analytics",
    "default-analytics",
    "project-stats",
    "advance-analytics",
    "advance-analytics-stats",
    "advance-analytics-charts",
    "draft-issues",
    "properties",
    "display-properties",
    "issue-properties",
    "mark-read",
    "read",
    "unread",
    "views-props",
}

# URL words that name an action on the thing before them, e.g. /cycles/<id>/archive/
ACTION_WORDS = {
    "archive",
    "unarchive",
    "restore",
    "join",
    "leave",
    "transfer",
    "duplicate",
    "lock",
    "unlock",
    "access",
    "subscribe",
    "unsubscribe",
    "bulk-delete-issues",
    "bulk-update-issues",
    "bulk-update-dates",
    "bulk-archive-issues",
    "bulk-operation-issues",
    "complete",
    "accept",
    "decline",
    "resend",
    "reset",
    "ask",
    "reactivate",
    "delete-permanently",
    "reset-password",
}

SINGULAR = {
    "issues": "issue",
    "work-items": "issue",
    "projects": "project",
    "cycles": "cycle",
    "modules": "module",
    "pages": "page",
    "views": "view",
    "workspace-views": "view",
    "labels": "label",
    "states": "state",
    "comments": "comment",
    "members": "member",
    "project-members": "member",
    "workspace-members": "member",
    "invitations": "invitation",
    "estimates": "estimate",
    "estimate-points": "estimate point",
    "webhooks": "webhook",
    "intake-issues": "intake item",
    "inbox-issues": "intake item",
    "intakes": "intake",
    "issue-links": "link",
    "links": "link",
    "issue-attachments": "attachment",
    "attachments": "attachment",
    "file-assets": "file",
    "assets": "file",
    "reactions": "reaction",
    "comment-reactions": "reaction",
    "votes": "vote",
    "issue-relation": "relation",
    "relations": "relation",
    "sub-issues": "sub-work item",
    "issue-labels": "label",
    "cycle-issues": "cycle work item",
    "module-issues": "module work item",
    "module-links": "module link",
    "teams": "teamspace",
    "project-teams": "teamspace",
    "global-teams": "teamspace",
    "roles": "role",
    "releases": "release",
    "kpi": "KPI",
    "performance": "performance",
    "export-issues": "export",
    "export-analytics": "analytics export",
    "workspace-themes": "theme",
    "subscribers": "subscriber",
    "issue-subscribers": "subscriber",
    "draft-to-issue": "work item",
    "rules": "assistant rule",
    "estimate-scale": "estimate scale",
    "ratings": "rating",
    "security": "security policy",
    "notification-settings": "notification settings",
    "announcement": "announcement",
}

SECRET_KEY = re.compile(r"pass(word)?|secret|token|api[_-]?key|csrf|credential|private|otp|code$", re.IGNORECASE)
# Big or binary payloads: say that they changed, not what they are
OPAQUE_FIELDS = {
    "description_html",
    "description_binary",
    "description",
    "description_json",
    "comment_html",
    "comment_json",
    "description_stripped",
    "logo_props",
    "view_props",
    "display_filters",
    "display_properties",
    "filters",
    "rich_filters",
    "sort_order",
}


def retention_cutoff(now=None):
    """The oldest moment still kept and shown: six calendar months before `now`."""
    from dateutil.relativedelta import relativedelta
    from django.utils import timezone

    return (now or timezone.now()) - relativedelta(months=RETENTION_MONTHS)


def is_uuid(value):
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def singular(noun):
    if noun in SINGULAR:
        return SINGULAR[noun]
    noun = noun.replace("-", " ")
    return noun[:-1] if noun.endswith("s") and not noun.endswith("ss") else noun


def parse_path(path):
    """
    (slug, via_api_token, info) for a workspace API path, or None. info holds the resource, its id, its parent,
    the project id and an action verb, read from the URL alone.
    """
    match = WORKSPACE_PATH.match(path)
    if not match:
        return None
    segments = [segment for segment in match.group("rest").split("/") if segment]
    if any(segment in SKIPPED_SEGMENTS for segment in segments):
        return None
    pairs = []  # [(noun, id or None)]
    for segment in segments:
        if is_uuid(segment) and pairs and pairs[-1][1] is None:
            pairs[-1] = (pairs[-1][0], segment)
        elif is_uuid(segment):
            pairs.append(("item", segment))
        else:
            pairs.append((segment, None))
    project_id = next((ident for noun, ident in pairs if noun == "projects" and ident), None)
    verb = ""
    if pairs and pairs[-1][0] in ACTION_WORDS and pairs[-1][1] is None:
        verb = pairs.pop()[0]
    if not pairs:
        resource = ("workspace", None)
        parent = (None, None)
    else:
        resource = pairs[-1]
        parent = pairs[-2] if len(pairs) > 1 else (None, None)
    return (
        match.group("slug"),
        bool(match.group("v1")),
        {
            "resource_type": "workspace" if resource[0] == "workspace" else singular(resource[0]),
            "resource_noun": resource[0],
            "resource_id": resource[1] or "",
            "parent_type": singular(parent[0]) if parent[0] else "",
            "parent_noun": parent[0] or "",
            "parent_id": parent[1] or "",
            "project_id": project_id,
            "verb": verb,
        },
    )


def action_for(method, verb):
    if verb:
        return "action"
    return {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}.get(method, "action")


def _clip(value, depth=0):
    if isinstance(value, str):
        return value if len(value) <= MAX_VALUE_CHARS else value[:MAX_VALUE_CHARS] + "…"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_clip(item, depth + 1) for item in value[:MAX_LIST_ITEMS]] if depth < 2 else f"{len(value)} items"
    if isinstance(value, dict):
        if depth >= 1:
            return "…"
        return {key: _clip(item, depth + 1) for key, item in list(value.items())[:15] if not SECRET_KEY.search(key)}
    return str(value)[:MAX_VALUE_CHARS]


def changes_from_body(body, before=None):
    """
    [{field, value, from?}] for the fields sent, secrets left out and large fields marked as changed. before: the
    fields' values before the change (old_values), kept as "from" where they differ.
    """
    if not isinstance(body, dict):
        return []
    before = before or {}
    changes = []
    for key, value in list(body.items())[:40]:
        if SECRET_KEY.search(key):
            continue
        if key in OPAQUE_FIELDS:
            changes.append({"field": key, "value": None, "opaque": True})
            continue
        change = {"field": key, "value": _clip(value)}
        if key in before and _same(before[key], change["value"]) is False:
            change["from"] = before[key]
        changes.append(change)
    return changes


def _same(old, new):
    if isinstance(old, list) and isinstance(new, list):
        return sorted(str(item) for item in old) == sorted(str(item) for item in new)
    return str(old) == str(new)


# the things whose fields are read before a change, to keep what they were
def _resource_models():
    from plane.db import models as m

    return {
        "issue": m.Issue,
        "sub-work item": m.Issue,
        "bug": m.QaBug,
        "project": m.Project,
        "cycle": m.Cycle,
        "module": m.Module,
        "page": m.Page,
        "state": m.State,
        "label": m.Label,
        "run": m.QaTestRun,
        "tracker": m.QaTracker,
        "defect statuse": m.QaDefectStatus,
        "release": m.ProjectRelease,
        "view": m.IssueView,
    }


def _plain(value):
    """A field's value as the log keeps it."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return _clip(value)
    if isinstance(value, (list, tuple)):
        return _clip([_plain(item) for item in value])
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return _clip(value) if isinstance(value, dict) else str(value)[:MAX_VALUE_CHARS]


def _member_role_id(slug, user_id):
    """A workspace member's role, as the id of the workspace's named role."""
    from plane.db import models as m
    from plane.utils.permissions.registry import BUILT_IN_KEY_BY_BASE

    member = m.WorkspaceMember.objects.filter(workspace__slug=slug, member_id=user_id, is_active=True).first()
    if member is None:
        return None
    if member.custom_role_id:
        return str(member.custom_role_id)
    role = m.WorkspaceRole.objects.filter(
        workspace_id=member.workspace_id, key=BUILT_IN_KEY_BY_BASE.get(member.role)
    ).first()
    return str(role.id) if role else None


def old_values(slug, info, body):
    """{field: value} of the fields the body changes, as they are before the change (what is known of them)."""
    if not isinstance(body, dict) or not info["resource_id"]:
        return {}
    fields = [key for key in list(body)[:40] if key not in OPAQUE_FIELDS and not SECRET_KEY.search(key)]
    if not fields:
        return {}
    # a member's named role (Roles & permissions)
    if info["resource_type"] == "member" and info["parent_noun"] == "roles":
        return {"role_id": _member_role_id(slug, info["resource_id"])} if "role_id" in fields else {}
    model = _resource_models().get(info["resource_type"])
    if info["resource_type"] == "member":
        from plane.db import models as members

        model = members.ProjectMember if info["project_id"] else members.WorkspaceMember
    if model is None:
        return {}
    manager = getattr(model, "all_objects", model.objects)
    instance = manager.filter(pk=info["resource_id"]).first()
    if instance is None:
        return {}
    from plane.db import models as m

    before = {}
    for key in fields:
        try:
            # a work item's people and labels live in their own tables, with removed rows kept
            if model is m.Issue and key in ("assignee_ids", "label_ids"):
                through, column = (
                    (m.IssueAssignee, "assignee_id") if key == "assignee_ids" else (m.IssueLabel, "label_id")
                )
                before[key] = [
                    str(i)
                    for i in through.objects.filter(issue=instance, deleted_at__isnull=True).values_list(
                        column, flat=True
                    )
                ]
                continue
            if key.endswith("_ids"):
                relation = getattr(instance, key[:-4] + "s", None)
                if relation is not None and hasattr(relation, "values_list"):
                    before[key] = [str(i) for i in relation.values_list("id", flat=True)]
                    continue
            if hasattr(instance, key):
                value = getattr(instance, key)
                if not callable(value) and not hasattr(value, "_meta"):
                    before[key] = _plain(value)
        except Exception:
            continue
    return before


def read_json_body(request):
    """The request's JSON body (read before the view runs), or None."""
    content_type = request.META.get("CONTENT_TYPE", "")
    if "application/json" not in content_type:
        return None
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length <= 0 or length > MAX_BODY_BYTES:
        return None
    try:
        return json.loads(request.body or b"null")
    except (ValueError, UnicodeDecodeError):
        return None


# names of things, looked up from their ids


def _issue_label(issue):
    identifier = getattr(getattr(issue, "project", None), "identifier", "")
    return f"{identifier}-{issue.sequence_id} {issue.name}" if identifier else issue.name


def name_of(resource_type, resource_id):
    """A readable name for a thing, or "" when it can't be found (e.g. already gone)."""
    if not resource_id or not is_uuid(resource_id):
        return ""
    from plane.db import models as m

    try:
        if resource_type in ("issue", "sub-work item"):
            issue = m.Issue.all_objects.select_related("project").filter(pk=resource_id).first()
            return _issue_label(issue) if issue else ""
        lookups = {
            "project": (m.Project, "name"),
            "cycle": (m.Cycle, "name"),
            "module": (m.Module, "name"),
            "page": (m.Page, "name"),
            "view": (m.IssueView, "name"),
            "label": (m.Label, "name"),
            "state": (m.State, "name"),
            "estimate": (m.Estimate, "name"),
            "webhook": (m.Webhook, "url"),
            "teamspace": (m.ProjectTeam, "name"),
            "release": (m.ProjectRelease, "name"),
            "role": (m.WorkspaceRole, "name"),
            "bug": (m.QaBug, "title"),
            "run": (m.QaTestRun, "name"),
            "tracker": (m.QaTracker, "name"),
        }
        if resource_type == "comment":
            comment = (
                m.IssueComment.all_objects.filter(pk=resource_id).values_list("comment_stripped", flat=True).first()
            )
            return (comment or "")[:120]
        if resource_type == "member":
            member = (
                m.WorkspaceMember.all_objects.filter(pk=resource_id).select_related("member").first()
                or m.ProjectMember.all_objects.filter(pk=resource_id).select_related("member").first()
            )
            if member:
                return member.member.display_name
            user = m.User.objects.filter(pk=resource_id).values_list("display_name", flat=True).first()
            return user or ""
        if resource_type == "teamspace":
            name = m.ProjectTeam.all_objects.filter(pk=resource_id).values_list("name", flat=True).first()
            return name or m.GlobalTeam.all_objects.filter(pk=resource_id).values_list("name", flat=True).first() or ""
        if resource_type in lookups:
            model, field = lookups[resource_type]
            manager = getattr(model, "all_objects", model.objects)
            return str(manager.filter(pk=resource_id).values_list(field, flat=True).first() or "")
    except Exception:
        return ""
    return ""


def name_from_response(data):
    """The created thing's id and name from the API response."""
    if isinstance(data, list):
        data = data[0] if len(data) == 1 and isinstance(data[0], dict) else None
    if not isinstance(data, dict):
        return "", ""
    ident = str(data.get("id") or "")
    for key in ("name", "title", "display_name", "url", "email", "comment_stripped"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            if key == "name" and data.get("sequence_id") and data.get("project_detail"):
                return ident, f"{data['project_detail'].get('identifier', '')}-{data['sequence_id']} {value}"
            return ident, value[:300]
    return ident, ""


# account events (sign-ins, sign-outs, two-factor, passwords): not tied to one workspace, so they are recorded in
# every workspace the person belongs to, where each workspace's admins see them

ACCOUNT_EVENTS = {
    "sign-in",
    "sign-in-failed",
    "sign-out",
    "two-factor-confirmed",
    "two-factor-failed",
    "two-factor-setup",
    "recovery-code-used",
    "two-factor-reset",
    "password-changed",
    "password-reset",
    "password-reset-requested",
    "god-mode-sign-in",
    "god-mode-sign-out",
    "god-mode-expired",
    "god-mode-change",
    "two-factor-required",
    "two-factor-not-required",
    "response-key-created",
    "response-key-revoked",
    "telegram-connected",
    "telegram-disconnected",
    "super-admin-entered",
}


def record_account_event(user, event, request=None, details=None):
    """Record an account event (one of ACCOUNT_EVENTS) for `user`. Never raises."""
    try:
        from plane.db.models import WorkspaceActivityLog, WorkspaceMember
        from plane.utils.ip_address import get_client_ip

        if user is None or not getattr(user, "pk", None):
            return
        workspace_ids = list(
            WorkspaceMember.objects.filter(member_id=user.pk, is_active=True).values_list("workspace_id", flat=True)
        )
        if not workspace_ids:
            return
        changes = [
            {"field": key, "value": _clip(value)} for key, value in (details or {}).items() if value not in (None, "")
        ]
        ip = (get_client_ip(request) or "")[:64] if request is not None else ""
        agent = request.META.get("HTTP_USER_AGENT", "")[:500] if request is not None else ""
        WorkspaceActivityLog.objects.bulk_create(
            [
                WorkspaceActivityLog(
                    workspace_id=workspace_id,
                    actor_id=user.pk,
                    action="action",
                    resource_type="account",
                    resource_id=str(user.pk),
                    resource_name=getattr(user, "display_name", "") or getattr(user, "email", ""),
                    verb=event,
                    changes=changes,
                    method=getattr(request, "method", "") or "",
                    path=(getattr(request, "path", "") or "")[:500],
                    status_code=200,
                    ip_address=ip,
                    user_agent=agent,
                )
                for workspace_id in workspace_ids
            ]
        )
    except Exception:
        import logging

        logging.getLogger("plane.activity_log").exception("Activity log: could not record %s", event)
