"""
Who may see and change each part of a tracker. A tracker keeps, per tab, the teamspaces that may view it and those
that may edit it; an empty list means every project member. Admins (of the project or the workspace) always may.
The intake is decided (accepted, declined, reopened) by the project's managers and admins only.
"""

# Django imports
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied

# Module imports
from plane.db.models import GlobalTeamMember, ProjectMember, WorkspaceMember

ADMIN = 20
TABS = {
    "overview": "the overview",
    "cases": "test cases",
    "runs": "test runs",
    "issues": "issues",
    "report": "the report",
    "intake": "the intake",
}
# a tracker without test cases has only these
ISSUE_TABS = ("issues", "report", "intake")


def tracker_tabs(tracker):
    return list(TABS) if tracker.has_test_cases else list(ISSUE_TABS)


def clean_permissions(value, team_ids):
    """The permissions as saved: known tabs, each with view and edit lists of the given teamspace ids."""
    if not isinstance(value, dict):
        raise ValueError("Send the permissions as an object of tabs.")
    result = {}
    for tab, rule in value.items():
        if tab not in TABS:
            raise ValueError(f"{tab} is not a tab.")
        if not isinstance(rule, dict):
            raise ValueError(f"Send {tab} as view and edit lists.")
        cleaned = {}
        for right in ("view", "edit"):
            ids = rule.get(right, [])
            if not isinstance(ids, list) or any(str(i) not in team_ids for i in ids):
                raise ValueError(f"Choose teamspaces of this workspace for {tab}.")
            cleaned[right] = sorted({str(i) for i in ids})
        if cleaned["view"] or cleaned["edit"]:
            result[tab] = cleaned
    return result


def is_admin(project, user):
    return (
        ProjectMember.objects.filter(project=project, member=user, role=ADMIN, is_active=True).exists()
        or WorkspaceMember.objects.filter(workspace_id=project.workspace_id, member=user, role=ADMIN).exists()
    )


def is_project_manager(project, user):
    return project.project_managers.filter(pk=user.pk).exists()


def user_team_ids(workspace_id, user):
    return {
        str(t)
        for t in GlobalTeamMember.objects.filter(
            Q(team__deleted_at__isnull=True), workspace_id=workspace_id, member=user
        ).values_list("team_id", flat=True)
    }


def tracker_access(tracker, project, user, admin=None, teams=None):
    """For each of the tracker's tabs, whether the user may view and edit it."""
    if admin is None:
        admin = is_admin(project, user)
    if admin:
        return {tab: {"view": True, "edit": True} for tab in tracker_tabs(tracker)}
    if teams is None:
        teams = user_team_ids(project.workspace_id, user)
    rules = tracker.permissions or {}
    access = {}
    for tab in tracker_tabs(tracker):
        view, edit = set(rules.get(tab, {}).get("view", [])), set(rules.get(tab, {}).get("edit", []))
        # being allowed to edit includes viewing; with no edit list, whoever views may edit
        can_view = not view or bool(teams & view) or bool(teams & edit)
        can_edit = bool(teams & edit) if edit else can_view
        access[tab] = {"view": can_view, "edit": can_edit}
    # the project's managers decide the intake, whatever the teamspaces
    if "intake" in access:
        manager = is_project_manager(project, user)
        access["intake"] = {"view": access["intake"]["view"] or manager, "edit": manager}
    return access


def require_access(tracker, project, user, tab, edit=False):
    # a tab the tracker does not have (test cases on Security ...) is the view's to refuse
    if tab not in tracker_tabs(tracker):
        return
    allowed = tracker_access(tracker, project, user)[tab]
    if not allowed["edit" if edit else "view"]:
        if tab == "intake" and edit:
            raise PermissionDenied("Only the project's managers and admins decide the intake.")
        verb = "change" if edit else "see"
        raise PermissionDenied(f"Your teamspace can't {verb} {TABS[tab]} in {tracker.name}.")
