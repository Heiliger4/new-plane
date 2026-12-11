"""
Who approves a developer's delay case, step by step: the leads of their teamspace(s) in the work item's project, then
those teamspaces' directors, then the project's CTOs; a step nobody holds is skipped (never handed to everyone with the
role). Nobody approves their own case. Workspace admins can always act, and decide when nobody holds a role in the
chain.
"""

# Module imports
from django.db.models import Q as models_q

from plane.db.models import Project, ProjectMember, ProjectTeam, User, WorkspaceMember
from plane.utils.directors import director_ids

ADMIN = 20
CHAIN = ("team_lead", "director", "cto")
ROLE_LABELS = {
    "developer": "Developer",
    "team_lead": "Team Lead",
    "director": "Director",
    "cto": "CTO",
    "admin": "Admin",
    "system": "System",
}


def _active(workspace_id, user_ids):
    """The ids (as text) of active, non-bot workspace members among `user_ids`, in a stable order."""
    ids = {str(user_id) for user_id in user_ids if user_id}
    if not ids:
        return []
    active = WorkspaceMember.objects.filter(
        workspace_id=workspace_id, member_id__in=ids, is_active=True, member__is_bot=False
    ).values_list("member_id", flat=True)
    return sorted(str(member_id) for member_id in active)


def admin_ids(workspace_id):
    return _active(
        workspace_id,
        WorkspaceMember.objects.filter(workspace_id=workspace_id, role=ADMIN, is_active=True).values_list(
            "member_id", flat=True
        ),
    )


def final_fallback_ids(workspace_id):
    """
    Who gives the final approval when nobody holds a director or CTO role for a case: the instance's Super Admins in
    this workspace, else its owner. Admins and Managers never do.
    """
    from plane.db.models import Workspace
    from plane.utils.permissions.access import super_admin_ids

    supers = _active(workspace_id, super_admin_ids())
    if supers:
        return supers
    owner_id = Workspace.objects.filter(pk=workspace_id).values_list("owner_id", flat=True).first()
    return _active(workspace_id, [owner_id])


def admin_role_ids(workspace_id):
    """
    The workspace's Admins: members with the Admin role itself, not the roles built on it (Director, C-Suite or a
    custom role with Admin access). They decide a case when nobody else can, and get it when it escalates past the top
    of the chain.
    """
    admins = _active(
        workspace_id,
        WorkspaceMember.objects.filter(workspace_id=workspace_id, role=ADMIN, is_active=True)
        .filter(models_q(custom_role__isnull=True) | models_q(custom_role__key="admin"))
        .values_list("member_id", flat=True),
    )
    if admins:
        return admins
    # no member has the Admin role itself: the workspace's owner, never every admin-level member (Directors, C-Suite...)
    from plane.db.models import Workspace

    owner_id = Workspace.objects.filter(pk=workspace_id).values_list("owner_id", flat=True).first()
    return _active(workspace_id, [owner_id])


def is_super_admin(user_id):
    """The instance's Super Admin: every privilege, every decision, in every workspace they belong to."""
    from plane.utils.permissions.access import super_admin_ids

    return bool(user_id) and str(user_id) in {str(admin_id) for admin_id in super_admin_ids()}


def is_workspace_admin(workspace_id, user_id):
    members = WorkspaceMember.objects.filter(workspace_id=workspace_id, member_id=user_id, is_active=True)
    if is_super_admin(user_id):
        return members.exists()
    return members.filter(role=ADMIN).exists()


def developer_teams(project_id, developer_id):
    """The developer's project teamspaces in the work item's project."""
    return ProjectTeam.objects.filter(
        project_id=project_id,
        team_members__member_id=developer_id,
        team_members__deleted_at__isnull=True,
        deleted_at__isnull=True,
    ).distinct()


def chain_holders(workspace_id, project_id, developer_id):
    """{step: [user ids]} for the case's approval chain, without the developer."""
    teams = list(developer_teams(project_id, developer_id)) if project_id and developer_id else []
    leads = User.objects.filter(leading_project_teams__in=teams).values_list("id", flat=True)
    # the teamspace's own directors; without one the project's CTO gives the final approval, and without a CTO either
    # the workspace's Directors do
    directors = list(User.objects.filter(directing_project_teams__in=teams).values_list("id", flat=True))
    ctos = list(Project.objects.filter(pk=project_id).values_list("ctos", flat=True)) if project_id else []
    if not directors and not _active(workspace_id, [cto for cto in ctos if cto]):
        directors = list(director_ids(workspace_id))
    holders = {
        "team_lead": _active(workspace_id, leads),
        "director": _active(workspace_id, directors),
        "cto": _active(workspace_id, [cto for cto in ctos if cto]),
    }
    developer = str(developer_id) if developer_id else None
    return {step: [user_id for user_id in ids if user_id != developer] for step, ids in holders.items()}


def teamspace_leads_and_directors(workspace_id, project_id, member_id):
    """The active leads and directors of the member's own teamspaces in a project."""
    teams = list(developer_teams(project_id, member_id))
    if not teams:
        return []
    leads = User.objects.filter(leading_project_teams__in=teams).values_list("id", flat=True)
    directors = User.objects.filter(directing_project_teams__in=teams).values_list("id", flat=True)
    return _active(workspace_id, [*leads, *directors])


def roles_of(workspace_id, project_id, developer_id, user_id):
    """The chain steps `user_id` holds for this case, in chain order."""
    holders = chain_holders(workspace_id, project_id, developer_id)
    return [step for step in CHAIN if str(user_id) in holders[step]]


def deadline_approver_ids(workspace_id, project_id):
    """
    Who sets a work item's due date as an approved deadline in this project: workspace admins and Directors, project
    admins, project leads, Project Managers and CTOs, and the leads and directors of the project's teamspaces.
    """
    ids = set(admin_ids(workspace_id)) | set(director_ids(workspace_id))
    if project_id:
        ids |= {
            str(member_id)
            for member_id in ProjectMember.objects.filter(
                project_id=project_id, role=ADMIN, is_active=True
            ).values_list("member_id", flat=True)
        }
        project = Project.objects.filter(pk=project_id).first()
        if project is not None:
            for role in ("project_leads", "project_managers", "ctos"):
                ids |= {str(user_id) for user_id in getattr(project, role).values_list("id", flat=True)}
        teams = ProjectTeam.objects.filter(project_id=project_id, deleted_at__isnull=True)
        ids |= {
            str(user_id)
            for user_id in User.objects.filter(leading_project_teams__in=teams).values_list("id", flat=True)
        }
        ids |= {
            str(user_id)
            for user_id in User.objects.filter(directing_project_teams__in=teams).values_list("id", flat=True)
        }
    return set(_active(workspace_id, ids))


def can_approve_deadlines(workspace_id, project_id, user_id):
    return str(user_id) in deadline_approver_ids(workspace_id, project_id)


def display_name(user):
    if user is None:
        return ""
    full = f"{user.first_name or ''} {user.last_name or ''}".strip()
    return full or user.display_name or user.email


# ranks for setting due dates while deadline approvals are on: a date someone set can't be changed by a lower rank
LEVEL_MEMBER, LEVEL_LEAD, LEVEL_DIRECTOR, LEVEL_CTO, LEVEL_ADMIN = 0, 1, 2, 3, 4
LEVEL_LABELS = {0: "a member", 1: "a team lead", 2: "a director", 3: "a CTO", 4: "an admin"}
STEP_LEVELS = {
    "developer": LEVEL_MEMBER,
    "team_lead": LEVEL_LEAD,
    "director": LEVEL_DIRECTOR,
    "cto": LEVEL_CTO,
    "admin": LEVEL_ADMIN,
}


def level_of(workspace_id, project_id, user_id):
    """
    Someone's rank for a project's due dates: workspace admin, the project's CTO, a director (of one of its
    teamspaces, or the workspace's Directors), a team lead (of one of its teamspaces, or the project's leads, Project
    Managers and admins), else member.
    """
    if not user_id:
        return LEVEL_MEMBER
    if is_workspace_admin(workspace_id, user_id):
        return LEVEL_ADMIN
    if project_id is None:
        return LEVEL_MEMBER
    if Project.objects.filter(pk=project_id, ctos=user_id).exists():
        return LEVEL_CTO
    teams = ProjectTeam.objects.filter(project_id=project_id, deleted_at__isnull=True)
    if teams.filter(directors=user_id).exists() or str(user_id) in director_ids(workspace_id):
        return LEVEL_DIRECTOR
    if (
        teams.filter(leads=user_id).exists()
        or Project.objects.filter(pk=project_id)
        .filter(models_q(project_leads=user_id) | models_q(project_managers=user_id))
        .exists()
        or ProjectMember.objects.filter(project_id=project_id, member_id=user_id, role=ADMIN, is_active=True).exists()
    ):
        return LEVEL_LEAD
    return LEVEL_MEMBER
