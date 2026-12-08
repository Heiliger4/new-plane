# Python imports
from collections import defaultdict

# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    ProjectTeam,
    Workspace,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.utils.global_teams import ensure_default_global_team, sync_member_teamspaces
from plane.utils.kpi_framework.catalog import resolve_template
from plane.utils.permissions.work_items import clean_permissions, legacy_flags, team_permissions

from .. import BaseAPIView


def workspace_people_ids(workspace):
    """Active, non-guest, non-bot workspace members: the people a global teamspace can hold."""
    return {
        str(member_id)
        for member_id in WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, role__gte=ROLE.MEMBER.value, member__is_bot=False
        ).values_list("member_id", flat=True)
    }


def serialize_global_teams(workspace):
    teams = list(GlobalTeam.objects.filter(workspace=workspace))
    members = defaultdict(list)
    for team_id, member_id in GlobalTeamMember.objects.filter(team__in=teams).values_list("team_id", "member_id"):
        members[team_id].append(str(member_id))
    projects = defaultdict(list)
    for team_id, project_id in ProjectTeam.objects.filter(global_team__in=teams).values_list(
        "global_team_id", "project_id"
    ):
        projects[team_id].append(str(project_id))
    assigned = {member_id for ids in members.values() for member_id in ids}
    return {
        "teams": [
            {
                "id": str(team.id),
                "name": team.name,
                "description": team.description,
                "logo_props": team.logo_props,
                "is_default": team.is_default,
                "kpi_template_key": team.kpi_template_key,
                "can_create_work_items": team.can_create_work_items,
                "can_move_work_items": team.can_move_work_items,
                # the grid (an older teamspace's level read as one)
                "work_item_permissions": team_permissions(team),
                "can_decide_intake": team.can_decide_intake,
                # hand work over to other teamspaces' states, and send work back for rework
                "can_move_across_teams": team.can_move_across_teams,
                "can_send_back": team.can_send_back,
                "appear_on_dashboard": team.appear_on_dashboard,
                # everyone in it gets the evening report of the work items its people missed
                "daily_report": team.daily_report,
                # set in Settings, Directors; shared by every project teamspace of it
                "director_ids": sorted(str(director.id) for director in team.directors.all()),
                "sort_order": team.sort_order,
                "member_ids": members[team.id],
                "project_ids": projects[team.id],
            }
            for team in teams
        ],
        # people in no global teamspace yet, so admins can place them
        "unassigned_member_ids": sorted(workspace_people_ids(workspace) - assigned),
    }


class GlobalTeamEndpoint(BaseAPIView):
    """
    The workspace's global teamspaces. Everyone in the workspace can read them (the teamspace pickers need
    them); only workspace admins change them.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(serialize_global_teams(workspace), status=status.HTTP_200_OK)

    def validate(self, workspace, data, team=None):
        """Returns (cleaned fields, member ids or None, error message or None)."""
        fields = {}
        if "name" in data or team is None:
            name = (data.get("name") or "").strip()
            if not name or len(name) > 255:
                return None, None, "A name of up to 255 characters is required."
            clash = GlobalTeam.objects.filter(workspace=workspace, name__iexact=name)
            if team is not None:
                clash = clash.exclude(pk=team.pk)
            if clash.exists():
                return None, None, "A global teamspace with this name already exists."
            fields["name"] = name
        if "description" in data:
            fields["description"] = str(data.get("description") or "")
        if "logo_props" in data:
            if not isinstance(data.get("logo_props") or {}, dict):
                return None, None, "logo_props must be an object."
            fields["logo_props"] = data.get("logo_props") or {}
        if "is_default" in data:
            fields["is_default"] = bool(data.get("is_default"))
        for flag in (
            "can_create_work_items",
            "can_move_work_items",
            "can_decide_intake",
            "can_move_across_teams",
            "can_send_back",
            "appear_on_dashboard",
            "daily_report",
        ):
            if flag in data:
                if not isinstance(data.get(flag), bool):
                    return None, None, f"{flag} must be true or false."
                fields[flag] = data[flag]
        # creating and editing includes moving
        if fields.get("can_create_work_items"):
            fields["can_move_work_items"] = True
        if "work_item_permissions" in data:
            # the grid decides; the old flags follow it for code and clients that still read them
            grid, error = clean_permissions(data.get("work_item_permissions"))
            if error:
                return None, None, error
            fields["work_item_permissions"] = grid
            fields.update(legacy_flags(grid))
        elif "can_create_work_items" in fields or "can_move_work_items" in fields:
            # an old client sets a level: the level decides again
            fields["work_item_permissions"] = None
        if "kpi_template_key" in data:
            template = resolve_template(workspace.id, data.get("kpi_template_key"))
            if template is None or not template.is_configured:
                return None, None, "Choose one of the available KPI templates."
            fields["kpi_template_key"] = data.get("kpi_template_key")
        member_ids = None
        if "member_ids" in data:
            member_ids = list(dict.fromkeys(str(value) for value in data.get("member_ids") or []))
            # only people being added must be active, non-guest members: the list the app sends back holds the
            # team's current members, and someone already in it may since have been suspended, removed or made a
            # guest (they keep their place, e.g. to get it back when reactivated); they mustn't block the save
            current = (
                {
                    str(member_id)
                    for member_id in GlobalTeamMember.objects.filter(team=team).values_list("member_id", flat=True)
                }
                if team is not None
                else set()
            )
            ineligible = set(member_ids) - current - workspace_people_ids(workspace)
            if ineligible:
                names = sorted(
                    WorkspaceMember.objects.filter(workspace=workspace, member_id__in=ineligible).values_list(
                        "member__display_name", flat=True
                    )
                )
                who = f": {', '.join(names)}" if names else ""
                return (
                    None,
                    None,
                    f"Only active workspace members (not guests) can be added to a teamspace{who}.",
                )
            # a person belongs to one global teamspace; move them by removing them from the other one first
            elsewhere = GlobalTeamMember.objects.filter(workspace=workspace, member_id__in=member_ids).select_related(
                "team", "member"
            )
            if team is not None:
                elsewhere = elsewhere.exclude(team=team)
            taken = list(elsewhere)
            if taken:
                who = ", ".join(sorted(f"{row.member.display_name} ({row.team.name})" for row in taken))
                return None, None, f"Already in another teamspace: {who}."
        return fields, member_ids, None

    def apply(self, workspace, team, fields, member_ids):
        if fields.get("is_default"):
            # one default team per workspace: where new members start
            GlobalTeam.objects.filter(workspace=workspace, is_default=True).exclude(pk=team.pk).update(is_default=False)
        if "name" in fields:
            # project teamspaces carry their global team's name
            ProjectTeam.objects.filter(global_team=team).update(name=fields["name"])
        if "kpi_template_key" in fields:
            # and are scored with its KPI template
            ProjectTeam.objects.filter(global_team=team).update(kpi_template_key=fields["kpi_template_key"])
        if member_ids is not None:
            current = {
                str(member_id)
                for member_id in GlobalTeamMember.objects.filter(team=team).values_list("member_id", flat=True)
            }
            removed, added = current - set(member_ids), set(member_ids) - current
            if removed:
                GlobalTeamMember.objects.filter(team=team, member_id__in=removed).delete(soft=False)
            GlobalTeamMember.objects.bulk_create(
                [GlobalTeamMember(workspace=workspace, team=team, member_id=member_id) for member_id in added],
                ignore_conflicts=True,
            )
            # people who changed department move between their projects' teamspaces (a lead who leaves stops leading)
            sync_member_teamspaces(workspace.id, removed | added, self.request.user)
        return None

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        fields, member_ids, error = self.validate(workspace, request.data)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            team = GlobalTeam.objects.create(workspace=workspace, **fields)
            self.apply(workspace, team, fields, member_ids)
        return Response(serialize_global_teams(workspace), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, team_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        team = get_object_or_404(GlobalTeam, pk=team_id, workspace=workspace)
        fields, member_ids, error = self.validate(workspace, request.data, team)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            for field, value in fields.items():
                setattr(team, field, value)
            team.save()
            error = self.apply(workspace, team, fields, member_ids)
            if error:
                transaction.set_rollback(True)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serialize_global_teams(workspace), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, team_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        team = get_object_or_404(GlobalTeam, pk=team_id, workspace=workspace)
        in_use = ProjectTeam.objects.filter(global_team=team).count()
        if in_use:
            return Response(
                {
                    "error": f"{team.name} is enabled in {in_use} project{'s' if in_use != 1 else ''}. "
                    "Disable it there first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            member_ids = list(GlobalTeamMember.objects.filter(team=team).values_list("member_id", flat=True))
            GlobalTeamMember.objects.filter(team=team).delete(soft=False)
            WorkspaceMemberInvite.objects.filter(global_team=team).update(global_team=None)
            # kept as deleted (not erased): the standard teams are only created for a workspace that never had any,
            # so a deleted one (Scrum included) doesn't come back; past KPI scores keep their teamspace
            GlobalTeam.objects.filter(pk=team.pk).update(deleted_at=timezone.now(), is_default=False)
            if team.is_default:
                # new people need somewhere to start: the next teamspace becomes the default
                ensure_default_global_team(workspace.id)
            # its people now have no teamspace (admins place them again); they leave its project teamspaces
            sync_member_teamspaces(workspace.id, member_ids, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)
