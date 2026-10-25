# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework.exceptions import PermissionDenied

# Module imports
from plane.db.models import (
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamActivity,
    ProjectTeamMember,
    WorkspaceMember,
)
from plane.db.models.project import ROLE


def get_project_with_teamspaces(slug, project_id):
    """Return the project, refusing access when the project has not enabled teamspaces."""
    project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
    if not project.teamspace_view:
        raise PermissionDenied("Teamspaces are not enabled for this project.")
    return project


def get_project_team(slug, project_id, team_id):
    """
    Fetch a teamspace strictly inside the given workspace and project.
    A teamspace id that belongs to another project resolves to 404, never to that project's data.
    """
    get_project_with_teamspaces(slug, project_id)
    return get_object_or_404(
        ProjectTeam.objects.select_related("project", "workspace"),
        pk=team_id,
        project_id=project_id,
        workspace__slug=slug,
    )


def get_project_role(user, slug, project_id):
    return (
        ProjectMember.objects.filter(member=user, workspace__slug=slug, project_id=project_id, is_active=True)
        .values_list("role", flat=True)
        .first()
    )


def is_project_admin(user, slug, project_id):
    """Project admins, or workspace admins that are members of the project (same rule as allow_permission)."""
    role = get_project_role(user, slug, project_id)
    if role is None:
        return False
    if role == ROLE.ADMIN.value:
        return True
    return WorkspaceMember.objects.filter(
        member=user, workspace__slug=slug, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def team_member_ids(team):
    return ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True)


def is_team_member(user, team):
    return ProjectTeamMember.objects.filter(team=team, member=user).exists()


def team_issue_ids(team):
    """Subquery of the ids of the project's work items assigned to at least one teamspace member."""
    return IssueAssignee.objects.filter(
        project_id=team.project_id,
        assignee_id__in=team_member_ids(team),
        issue__deleted_at__isnull=True,
    ).values("issue_id")


def team_issue_queryset(team):
    return Issue.issue_objects.filter(project_id=team.project_id, id__in=team_issue_ids(team))


def record_team_activity(
    team, actor, verb, field=None, old_value=None, new_value=None, old_identifier=None, new_identifier=None
):
    ProjectTeamActivity.objects.create(
        team=team,
        project_id=team.project_id,
        workspace_id=team.workspace_id,
        actor=actor,
        verb=verb,
        field=field,
        old_value=None if old_value is None else str(old_value),
        new_value=None if new_value is None else str(new_value),
        old_identifier=old_identifier,
        new_identifier=new_identifier,
    )
