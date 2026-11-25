"""Who may configure timers, override time, and see performance data."""

# Module imports
from plane.db.models import Project, ProjectMember, ProjectTeam, WorkspaceMember
from plane.db.models.project import ROLE


def is_workspace_admin(user, workspace_slug):
    return WorkspaceMember.objects.filter(
        member=user, workspace__slug=workspace_slug, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def is_workspace_member(user, workspace_slug):
    return WorkspaceMember.objects.filter(member=user, workspace__slug=workspace_slug, is_active=True).exists()


def is_project_lead_or_admin(user, workspace_slug, project_id):
    """
    Project Leads, Teamspace (Team) Leads, project Admins and workspace Admins/Owners.
    Regular members (role 15) and guests (role 5) are refused. The user must be an active project member,
    except workspace admins.
    """
    if is_workspace_admin(user, workspace_slug):
        return True

    role = (
        ProjectMember.objects.filter(member=user, workspace__slug=workspace_slug, project_id=project_id, is_active=True)
        .values_list("role", flat=True)
        .first()
    )
    if role is None:
        return False
    if role == ROLE.ADMIN.value:
        return True
    if Project.objects.filter(pk=project_id, workspace__slug=workspace_slug, project_leads=user).exists():
        return True
    return ProjectTeam.objects.filter(project_id=project_id, workspace__slug=workspace_slug, leads=user).exists()


def lead_project_ids(user, workspace_slug):
    """
    The projects where is_project_lead_or_admin holds for a non-admin: active memberships where they are a project
    Admin, the project lead or the lead of one of the project's teams.
    """
    from django.db.models import Q

    team_led = ProjectTeam.objects.filter(workspace__slug=workspace_slug, leads=user).values_list(
        "project_id", flat=True
    )
    return [
        str(project_id)
        for project_id in ProjectMember.objects.filter(member=user, workspace__slug=workspace_slug, is_active=True)
        .filter(Q(role=ROLE.ADMIN.value) | Q(project__project_leads=user) | Q(project_id__in=team_led))
        .values_list("project_id", flat=True)
        .distinct()
    ]


def is_any_lead_or_admin(user, workspace_slug):
    """Workspace admins, or a project lead / teamspace lead anywhere in the workspace."""
    if is_workspace_admin(user, workspace_slug):
        return True
    if not is_workspace_member(user, workspace_slug):
        return False
    if Project.objects.filter(workspace__slug=workspace_slug, project_leads=user, archived_at__isnull=True).exists():
        return True
    return ProjectTeam.objects.filter(workspace__slug=workspace_slug, leads=user).exists()
