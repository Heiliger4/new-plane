"""
What people may do with work items. Each global teamspace (Frontend, Backend...) sets one of three levels for its
people: create and edit (which includes moving), move only (change the state and the assignees, reorder; not create,
edit or delete), or view only. Workspace admins can always do everything. Separately, a teamspace may decide intake
(accept or decline intake work items) in the projects it works on; project and workspace admins always can.
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import GlobalTeam, GlobalTeamMember, WorkspaceMember

ADMIN = 20

# What "moving" a work item may change: its state (a column on the board), its position and who it is assigned to
MOVE_FIELDS = {"state", "state_id", "sort_order", "assignee_ids"}
# Identity the board sends along with a move (dragging a card); read-only, so they change nothing
IDENTITY_FIELDS = {"id", "project_id"}

CREATE_DENIED = "Your teamspace can't create work items. Ask an admin to allow it in Settings > Teamspaces."
EDIT_DENIED = "Your teamspace can only move work items (change their state, assignees or order), not edit them."
MOVE_DENIED = "Your teamspace can only view work items. Ask an admin to change it in Settings > Teamspaces."


def is_workspace_admin(user, workspace_id=None, workspace_slug=None):
    members = WorkspaceMember.objects.filter(member=user, is_active=True, role=ADMIN)
    if workspace_id:
        return members.filter(workspace_id=workspace_id).exists()
    return members.filter(workspace__slug=workspace_slug).exists()


def _teamspace_allows(user, field, workspace_id=None, workspace_slug=None):
    """Whether the person's teamspace has `field` on (their workspace's default teamspace if they have none)."""
    memberships = GlobalTeamMember.objects.filter(member=user, team__deleted_at__isnull=True)
    teams = GlobalTeam.objects.all()
    if workspace_id:
        memberships = memberships.filter(workspace_id=workspace_id)
        teams = teams.filter(workspace_id=workspace_id)
    else:
        memberships = memberships.filter(workspace__slug=workspace_slug)
        teams = teams.filter(workspace__slug=workspace_slug)
    flags = list(memberships.values_list(f"team__{field}", flat=True))
    if flags:
        return any(flags)
    # not in a teamspace yet: they follow the default teamspace, which new members join
    default = teams.filter(is_default=True).values_list(field, flat=True).first()
    return True if default is None else default


def can_create_work_items(user, workspace_id=None, workspace_slug=None):
    if is_workspace_admin(user, workspace_id=workspace_id, workspace_slug=workspace_slug):
        return True
    return _teamspace_allows(user, "can_create_work_items", workspace_id=workspace_id, workspace_slug=workspace_slug)


def can_move_work_items(user, workspace_id=None, workspace_slug=None):
    """Moving (state or order) is allowed to whoever may create and edit, or whose teamspace allows moving."""
    if can_create_work_items(user, workspace_id=workspace_id, workspace_slug=workspace_slug):
        return True
    return _teamspace_allows(user, "can_move_work_items", workspace_id=workspace_id, workspace_slug=workspace_slug)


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


def can_decide_intake(user, workspace_slug, project_id):
    """Accept or decline intake work items: workspace and project admins, and teamspaces that decide intake."""
    from plane.db.models import ProjectMember

    if is_workspace_admin(user, workspace_slug=workspace_slug):
        return True
    if ProjectMember.objects.filter(
        member=user, project_id=project_id, workspace__slug=workspace_slug, is_active=True, role=ADMIN
    ).exists():
        return True
    return str(project_id) in intake_project_ids(user, workspace_slug)


def create_denied_response():
    return Response({"error": CREATE_DENIED}, status=status.HTTP_403_FORBIDDEN)


def edit_denied_response():
    return Response({"error": EDIT_DENIED}, status=status.HTTP_403_FORBIDDEN)


def move_denied_response():
    return Response({"error": MOVE_DENIED}, status=status.HTTP_403_FORBIDDEN)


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
