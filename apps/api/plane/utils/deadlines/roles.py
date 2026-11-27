"""
Who approves a developer's delay case, step by step: the leads of their teamspace(s) in the work item's project, then
those teamspaces' directors (the workspace's Directors when the teamspace has none), then the project's CTOs. Nobody
approves their own case. Workspace admins can always act, and decide when nobody holds a role in the chain.
"""

# Module imports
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


def is_workspace_admin(workspace_id, user_id):
    return WorkspaceMember.objects.filter(
        workspace_id=workspace_id, member_id=user_id, role=ADMIN, is_active=True
    ).exists()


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
    directors = list(User.objects.filter(directing_project_teams__in=teams).values_list("id", flat=True))
    if not directors:
        # a teamspace without directors (or no teamspace): the workspace's Directors oversee it
        directors = list(director_ids(workspace_id))
    ctos = Project.objects.filter(pk=project_id).values_list("ctos", flat=True) if project_id else []
    holders = {
        "team_lead": _active(workspace_id, leads),
        "director": _active(workspace_id, directors),
        "cto": _active(workspace_id, [cto for cto in ctos if cto]),
    }
    developer = str(developer_id) if developer_id else None
    return {step: [user_id for user_id in ids if user_id != developer] for step, ids in holders.items()}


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
