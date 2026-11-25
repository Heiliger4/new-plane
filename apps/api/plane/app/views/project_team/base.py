# Python imports
from collections import defaultdict

# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.project_roles import set_team_leads, team_lead_ids
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.project_team import (
    ProjectTeamActivitySerializer,
    ProjectTeamUserPropertiesSerializer,
    ProjectTeamWriteSerializer,
)
from plane.db.models import (
    GlobalTeam,
    Issue,
    IssueAssignee,
    Project,
    ProjectTeam,
    ProjectTeamActivity,
    ProjectTeamMember,
    ProjectTeamUserProperties,
)

from plane.utils.global_teams import sync_project_teamspaces

from .. import BaseAPIView
from .helpers import get_project_team, get_project_with_teamspaces, record_team_activity

TRACKED_TEAM_FIELDS = [
    "name",
    "description",
    "description_html",
    "kpi_template_key",
    "logo_props",
]


def serialize_teams(teams):
    """
    Serialize teamspaces with their members and work item counts.
    Counts are computed with two flat queries instead of a correlated subquery per teamspace.
    """
    teams = list(teams)
    if not teams:
        return []

    team_ids = [team.id for team in teams]
    members_by_team = defaultdict(list)
    for team_id, member_id in ProjectTeamMember.objects.filter(team_id__in=team_ids).values_list(
        "team_id", "member_id"
    ):
        members_by_team[team_id].append(member_id)
    leads_by_team = defaultdict(list)
    for team_id, user_id in ProjectTeam.leads.through.objects.filter(projectteam_id__in=team_ids).values_list(
        "projectteam_id", "user_id"
    ):
        leads_by_team[team_id].append(str(user_id))

    all_member_ids = {member_id for member_ids in members_by_team.values() for member_id in member_ids}
    project_ids = {team.project_id for team in teams}

    # issue -> (assignees, state group) for the projects involved, restricted to active work items
    issues_by_assignee = defaultdict(set)
    completed_issue_ids = set()
    if all_member_ids:
        assignments = IssueAssignee.objects.filter(
            project_id__in=project_ids,
            assignee_id__in=all_member_ids,
            issue__in=Issue.issue_objects.filter(project_id__in=project_ids),
        ).values_list("assignee_id", "issue_id", "issue__state__group")
        for assignee_id, issue_id, state_group in assignments:
            issues_by_assignee[assignee_id].add(issue_id)
            if state_group == "completed":
                completed_issue_ids.add(issue_id)

    on_dashboard = set(
        GlobalTeam.objects.filter(
            pk__in={team.global_team_id for team in teams if team.global_team_id}, appear_on_dashboard=True
        ).values_list("id", flat=True)
    )

    data = []
    for team in teams:
        member_ids = members_by_team.get(team.id, [])
        issue_ids = set().union(*(issues_by_assignee[member_id] for member_id in member_ids)) if member_ids else set()
        data.append(
            {
                "id": str(team.id),
                "global_team_id": str(team.global_team_id) if team.global_team_id else None,
                # its global teamspace appears on the dashboard; the project picks its lead in Settings, Members
                "appear_on_dashboard": team.global_team_id in on_dashboard,
                "name": team.name,
                "description": team.description,
                "description_html": team.description_html,
                "logo_props": team.logo_props,
                "sort_order": team.sort_order,
                "lead_id": str(team.lead_id) if team.lead_id else None,
                "lead_ids": sorted(leads_by_team[team.id]),
                "director_ids": sorted(str(director.id) for director in team.directors.all()),
                "kpi_template_key": team.kpi_template_key,
                "member_ids": [str(member_id) for member_id in member_ids],
                "project_id": str(team.project_id),
                "workspace_id": str(team.workspace_id),
                "work_item_count": len(issue_ids),
                "completed_work_item_count": len(issue_ids & completed_issue_ids),
                "created_by": str(team.created_by_id) if team.created_by_id else None,
                "created_at": team.created_at,
                "updated_at": team.updated_at,
            }
        )
    return data


class ProjectTeamEndpoint(BaseAPIView):
    """CRUD for project-scoped teamspaces. Reads are open to project members, writes to project admins."""

    def get_queryset(self, slug, project_id):
        return ProjectTeam.objects.filter(workspace__slug=slug, project_id=project_id).order_by("sort_order", "name")

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id=None):
        if team_id:
            team = get_project_team(slug, project_id, team_id)
            return Response(serialize_teams([team])[0], status=status.HTTP_200_OK)

        get_project_with_teamspaces(slug, project_id)
        return Response(serialize_teams(self.get_queryset(slug, project_id)), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = get_project_with_teamspaces(slug, project_id)
        serializer = ProjectTeamWriteSerializer(data=request.data, context={"project_id": project_id})
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        lead_ids = validated.pop("lead_ids", None) or []

        with transaction.atomic():
            team = ProjectTeam.objects.create(project=project, **validated)
            set_team_leads(team, lead_ids)
            record_team_activity(team, request.user, "created", field="teamspace", new_value=team.name)
            # the members are the project's members in the department; the leads are among them
            sync_project_teamspaces([team.project_id], request.user)
        team.refresh_from_db()

        return Response(serialize_teams([team])[0], status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        serializer = ProjectTeamWriteSerializer(
            team, data=request.data, partial=True, context={"project_id": project_id}
        )
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        lead_ids = validated.pop("lead_ids", None)

        with transaction.atomic():
            old_values = {field: getattr(team, field) for field in TRACKED_TEAM_FIELDS}
            old_leads = team_lead_ids(team)
            for field, value in validated.items():
                setattr(team, field, value)
            team.save()
            if lead_ids is not None:
                set_team_leads(team, lead_ids)
                for removed in sorted(old_leads - set(lead_ids)):
                    record_team_activity(team, request.user, "updated", field="lead", old_identifier=removed)
                for added in [lead_id for lead_id in lead_ids if lead_id not in old_leads]:
                    record_team_activity(team, request.user, "updated", field="lead", new_identifier=added)

            for field in TRACKED_TEAM_FIELDS:
                old_value, new_value = old_values[field], getattr(team, field)
                if str(old_value or "") == str(new_value or ""):
                    continue
                if field == "logo_props":
                    record_team_activity(team, request.user, "updated", field="logo")
                else:
                    record_team_activity(
                        team, request.user, "updated", field=field, old_value=old_value, new_value=new_value
                    )

            sync_project_teamspaces([team.project_id], request.user)
        team.refresh_from_db()

        return Response(serialize_teams([team])[0], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        # Soft delete; members, pages, views and comments are soft deleted by the cascade task.
        team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectTeamMemberEndpoint(BaseAPIView):
    """
    Teamspace members can't be added or removed one by one: they are the project's members in the teamspace's
    department, kept in sync automatically.
    """

    REFUSAL = (
        "A teamspace's members are the project's members in its department. Add or remove people in Project "
        "settings, Members, or change their department in Settings, Teamspaces."
    )

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, team_id):
        get_project_team(slug, project_id, team_id)
        return Response({"error": self.REFUSAL}, status=status.HTTP_400_BAD_REQUEST)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, team_id, member_id):
        get_project_team(slug, project_id, team_id)
        return Response({"error": self.REFUSAL}, status=status.HTTP_400_BAD_REQUEST)


class ProjectTeamActivityEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        activities = ProjectTeamActivity.objects.filter(team=team).order_by("-created_at")[:200]
        return Response(ProjectTeamActivitySerializer(activities, many=True).data, status=status.HTTP_200_OK)


class ProjectTeamUserPropertiesEndpoint(BaseAPIView):
    """Per-user layout and filter preferences for the teamspace work items views."""

    def get_properties(self, request, team):
        properties, _ = ProjectTeamUserProperties.objects.get_or_create(
            team=team,
            user=request.user,
            defaults={"project_id": team.project_id, "workspace_id": team.workspace_id},
        )
        return properties

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        return Response(ProjectTeamUserPropertiesSerializer(self.get_properties(request, team)).data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        properties = self.get_properties(request, team)
        allowed_fields = {"filters", "display_filters", "display_properties", "rich_filters"}
        payload = {key: value for key, value in request.data.items() if key in allowed_fields}
        for key, value in payload.items():
            if not isinstance(value, dict):
                return Response({"error": f"{key} must be an object."}, status=status.HTTP_400_BAD_REQUEST)
            # merge display filters/properties the same way the cycle user properties do
            if key in {"display_filters", "display_properties"}:
                payload[key] = {**(getattr(properties, key) or {}), **value}
        serializer = ProjectTeamUserPropertiesSerializer(properties, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProjectTeamEnableEndpoint(BaseAPIView):
    """
    Enable several global teamspaces in a project at once (used right after creating a project). Each one
    becomes a project teamspace holding the project's members in that department; the lead is picked afterwards.
    """

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
        ids = [str(value) for value in request.data.get("global_team_ids") or []]
        global_teams = list(GlobalTeam.objects.filter(workspace_id=project.workspace_id, pk__in=ids))
        if len(global_teams) != len(set(ids)):
            return Response(
                {"error": "Choose from the workspace's global teamspaces."}, status=status.HTTP_400_BAD_REQUEST
            )
        enabled = set(
            ProjectTeam.objects.filter(project=project, global_team__in=global_teams).values_list(
                "global_team_id", flat=True
            )
        )
        with transaction.atomic():
            if global_teams and not project.teamspace_view:
                project.teamspace_view = True
                project.save(update_fields=["teamspace_view"])
            created = []
            for global_team in global_teams:
                if global_team.id in enabled:
                    continue
                team = ProjectTeam.objects.create(
                    project=project,
                    global_team=global_team,
                    name=global_team.name,
                    kpi_template_key=global_team.kpi_template_key,
                )
                record_team_activity(team, request.user, "created", field="teamspace", new_value=team.name)
                created.append(team)
            # each one starts with the project's members in its department
            sync_project_teamspaces([project.id], request.user)
        teams = ProjectTeam.objects.filter(project=project).order_by("sort_order", "name")
        return Response(serialize_teams(teams), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
