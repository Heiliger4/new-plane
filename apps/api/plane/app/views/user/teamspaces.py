# Django imports
from django.db.models import Count, Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.permissions.work_items import team_permissions
from plane.app.views.base import BaseAPIView
from plane.authentication import two_factor
from plane.db.models import GlobalTeamMember, Project, ProjectMember, ProjectTeam, WorkspaceMember
from plane.utils.permissions.access import effective_role
from plane.utils.kpi_framework.templates import get_template


ROLE_NAMES = {20: "Admin", 15: "Member", 5: "Guest"}


def _template_name(key):
    template = get_template(key)
    return template.name if template else key


def _person(user):
    return {"id": str(user.id), "display_name": user.display_name} if user else None


class UserTeamspacesEndpoint(BaseAPIView):
    """
    Where the signed-in person belongs, in each of their workspaces: their role, the projects they are in (and their
    role there), their global teams (which set the KPI template they are scored with) and the project teamspaces they
    lead, direct or are a member of. Only their own.
    """

    def get(self, request):
        user = request.user
        workspaces = {
            str(member.workspace_id): {
                "slug": member.workspace.slug,
                "name": member.workspace.name,
                "role": ROLE_NAMES.get(member.role, "Guest"),
                # the named role (C-Suite, Director or a custom one) when it isn't simply the base role
                "role_name": getattr(effective_role(member), "name", None),
                "projects": [],
                "global_teams": [],
                "teamspaces": [],
            }
            for member in WorkspaceMember.objects.filter(
                member=user, is_active=True, workspace__deleted_at__isnull=True
            ).select_related("workspace", "custom_role")
        }
        # before the session is confirmed with a code, workspaces that require two-factor stay out of the list
        if not two_factor.is_session_verified(request) and two_factor.is_required_for(user):
            workspaces = {
                workspace_id: entry
                for workspace_id, entry in workspaces.items()
                if not two_factor.is_required_in(user, workspace_id=workspace_id)
            }

        # the projects they lead (one of each project's leads)
        led_project_ids = set(Project.objects.filter(project_leads=user).values_list("id", flat=True))
        for membership in (
            ProjectMember.objects.filter(
                member=user,
                is_active=True,
                workspace_id__in=workspaces.keys(),
                project__archived_at__isnull=True,
                project__deleted_at__isnull=True,
            )
            .select_related("project")
            .order_by("project__name")
        ):
            workspaces[str(membership.workspace_id)]["projects"].append(
                {
                    "id": str(membership.project_id),
                    "name": membership.project.name,
                    "identifier": membership.project.identifier,
                    "role": ROLE_NAMES.get(membership.role, "Guest"),
                    "is_lead": membership.project_id in led_project_ids,
                }
            )

        for membership in GlobalTeamMember.objects.filter(
            member=user, workspace_id__in=workspaces.keys(), team__deleted_at__isnull=True
        ).select_related("team"):
            team = membership.team
            workspaces[str(team.workspace_id)]["global_teams"].append(
                {
                    "id": str(team.id),
                    "name": team.name,
                    "is_default": team.is_default,
                    "kpi_template": _template_name(team.kpi_template_key),
                    "can_create_work_items": team.can_create_work_items,
                    "can_move_work_items": team.can_move_work_items,
                    "work_item_permissions": team_permissions(team),
                    "can_decide_intake": team.can_decide_intake,
                }
            )

        teams = (
            ProjectTeam.objects.filter(workspace_id__in=workspaces.keys(), project__archived_at__isnull=True)
            .filter(
                Q(team_members__member=user, team_members__deleted_at__isnull=True) | Q(leads=user) | Q(directors=user)
            )
            .select_related("project")
            .prefetch_related("directors", "leads")
            .annotate(
                member_count=Count("team_members", filter=Q(team_members__deleted_at__isnull=True), distinct=True)
            )
            .distinct()
            .order_by("project__name", "name")
        )
        member_of = set(
            ProjectTeam.objects.filter(
                pk__in=[team.pk for team in teams], team_members__member=user, team_members__deleted_at__isnull=True
            ).values_list("pk", flat=True)
        )
        for team in teams:
            roles = [
                role
                for role, applies in (
                    ("lead", any(lead.id == user.id for lead in team.leads.all())),
                    ("director", any(director.id == user.id for director in team.directors.all())),
                    ("member", team.pk in member_of),
                )
                if applies
            ]
            workspaces[str(team.workspace_id)]["teamspaces"].append(
                {
                    "id": str(team.id),
                    "name": team.name,
                    "project": {
                        "id": str(team.project_id),
                        "name": team.project.name,
                        "identifier": team.project.identifier,
                    },
                    "your_roles": roles,
                    "leads": [_person(lead) for lead in team.leads.all()],
                    "directors": [_person(director) for director in team.directors.all()],
                    "member_count": team.member_count,
                    "kpi_template": _template_name(team.kpi_template_key),
                }
            )

        return Response({"workspaces": list(workspaces.values())}, status=status.HTTP_200_OK)
