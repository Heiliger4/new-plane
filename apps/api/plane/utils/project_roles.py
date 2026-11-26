"""
The people in a project's roles (project leads, CTOs, Project Managers, default assignees) and a teamspace's leads.
Every role can hold several people. For code that reads one person, the project lead, default assignee and teamspace
lead fields hold the first of their list, kept in step here: always set these roles through these helpers.
"""

# Python imports
from uuid import UUID

# Django imports
from django.contrib.postgres.aggregates import ArrayAgg
from django.contrib.postgres.fields import ArrayField
from django.db.models import OuterRef, Subquery, UUIDField, Value
from django.db.models.functions import Coalesce

# Module imports
from plane.db.models import Project, ProjectTeam

PROJECT_ROLES = ("project_leads", "ctos", "project_managers", "default_assignees")
# role list -> the single field that mirrors its first person
PROJECT_ROLE_MIRRORS = {"project_leads": "project_lead", "default_assignees": "default_assignee"}


def _ids(people):
    """Ids as strings, in order, once each, from users or ids."""
    return list(dict.fromkeys(str(getattr(person, "pk", person)) for person in people if person))


def set_project_people(project, role, people):
    """Put exactly `people` in one of the project's roles (keeping the single mirror field on the first)."""
    ids = _ids(people)
    getattr(project, role).set(ids)
    mirror = PROJECT_ROLE_MIRRORS.get(role)
    if mirror:
        # an id, not text: code compares it with other ids (e.g. "is the lead the creator?")
        first = UUID(ids[0]) if ids else None
        Project.objects.filter(pk=project.pk).update(**{f"{mirror}_id": first})
        setattr(project, f"{mirror}_id", first)


def sync_single_roles(project, data):
    """A single project lead / default assignee written directly (e.g. the public API) becomes its whole list."""
    for role, single in PROJECT_ROLE_MIRRORS.items():
        if single in data:
            set_project_people(project, role, [data[single]] if data[single] else [])


def default_assignee_ids(project_id):
    """The project's default assignees who are still active members (not guests): new work items go to them."""
    from plane.db.models import ProjectMember

    return list(
        ProjectMember.objects.filter(
            project_id=project_id,
            is_active=True,
            role__gte=15,
            member__in=Project.objects.get(pk=project_id).default_assignees.all(),
        ).values_list("member_id", flat=True)
    )


def set_team_leads(team, people):
    """Put exactly `people` as a teamspace's leads (keeping `lead` on the first)."""
    ids = _ids(people)
    team.leads.set(ids)
    first = UUID(ids[0]) if ids else None
    ProjectTeam.objects.filter(pk=team.pk).update(lead_id=first)
    team.lead_id = first


def team_lead_ids(team):
    """A teamspace's leads (ids as strings)."""
    return {str(user_id) for user_id in team.leads.values_list("id", flat=True)}


def role_id_list(model, field, outer="pk"):
    """An annotation with the ids in one of a row's role lists (`[]` when empty), without multiplying rows."""
    through = getattr(model, field).through
    owner = f"{model._meta.model_name}_id"
    return Coalesce(
        Subquery(
            through.objects.filter(**{owner: OuterRef(outer)})
            .values(owner)
            .annotate(ids=ArrayAgg("user_id"))
            .values("ids")
        ),
        Value([], output_field=ArrayField(UUIDField())),
    )


# an annotation can't take a field's own name: the lists are read as `<role>_ids` and renamed by `with_role_lists`
def project_role_lists():
    """Annotations for every project role list, as `<role>_ids` (e.g. `project_leads_ids`)."""
    return {f"{role}_ids": role_id_list(Project, role) for role in PROJECT_ROLES}


def with_role_lists(rows):
    """Project rows read with `project_role_lists()`, each role list under its own name (e.g. `project_leads`)."""
    rows = list(rows)
    for row in rows:
        for role in PROJECT_ROLES:
            row[role] = row.pop(f"{role}_ids", [])
    return rows
