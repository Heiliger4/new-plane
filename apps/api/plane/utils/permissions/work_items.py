"""
What people may do with work items. Each global teamspace (Frontend, Backend...) sets a grid for its people: create,
and view / edit / move / delete each for their own work items (created by them or assigned to them; for delete, created
by them) and for others'. Teamspaces saved before the grid existed keep one of three levels, read as a grid: create and
edit (which includes moving), move only (change the state and the assignees, reorder), or view only. Workspace admins
can always do everything. Separately, a teamspace may decide intake
(accept or decline intake work items) in the projects it works on; project and workspace admins always can. Project
admins may also set start and due dates, the estimate and the priority in their projects whatever their teamspace
allows, and only they (and workspace admins) set a work item's modules and releases.
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import GlobalTeam, GlobalTeamMember, Issue, IssueAssignee, WorkspaceMember

ADMIN = 20

# The work item permissions grid. "own" is a work item the person created or is assigned to (for delete: created)
PERMISSION_KEYS = (
    "create",
    "view_own",
    "view_others",
    "edit_own",
    "edit_others",
    "move_own",
    "move_others",
    "delete_own",
    "delete_others",
    # importing from Excel: new work items (into the Backlog), and updates to their own / others' work items. Off
    # unless a teamspace turns them on; each update still needs the edit boxes of the fields it changes.
    "import_create",
    "import_edit_own",
    "import_edit_others",
)
# Viewing can't be switched off yet: hiding work items would mean filtering every list, board, search and dashboard
ALWAYS_ON = ("view_own", "view_others")
WHOSE = ("own", "others")

# Work item properties with their own boxes ("fields" in the grid), the group they belong to (edit or move) and the
# fields an update sends for them. A property without its own box follows its group.
PROPERTIES = {
    "title_description": (
        "edit",
        {"name", "description_html", "description", "description_binary", "description_stripped"},
    ),
    "state": ("move", {"state", "state_id"}),
    "assignees": ("move", {"assignee_ids", "assignees"}),
    "priority": ("edit", {"priority"}),
    "start_date": ("edit", {"start_date", "start_time"}),
    "target_date": ("edit", {"target_date", "target_time"}),
    "estimate": ("edit", {"estimate_point"}),
    "parent": ("edit", {"parent_id", "parent"}),
    "labels": ("edit", {"label_ids", "labels"}),
}
PROPERTY_LABELS = {
    "title_description": "title and description",
    "state": "state",
    "assignees": "assignees",
    "priority": "priority",
    "start_date": "start date",
    "target_date": "due date",
    "estimate": "estimate",
    "parent": "parent",
    "labels": "labels",
}
PROPERTY_OF = {field: prop for prop, (_, fields) in PROPERTIES.items() for field in fields}


def resolve_fields(grid, stored=None):
    """Every property's own / others' box: the stored one, else its group's (edit or move)."""
    stored = stored if isinstance(stored, dict) else {}
    result = {}
    for prop, (group, _) in PROPERTIES.items():
        saved = stored.get(prop) if isinstance(stored.get(prop), dict) else {}
        result[prop] = {
            whose: saved[whose] if isinstance(saved.get(whose), bool) else bool(grid[f"{group}_{whose}"])
            for whose in WHOSE
        }
    return result


def _grid(*allowed):
    grid = {key: key in allowed or key in ALWAYS_ON for key in PERMISSION_KEYS}
    grid["fields"] = resolve_fields(grid)
    return grid


# The levels teamspaces had before the grid, and quick presets for it. "full" deletes only the person's own work items;
# project admins delete any (as before the grid).
PRESETS = {
    "full": _grid("create", "edit_own", "edit_others", "move_own", "move_others", "delete_own"),
    "no_delete": _grid("create", "edit_own", "edit_others", "move_own", "move_others"),
    "move": _grid("move_own", "move_others"),
    "view": _grid(),
}
ALL_ALLOWED = {key: True for key in PERMISSION_KEYS}
ALL_ALLOWED["fields"] = resolve_fields(ALL_ALLOWED)

# What "moving" a work item may change: its state (a column on the board), its position and who it is assigned to
# "handoff" carries a move's new due date and note when it hands work to another teamspace (part of the move)
MOVE_FIELDS = {"state", "state_id", "sort_order", "assignee_ids", "handoff"}
# What a project admin may change in their project whatever their teamspace allows: the dates, estimate and priority
PROJECT_ADMIN_FIELDS = {"start_date", "start_time", "target_date", "target_time", "estimate_point", "priority"}
# Identity the board sends along with a move (dragging a card); read-only, so they change nothing
IDENTITY_FIELDS = {"id", "project_id"}

CREATE_DENIED = "Your teamspace can't create work items. Ask an admin to allow it in Settings > Teamspaces."
IMPORT_CREATE_DENIED = "Your teamspace can't import new work items. Ask an admin to allow it in Settings > Teamspaces."
IMPORT_EDIT_DENIED = "Your teamspace can't update this work item by import. Ask an admin in Settings > Teamspaces."
PROJECT_ADMIN_DENIED = "Only project admins can change a work item's modules or releases."
EDIT_DENIED = "Your teamspace can only move work items (change their state, assignees or order), not edit them."
EDIT_OTHERS_DENIED = "Your teamspace can't edit work items created by others. Ask an admin in Settings > Teamspaces."
MOVE_DENIED = "Your teamspace can only view work items. Ask an admin to change it in Settings > Teamspaces."
MOVE_OTHERS_DENIED = "Your teamspace can't move work items created by others. Ask an admin in Settings > Teamspaces."
DELETE_DENIED = "Your teamspace can't delete this work item. Ask an admin to allow it in Settings > Teamspaces."


def legacy_permissions(can_create, can_move):
    """A teamspace saved before the grid: its level read as a grid (exactly what the level allowed)."""
    if can_create:
        return _copy(PRESETS["full"])
    return _copy(PRESETS["move" if can_move else "view"])


def _copy(grid):
    return {**grid, "fields": {prop: dict(boxes) for prop, boxes in grid["fields"].items()}}


def team_permissions(team):
    """A teamspace's grid: the one an admin saved, or its old level read as one."""
    grid = team.work_item_permissions if isinstance(team, GlobalTeam) else team.get("work_item_permissions")
    if isinstance(grid, dict) and grid:
        result = {key: bool(grid.get(key)) or key in ALWAYS_ON for key in PERMISSION_KEYS}
        result["fields"] = resolve_fields(result, grid.get("fields"))
        return result
    if isinstance(team, GlobalTeam):
        return legacy_permissions(team.can_create_work_items, team.can_move_work_items)
    return legacy_permissions(team.get("can_create_work_items"), team.get("can_move_work_items"))


def clean_permissions(value):
    """(grid, None) for a valid grid from the app, or (None, error message)."""
    if not isinstance(value, dict):
        return None, "work_item_permissions must be an object."
    unknown = set(value) - set(PERMISSION_KEYS) - {"fields"}
    if unknown:
        return None, f"Unknown work item permissions: {', '.join(sorted(unknown))}."
    for key, allowed in value.items():
        if key != "fields" and not isinstance(allowed, bool):
            return None, f"{key} must be true or false."
    fields = value.get("fields", {})
    if not isinstance(fields, dict) or set(fields) - set(PROPERTIES):
        return None, "fields must map work item properties to their own / others' boxes."
    for prop, boxes in fields.items():
        if (
            not isinstance(boxes, dict)
            or set(boxes) - set(WHOSE)
            or not all(isinstance(v, bool) for v in boxes.values())
        ):
            return None, f"{prop} must be {{own: true/false, others: true/false}}."
    grid = {key: bool(value.get(key)) or key in ALWAYS_ON for key in PERMISSION_KEYS}
    grid["fields"] = resolve_fields(grid, fields)
    return grid, None


def legacy_flags(grid):
    """The old two flags kept in step with a grid, for code and clients that still read them."""
    return {
        "can_create_work_items": bool(grid["create"]),
        "can_move_work_items": bool(grid["move_own"] or grid["move_others"]),
    }


def is_workspace_admin(user, workspace_id=None, workspace_slug=None):
    from plane.utils.permissions.access import super_admin_ids

    members = WorkspaceMember.objects.filter(member=user, is_active=True)
    # the Super Admin counts as an admin in every workspace they belong to, whatever their role there
    if getattr(user, "pk", None) not in super_admin_ids():
        members = members.filter(role=ADMIN)
    if workspace_id:
        return members.filter(workspace_id=workspace_id).exists()
    return members.filter(workspace__slug=workspace_slug).exists()


TEAM_FIELDS = ("can_create_work_items", "can_move_work_items", "work_item_permissions")


def _teamspace_permissions(user, workspace_id=None, workspace_slug=None):
    """
    The grid from the person's teamspaces: a box is on when any of their teamspaces has it on. Not in a teamspace yet:
    the workspace's default teamspace, which new members join; no default teamspace: everything.
    """
    memberships = GlobalTeamMember.objects.filter(member=user, team__deleted_at__isnull=True)
    teams = GlobalTeam.objects.all()
    if workspace_id:
        memberships = memberships.filter(workspace_id=workspace_id)
        teams = teams.filter(workspace_id=workspace_id)
    else:
        memberships = memberships.filter(workspace__slug=workspace_slug)
        teams = teams.filter(workspace__slug=workspace_slug)
    rows = list(teams.filter(id__in=memberships.values("team_id")).values(*TEAM_FIELDS))
    if not rows:
        rows = list(teams.filter(is_default=True).values(*TEAM_FIELDS)[:1])
    if not rows:
        # no default teamspace: what the old "create and edit" level allowed
        return _copy(PRESETS["full"])
    grids = [team_permissions(row) for row in rows]
    result = {key: any(grid[key] for grid in grids) for key in PERMISSION_KEYS}
    result["fields"] = {
        prop: {whose: any(grid["fields"][prop][whose] for grid in grids) for whose in WHOSE} for prop in PROPERTIES
    }
    return result


def work_item_permissions(user, workspace_id=None, workspace_slug=None):
    """What the person may do with work items: everything for workspace admins, else their teamspaces' grid."""
    if is_workspace_admin(user, workspace_id=workspace_id, workspace_slug=workspace_slug):
        return _copy(ALL_ALLOWED)
    return _teamspace_permissions(user, workspace_id=workspace_id, workspace_slug=workspace_slug)


def can_create_work_items(user, workspace_id=None, workspace_slug=None):
    return work_item_permissions(user, workspace_id=workspace_id, workspace_slug=workspace_slug)["create"]


def can_move_work_items(user, workspace_id=None, workspace_slug=None):
    """Whether the person may move some work items (their own or others'), e.g. when accepting an intake item."""
    grid = work_item_permissions(user, workspace_id=workspace_id, workspace_slug=workspace_slug)
    return grid["move_own"] or grid["move_others"]


def can_edit_work_items(user, workspace_id=None, workspace_slug=None):
    """Whether the person may edit some work items (their own or others')."""
    grid = work_item_permissions(user, workspace_id=workspace_id, workspace_slug=workspace_slug)
    return grid["edit_own"] or grid["edit_others"]


def is_own_work_item(user, issue_id):
    """A work item the person created or is assigned to."""
    if Issue.all_objects.filter(pk=issue_id, created_by=user).exists():
        return True
    return IssueAssignee.objects.filter(issue_id=issue_id, assignee=user, deleted_at__isnull=True).exists()


def intake_project_ids(user, workspace_slug):
    """Projects whose intake the person may decide through a teamspace that decides intake and works on them."""
    from plane.db.models import ProjectTeam

    team_ids = GlobalTeamMember.objects.filter(
        member=user,
        workspace__slug=workspace_slug,
        team__deleted_at__isnull=True,
        team__can_decide_intake=True,
    ).values_list("team_id", flat=True)
    return {
        str(project_id)
        for project_id in ProjectTeam.objects.filter(
            global_team_id__in=team_ids, workspace__slug=workspace_slug, deleted_at__isnull=True
        ).values_list("project_id", flat=True)
    }


def is_project_admin(user, workspace_slug, project_id):
    """Admin of the project, or of the workspace (who can do everything)."""
    from plane.db.models import ProjectMember

    if is_workspace_admin(user, workspace_slug=workspace_slug):
        return True
    return ProjectMember.objects.filter(
        member=user, project_id=project_id, workspace__slug=workspace_slug, is_active=True, role=ADMIN
    ).exists()


def work_item_update_denied(user, workspace_slug, project_id, data, issue_id=None):
    """
    The refusal for a work item update the person's teamspace doesn't allow, or None when it's allowed. Project admins
    set start and due dates, the estimate and the priority whatever their teamspace; the rest of the update follows
    the teamspace's grid, for the person's own work items or for others'.
    """
    changes = set(data.keys()) - IDENTITY_FIELDS if data else set()
    if changes & PROJECT_ADMIN_FIELDS and is_project_admin(user, workspace_slug, project_id):
        changes -= PROJECT_ADMIN_FIELDS
        if not changes:
            return None
    grid = work_item_permissions(user, workspace_slug=workspace_slug)
    whose = "own" if issue_id is None or is_own_work_item(user, issue_id) else "others"
    if not changes:
        # nothing but the identity: treated as an edit, as before the grid
        changes = {"name"} if not grid[f"edit_{whose}"] else set()
    for field in sorted(changes):
        prop = PROPERTY_OF.get(field)
        group = PROPERTIES[prop][0] if prop else ("move" if field in MOVE_FIELDS else "edit")
        allowed = grid["fields"][prop][whose] if prop else grid[f"{group}_{whose}"]
        if allowed:
            continue
        if prop and grid[f"{group}_{whose}"]:
            # the group is allowed but this property's box is off
            return property_denied_response(prop, whose)
        # the "others" message only when they could do it to their own work items: otherwise the level's own message
        if group == "move":
            return move_denied_response("others" if grid["move_own"] else "own")
        return edit_denied_response("others" if grid["edit_own"] else "own")
    return None


def work_item_delete_denied(user, workspace_slug, project_id, issue_id):
    """
    The refusal for deleting a work item, or None when it's allowed: the person's own (created by them) needs "delete
    own", someone else's "delete others". Project admins delete any work item when their grid allows deleting at all.
    """
    grid = work_item_permissions(user, workspace_slug=workspace_slug)
    if Issue.all_objects.filter(pk=issue_id, created_by=user).exists():
        allowed = grid["delete_own"]
    elif is_project_admin(user, workspace_slug, project_id):
        allowed = grid["delete_own"] or grid["delete_others"]
    else:
        allowed = grid["delete_others"]
    return None if allowed else delete_denied_response()


def can_delete_work_items(user, workspace_slug, project_id):
    """Whether a project admin's grid lets them delete work items at all (bulk delete is for project admins)."""
    grid = work_item_permissions(user, workspace_slug=workspace_slug)
    return grid["delete_own"] or grid["delete_others"]


def can_set_work_item_dates(user, workspace_slug, project_id):
    """Start and due dates: whoever may edit work items, and project admins in their projects."""
    fields = work_item_permissions(user, workspace_slug=workspace_slug)["fields"]
    can_set = any(fields[prop][whose] for prop in ("start_date", "target_date") for whose in WHOSE)
    return can_set or is_project_admin(user, workspace_slug, project_id)


def can_decide_intake(user, workspace_slug, project_id):
    """Accept or decline intake work items: workspace and project admins, and teamspaces that decide intake."""
    if is_workspace_admin(user, workspace_slug=workspace_slug):
        return True
    if is_project_admin(user, workspace_slug, project_id):
        return True
    return str(project_id) in intake_project_ids(user, workspace_slug)


def create_denied_response():
    return Response({"error": CREATE_DENIED}, status=status.HTTP_403_FORBIDDEN)


def project_admin_denied_response():
    return Response({"error": PROJECT_ADMIN_DENIED}, status=status.HTTP_403_FORBIDDEN)


def edit_denied_response(whose="own"):
    message = EDIT_OTHERS_DENIED if whose == "others" else EDIT_DENIED
    return Response({"error": message}, status=status.HTTP_403_FORBIDDEN)


def move_denied_response(whose="own"):
    message = MOVE_OTHERS_DENIED if whose == "others" else MOVE_DENIED
    return Response({"error": message}, status=status.HTTP_403_FORBIDDEN)


def property_denied_response(prop, whose):
    whose_text = "your own work items" if whose == "own" else "work items created by others"
    return Response(
        {
            "error": f"Your teamspace can't change the {PROPERTY_LABELS[prop]} of {whose_text}. "
            "Ask an admin in Settings > Teamspaces > Permissions."
        },
        status=status.HTTP_403_FORBIDDEN,
    )


def delete_denied_response():
    return Response({"error": DELETE_DENIED}, status=status.HTTP_403_FORBIDDEN)


def is_move_only(data):
    """True when an update only moves the work item (state, assignees or order)."""
    changes = set(data.keys()) - IDENTITY_FIELDS if data else set()
    return bool(changes) and changes <= MOVE_FIELDS


def can_create_workspace(user):
    """
    Only the Super Admin (an instance admin) creates workspaces. On a brand-new instance with no
    Super Admin and no workspace yet, the first person can create one.
    """
    from plane.db.models import Workspace
    from plane.license.models import InstanceAdmin

    if InstanceAdmin.objects.filter(user=user).exists():
        return True
    return not InstanceAdmin.objects.exists() and not Workspace.objects.exists()
