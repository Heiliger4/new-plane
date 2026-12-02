# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.permissions.work_items import (
    can_create_work_items,
    can_create_workspace,
    can_move_work_items,
    intake_project_ids,
    is_workspace_admin,
    work_item_permissions,
)
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Cycle, Module, Project, Workspace, WorkspaceMember, WorkspaceMemberInvite
from plane.utils.executive_dashboard import (
    cycle_items,
    cycle_status,
    item_breakdown,
    teamspace_breakdown,
    member_sprint_items,
    PROJECT_ITEM_KINDS,
    module_items,
    on_hold_overview,
    overdue_overview,
    management_member_ids,
    people_overview,
    person_items,
    project_cycles,
    project_detail,
    project_items,
    project_overview,
    serialize_cycle,
    serialize_module,
    sprint_workload,
    team_member_ids,
    teamspace_count,
    teamspace_summary,
    visible_project_ids,
    visible_teamspaces,
)
from plane.utils.permissions.access import member_permissions
from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import EXECUTIVE_DASHBOARD_VIEW

from .. import BaseAPIView

ALL_WORKSPACE_ROLES = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]


class MyFeaturePermissionsEndpoint(BaseAPIView):
    """The feature permissions the current user's workspace role grants (drives e.g. the Dashboard nav item)."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    def get(self, request, slug):
        return Response(
            {
                "permissions": sorted(member_permissions(request.user, workspace_slug=slug)),
                # creation rules that don't come from a role: admins only, and the person's teamspace
                "can_create_work_items": can_create_work_items(request.user, workspace_slug=slug),
                "can_move_work_items": can_move_work_items(request.user, workspace_slug=slug),
                # the full grid: what they may do with their own work items and with others'
                "work_item_permissions": work_item_permissions(request.user, workspace_slug=slug),
                # projects whose intake they decide through their teamspace (admins decide every project's)
                "intake_project_ids": sorted(intake_project_ids(request.user, workspace_slug=slug)),
                "can_create_projects": is_workspace_admin(request.user, workspace_slug=slug),
                "can_create_workspaces": can_create_workspace(request.user),
            },
            status=status.HTTP_200_OK,
        )


class DashboardBase(BaseAPIView):
    def workspace(self, slug):
        return get_object_or_404(Workspace, slug=slug)

    def project(self, request, workspace, project_id):
        """A project the viewer can see; anything else is a 404, never someone else's data."""
        if str(project_id) not in {str(pid) for pid in visible_project_ids(request.user, workspace)}:
            return None
        return Project.objects.filter(pk=project_id, workspace=workspace).first()

    def team(self, request, workspace, team_id):
        return visible_teamspaces(request.user, workspace).filter(pk=team_id).first()


def not_found(what):
    return Response({"error": f"{what} not found."}, status=status.HTTP_404_NOT_FOUND)


class DashboardOverviewEndpoint(DashboardBase):
    """The Overview's figures, in one request (plane.utils.portfolio_overview)."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug):
        from plane.utils.portfolio_overview import portfolio_overview

        return Response(portfolio_overview(request.user, self.workspace(slug)), status=status.HTTP_200_OK)


class DashboardProjectsEndpoint(DashboardBase):
    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, project_id=None):
        workspace = self.workspace(slug)
        if project_id is None:
            return Response(
                {
                    "projects": project_overview(request.user, workspace),
                    "teamspace_count": teamspace_count(workspace),
                    # invitations sent and not accepted yet
                    "pending_invites": WorkspaceMemberInvite.objects.filter(
                        workspace=workspace, accepted=False
                    ).count(),
                },
                status=status.HTTP_200_OK,
            )
        project = self.project(request, workspace, project_id)
        if project is None:
            return not_found("Project")
        return Response(project_detail(project), status=status.HTTP_200_OK)


class DashboardOverdueEndpoint(DashboardBase):
    """Every overdue work item in the viewer's projects, grouped by project, with the card's age buckets."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug):
        return Response(overdue_overview(request.user, self.workspace(slug)), status=status.HTTP_200_OK)


class DashboardOnHoldEndpoint(DashboardBase):
    """The work items in the three built-in On Hold states in the viewer's projects, grouped by project and state."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug):
        return Response(on_hold_overview(request.user, self.workspace(slug)), status=status.HTTP_200_OK)


class DashboardProjectItemsEndpoint(DashboardBase):
    """The project's work items behind one stat card: ?kind=completed, in_progress, not_started, overdue, ..."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, project_id):
        kind = request.query_params.get("kind")
        if kind not in PROJECT_ITEM_KINDS:
            return Response(
                {"error": f"kind must be one of: {', '.join(PROJECT_ITEM_KINDS)}."}, status=status.HTTP_400_BAD_REQUEST
            )
        workspace = self.workspace(slug)
        project = self.project(request, workspace, project_id)
        if project is None:
            return not_found("Project")
        return Response(project_items(project, kind), status=status.HTTP_200_OK)


class DashboardSprintEndpoint(DashboardBase):
    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, project_id, cycle_id):
        workspace = self.workspace(slug)
        project = self.project(request, workspace, project_id)
        cycle = Cycle.objects.filter(pk=cycle_id, project=project).first() if project else None
        if cycle is None:
            return not_found("Sprint")
        return Response(
            {**serialize_cycle(cycle, None), **item_breakdown(cycle_items([cycle.id]))}, status=status.HTTP_200_OK
        )


class DashboardModuleEndpoint(DashboardBase):
    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, project_id, module_id):
        workspace = self.workspace(slug)
        project = self.project(request, workspace, project_id)
        module = Module.objects.filter(pk=module_id, project=project).first() if project else None
        if module is None:
            return not_found("Module")
        return Response(
            {
                **serialize_module(module, None),
                **item_breakdown(module_items([module.id])),
                "teamspaces": teamspace_breakdown(project, module_items([module.id])),
            },
            status=status.HTTP_200_OK,
        )


class DashboardTeamspacesEndpoint(DashboardBase):
    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, team_id=None):
        workspace = self.workspace(slug)
        if team_id is None:
            teams = visible_teamspaces(request.user, workspace).order_by("project__name", "name")
            return Response({"teamspaces": [teamspace_summary(team) for team in teams]}, status=status.HTTP_200_OK)
        team = self.team(request, workspace, team_id)
        if team is None:
            return not_found("Teamspace")
        cycles = list(project_cycles([team.project_id]))
        current = next((cycle for cycle in cycles if cycle_status(cycle) == "current"), None)
        return Response(
            {
                **teamspace_summary(team, team_member_ids(team)),
                "sprints": [serialize_cycle(cycle, None) for cycle in cycles],
                "default_sprint_id": str((current or (cycles[0] if cycles else None)).id) if cycles else None,
            },
            status=status.HTTP_200_OK,
        )


class DashboardTeamspaceWorkloadEndpoint(DashboardBase):
    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, team_id, cycle_id):
        workspace = self.workspace(slug)
        team = self.team(request, workspace, team_id)
        cycle = Cycle.objects.filter(pk=cycle_id, project_id=team.project_id).first() if team else None
        if cycle is None:
            return not_found("Sprint")
        return Response(sprint_workload(team, cycle, viewer=request.user), status=status.HTTP_200_OK)


class DashboardPeopleEndpoint(DashboardBase):
    """Each person's work across every project the viewer can see."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug):
        workspace = self.workspace(slug)
        # the Members (by default) or, with ?group=management, everyone above them (admins, C-Suite, directors)
        if request.query_params.get("group") == "management":
            people = people_overview(request.user, workspace, management_member_ids(workspace))
        else:
            people = people_overview(request.user, workspace)
        return Response({"people": people}, status=status.HTTP_200_OK)


class DashboardPersonItemsEndpoint(DashboardBase):
    """One person's work items in the projects the viewer can see, for their row on the People page."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, member_id):
        workspace = self.workspace(slug)
        if not WorkspaceMember.objects.filter(workspace=workspace, member_id=member_id, is_active=True).exists():
            return not_found("Person")
        return Response({"items": person_items(request.user, workspace, member_id)}, status=status.HTTP_200_OK)


class DashboardMemberSprintItemsEndpoint(DashboardBase):
    """The work items behind one row of the sprint workload table."""

    @allow_permission(ALL_WORKSPACE_ROLES, level="WORKSPACE")
    @require_feature_permission(EXECUTIVE_DASHBOARD_VIEW)
    def get(self, request, slug, team_id, cycle_id, member_id):
        workspace = self.workspace(slug)
        team = self.team(request, workspace, team_id)
        cycle = Cycle.objects.filter(pk=cycle_id, project_id=team.project_id).first() if team else None
        if cycle is None:
            return not_found("Sprint")
        if member_id not in team_member_ids(team):
            return not_found("Member")
        return Response({"items": member_sprint_items(team, cycle, member_id)}, status=status.HTTP_200_OK)
