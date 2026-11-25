"""
Global teamspaces: workspace-wide teams (Frontend, Backend, DBA...). A project enables some of them as
project teamspaces. A project teamspace's members are always the project's members in its department (global team),
kept in sync by sync_project_teamspaces; the lead is picked from them. Directors are in no project teamspace.
"""

# Module imports
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    ProjectMember,
    ProjectTeam,
    ProjectTeamActivity,
    ProjectTeamMember,
    WorkspaceMember,
)
from plane.db.models.project import ROLE


def project_member_ids(project_id):
    """Active, non-guest, non-bot project members, directors left out: the only people a project teamspace may hold."""
    return {
        str(member_id)
        for member_id in ProjectMember.objects.filter(
            project_id=project_id,
            is_active=True,
            role__gte=ROLE.MEMBER.value,
            member__is_bot=False,
            director_access=False,
        ).values_list("member_id", flat=True)
    }


def department_member_ids(project_id, global_team_id, exclude_ids=()):
    """A project teamspace's members: the project's active members (not guests) in its department."""
    department_ids = GlobalTeamMember.objects.filter(team_id=global_team_id).values_list("member_id", flat=True)
    in_department = {str(member_id) for member_id in department_ids}
    return (project_member_ids(project_id) & in_department) - set(exclude_ids)


def sync_project_teamspaces(project_ids, actor=None):
    """
    Bring each project teamspace's members in line with the project's members and their departments: people join
    and leave automatically, and a lead who is no longer a member stops being the lead. Records an activity per
    change. Teamspaces not tied to a global team are left alone.
    """
    # imported here: the directors module uses this one
    from plane.utils.directors import director_ids

    teams = (
        ProjectTeam.objects.filter(project_id__in=list(project_ids), global_team__isnull=False)
        .select_related("project")
        .order_by("project_id")
    )
    directors_by_workspace = {}
    for team in teams:
        workspace_id = team.project.workspace_id
        if workspace_id not in directors_by_workspace:
            directors_by_workspace[workspace_id] = director_ids(workspace_id)
        target_ids = department_member_ids(team.project_id, team.global_team_id, directors_by_workspace[workspace_id])
        current_ids = {
            str(member_id)
            for member_id in ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True)
        }
        removed_ids, added_ids = current_ids - target_ids, target_ids - current_ids
        if removed_ids:
            ProjectTeamMember.objects.filter(team=team, member_id__in=removed_ids).delete(soft=False)
        if added_ids:
            ProjectTeamMember.objects.bulk_create(
                [
                    ProjectTeamMember(
                        team=team,
                        member_id=member_id,
                        project_id=team.project_id,
                        workspace_id=workspace_id,
                        created_by=actor,
                    )
                    for member_id in added_ids
                ],
                ignore_conflicts=True,
            )
        activities = [("added", None, member_id) for member_id in added_ids]
        activities += [("removed", member_id, None) for member_id in removed_ids]
        for verb, old_id, new_id in activities:
            _record(team, actor, verb, "members", old_id, new_id)
        # a lead who is no longer a member stops being one
        leads = [str(lead_id) for lead_id in team.leads.values_list("id", flat=True)]
        gone = [lead_id for lead_id in leads if lead_id not in target_ids]
        if gone or (team.lead_id and str(team.lead_id) not in target_ids):
            from plane.utils.project_roles import set_team_leads

            set_team_leads(team, [lead_id for lead_id in leads if lead_id in target_ids])
            for old_lead in gone:
                _record(team, actor, "updated", "lead", old_lead, None)


def sync_member_teamspaces(workspace_id, user_ids, actor=None):
    """Re-sync every project teamspace these people are, or could be, in (after their department or role changed)."""
    project_ids = (
        ProjectMember.objects.filter(workspace_id=workspace_id, member_id__in=list(user_ids))
        .values_list("project_id", flat=True)
        .distinct()
    )
    sync_project_teamspaces(list(project_ids), actor)
    drop_ineligible_directors(workspace_id, actor)


def drop_ineligible_directors(workspace_id, actor=None):
    """
    Directors of a teamspace are people whose role can rate team leads (e.g. Director). Anyone who no longer can
    (moved to Member, suspended, or their role lost the permission) stops directing every teamspace, in the global
    teamspace and in each project that uses it. Records an activity per project teamspace they left.
    """
    # imported here: the permissions module reaches the models this one is loaded with
    from plane.utils.permissions.access import users_with_permission
    from plane.utils.permissions.registry import KPI_RATE_TEAM_LEADS

    eligible = users_with_permission(workspace_id, KPI_RATE_TEAM_LEADS)
    for model in (GlobalTeam, ProjectTeam):
        through = model.directors.through
        owner = f"{model._meta.model_name}_id"
        stale = through.objects.filter(**{f"{model._meta.model_name}__workspace_id": workspace_id}).exclude(
            user_id__in=eligible
        )
        if model is ProjectTeam:
            for team_id, user_id in stale.values_list(owner, "user_id"):
                team = ProjectTeam.objects.select_related("project").get(pk=team_id)
                _record(team, actor, "updated", "director", user_id, None)
        stale.delete()


def _record(team, actor, verb, field, old_identifier, new_identifier):
    ProjectTeamActivity.objects.create(
        team=team,
        project_id=team.project_id,
        workspace_id=team.project.workspace_id,
        actor=actor,
        verb=verb,
        field=field,
        old_identifier=old_identifier,
        new_identifier=new_identifier,
    )


# The teams every workspace starts with: (name, description). The last one is the default for people who
# join without a team being chosen for them.
STANDARD_GLOBAL_TEAMS = [
    ("Frontend", "Web and mobile clients"),
    ("Backend", "Services, APIs and integrations"),
    ("Infra", "Cloud, CI/CD, security and reliability"),
    ("DBA", "Databases, data pipelines and analytics"),
    ("Scrum", "Delivery, product and quality"),
]
DEFAULT_GLOBAL_TEAM = "Scrum"


def ensure_standard_global_teams(workspace_id):
    """
    A new workspace gets the standard teams, Scrum being the default. Only once: a workspace that has (or had)
    teams keeps the ones its admins kept, so a deleted standard team (Scrum included) stays deleted.
    """
    if GlobalTeam.all_objects.filter(workspace_id=workspace_id).exists():
        ensure_default_global_team(workspace_id)
        return
    for index, (name, description) in enumerate(STANDARD_GLOBAL_TEAMS):
        GlobalTeam.objects.create(
            workspace_id=workspace_id,
            name=name,
            description=description,
            sort_order=10000 * (index + 1),
            is_default=name == DEFAULT_GLOBAL_TEAM,
        )


def ensure_default_global_team(workspace_id):
    """If the workspace has teams but none is the default (it was deleted), the first one becomes the default."""
    teams = GlobalTeam.objects.filter(workspace_id=workspace_id)
    if teams.filter(is_default=True).exists():
        return None
    first = teams.order_by("sort_order", "name").first()
    if first is not None:
        GlobalTeam.objects.filter(pk=first.pk).update(is_default=True)
    return first


def place_in_global_team(workspace_id, member_ids, global_team_id=None):
    """
    Every (non-guest) person belongs to a global team. New members go to the team chosen for them, or the
    workspace's default team; people already in a global team there stay where they are. Returns how many
    people were placed.
    """
    if not member_ids:
        return 0
    # imported here: the directors module uses this one
    from plane.utils.directors import sync_project_access

    # someone joining (or rejoining) reaches the projects their role lets them see (directors, admins...)
    sync_project_access(workspace_id, member_ids)
    ensure_standard_global_teams(workspace_id)
    team = (
        GlobalTeam.objects.filter(workspace_id=workspace_id, pk=global_team_id).first() if global_team_id else None
    ) or GlobalTeam.objects.filter(workspace_id=workspace_id, is_default=True).first()
    if team is None:
        return 0
    candidates = {
        str(member_id)
        for member_id in WorkspaceMember.objects.filter(
            workspace_id=workspace_id, member_id__in=member_ids, role__gte=ROLE.MEMBER.value, member__is_bot=False
        ).values_list("member_id", flat=True)
    }
    already = {
        str(member_id)
        for member_id in GlobalTeamMember.objects.filter(
            workspace_id=workspace_id, member_id__in=member_ids
        ).values_list("member_id", flat=True)
    }
    new_ids = candidates - already
    GlobalTeamMember.objects.bulk_create(
        [GlobalTeamMember(workspace_id=workspace_id, team=team, member_id=member_id) for member_id in new_ids],
        ignore_conflicts=True,
    )
    return len(new_ids)
