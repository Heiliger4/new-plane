"""Who may see KPI scores, rate whom, and change templates."""

# Django imports
from django.db.models import Q

# Module imports
from plane.db.models import WorkspaceMember, ProjectTeam
from plane.utils.permissions.access import member_permissions
from plane.utils.permissions.registry import KPI_RATE_TEAM_LEADS, KPI_RECALCULATE


def leads_or_directs_a_team(user, workspace_slug):
    return ProjectTeam.objects.filter(Q(leads=user) | Q(directors=user), workspace__slug=workspace_slug).exists()


def can_view_all_scores(user, workspace_slug):
    """
    Everyone who works in the workspace (members and admins, not guests) sees the whole leaderboard and anyone's
    scorecard: scores are shared across the workspace, grouped by teamspace.
    """
    return WorkspaceMember.objects.filter(
        member=user, workspace__slug=workspace_slug, is_active=True, role__gte=15
    ).exists()


def can_recalculate(user, workspace_slug):
    """Roles with "Recalculate KPI scores", plus any teamspace lead or director."""
    if KPI_RECALCULATE in member_permissions(user, workspace_slug=workspace_slug):
        return True
    return leads_or_directs_a_team(user, workspace_slug)


def evaluator_role(user, team):
    """
    'lead' when the user is one of the teamspace's leads, 'director' when they are one of its directors and their
    role still allows rating team leads, else None.
    """
    if team.leads.filter(pk=user.pk).exists():
        return "lead"
    if team.directors.filter(pk=user.pk).exists() and KPI_RATE_TEAM_LEADS in member_permissions(
        user, workspace_id=team.workspace_id
    ):
        return "director"
    return None


def rateable_member_ids(user, team, member_ids):
    """Leads rate the members who aren't leads; directors rate the leads (a teamspace can have several of each)."""
    role = evaluator_role(user, team)
    lead_ids = set(team.leads.values_list("id", flat=True))
    if role == "lead":
        return [member_id for member_id in member_ids if member_id not in lead_ids]
    if role == "director":
        return [member_id for member_id in member_ids if member_id in lead_ids]
    return []
