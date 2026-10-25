# Python imports
from collections import defaultdict

# Django imports
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.project_team.helpers import record_team_activity
from plane.db.models import GlobalTeam, ProjectTeam, WorkspaceMember
from plane.utils.permissions.access import has_permission, users_with_permission
from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import KPI_ASSIGN_DIRECTORS, KPI_RATE_TEAM_LEADS

from .. import BaseAPIView
from ..performance.helpers import get_workspace


def serialize_director_rows(teams):
    """Project teamspaces, for the leads a director rates."""
    return [
        {
            "id": str(team.id),
            "name": team.name,
            "project_id": str(team.project_id),
            "project_name": team.project.name,
            "project_identifier": team.project.identifier,
            "lead_id": str(team.lead_id) if team.lead_id else None,
            "director_id": str(team.director_id) if team.director_id else None,
            "kpi_template_key": team.kpi_template_key,
            "member_count": team.member_count,
            "logo_props": team.logo_props,
        }
        for team in teams
    ]


def serialize_global_director_rows(global_teams, project_teams):
    """Global teamspaces with their director and the projects that use them."""
    projects = defaultdict(list)
    for team in project_teams:
        projects[team.global_team_id].append(
            {
                "team_id": str(team.id),
                "project_id": str(team.project_id),
                "project_name": team.project.name,
                "project_identifier": team.project.identifier,
                "lead_id": str(team.lead_id) if team.lead_id else None,
            }
        )
    return [
        {
            "id": str(global_team.id),
            "name": global_team.name,
            "director_id": str(global_team.director_id) if global_team.director_id else None,
            "kpi_template_key": global_team.kpi_template_key,
            "member_count": global_team.member_count,
            "logo_props": global_team.logo_props,
            "projects": projects[global_team.id],
        }
        for global_team in global_teams
    ]


def ceo_member_ids(workspace_id):
    """Active members holding the built-in C-Suite role: never a director."""
    return {
        str(member_id)
        for member_id in WorkspaceMember.objects.filter(
            workspace_id=workspace_id, is_active=True, custom_role__key="ceo"
        ).values_list("member_id", flat=True)
    }


class KPIDirectorEndpoint(BaseAPIView):
    """
    Directors are set per global teamspace, for the whole workspace: every project teamspace of it shares the
    director, who rates its leads. Roles with "Assign directors" see and assign every global teamspace's director;
    others see the ones they direct. Only members whose role allows rating team leads (e.g. the Director role)
    can be assigned, never the C-Suite, and a person directs one global teamspace at most.
    """

    def project_teams(self, workspace):
        return (
            ProjectTeam.objects.filter(
                workspace=workspace, project__archived_at__isnull=True, project__deleted_at__isnull=True
            )
            .select_related("project")
            .annotate(member_count=Count("team_members", filter=Q(team_members__deleted_at__isnull=True)))
            .order_by("project__name", "name")
        )

    def global_teams(self, workspace):
        return GlobalTeam.objects.filter(workspace=workspace).annotate(
            member_count=Count("team_members", filter=Q(team_members__deleted_at__isnull=True))
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        can_assign = has_permission(request.user, KPI_ASSIGN_DIRECTORS, workspace_id=workspace.id)
        global_teams = self.global_teams(workspace)
        if not can_assign:
            global_teams = global_teams.filter(director=request.user)
        project_teams = self.project_teams(workspace)
        ceo_ids = ceo_member_ids(workspace.id)
        return Response(
            {
                "can_assign": can_assign,
                # the C-Suite is never a director
                "eligible_director_ids": [
                    str(user_id)
                    for user_id in users_with_permission(workspace.id, KPI_RATE_TEAM_LEADS)
                    if str(user_id) not in ceo_ids
                ],
                # to flag assignments made before the rule
                "ceo_ids": sorted(ceo_ids),
                "teams": serialize_global_director_rows(
                    global_teams, project_teams.filter(global_team__in=global_teams)
                ),
                # the project teamspaces whose leads this user rates
                "directed_teams": serialize_director_rows(project_teams.filter(director=request.user)),
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_ASSIGN_DIRECTORS)
    def patch(self, request, slug, team_id):
        workspace = get_workspace(slug)
        global_team = get_object_or_404(self.global_teams(workspace), pk=team_id)
        director_id = request.data.get("director_id") or None
        if director_id is not None and director_id not in {
            str(user_id) for user_id in users_with_permission(workspace.id, KPI_RATE_TEAM_LEADS)
        }:
            return Response(
                {"error": "Only members whose role can rate team leads (e.g. Director) can be assigned."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # only a newly picked director is checked, so assignments from before these rules don't block anything
        if director_id is not None and str(director_id) != str(global_team.director_id or ""):
            if str(director_id) in ceo_member_ids(workspace.id):
                return Response({"error": "C-Suite members can't be directors."}, status=status.HTTP_400_BAD_REQUEST)
            elsewhere = self.global_teams(workspace).filter(director_id=director_id).exclude(pk=global_team.pk).first()
            if elsewhere is not None:
                name = (
                    WorkspaceMember.objects.filter(workspace=workspace, member_id=director_id)
                    .values_list("member__display_name", flat=True)
                    .first()
                )
                return Response(
                    {"error": f"{name or 'They'} already directs {elsewhere.name}. Remove them there first."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        with transaction.atomic():
            if str(global_team.director_id or "") != str(director_id or ""):
                global_team.director_id = director_id
                global_team.save(update_fields=["director", "updated_at"])
            # every project teamspace of it follows, including any that drifted
            for team in ProjectTeam.objects.filter(global_team=global_team):
                old_director_id = team.director_id
                if str(old_director_id or "") == str(director_id or ""):
                    continue
                team.director_id = director_id
                team.save(update_fields=["director", "updated_at"])
                record_team_activity(
                    team,
                    request.user,
                    "updated",
                    field="director",
                    old_identifier=old_director_id,
                    new_identifier=director_id,
                )
        project_teams = self.project_teams(workspace).filter(global_team=global_team)
        return Response(
            serialize_global_director_rows(self.global_teams(workspace).filter(pk=global_team.pk), project_teams)[0],
            status=status.HTTP_200_OK,
        )
