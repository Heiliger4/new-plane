"""
Workspace Settings, Notifications (admins only): which kinds of event send in-app notifications and emails, and which
of them each member is notified about. Members can't change their own settings; their admins do, one by one or in
bulk. Changes are recorded in the activity log (as changes to "notification settings").
"""

# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    DeadlineReportRecipient,
    GlobalTeam,
    UserNotificationPreference,
    Workspace,
    WorkspaceMember,
    WorkspaceNotificationSetting,
)
from plane.utils import notification_policy
from plane.utils.notification_policy import CATEGORIES, CHANNELS, POLICY_CATEGORIES

from .. import BaseAPIView

MAX_IDS = 1000


def _members(workspace):
    return WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False)


def _valid_flags(value, categories=CATEGORIES):
    """{category: bool} with known categories only, or None."""
    if not isinstance(value, dict) or not value:
        return None
    if any(key not in categories or not isinstance(flag, bool) for key, flag in value.items()):
        return None
    return value


def daily_report_settings(workspace):
    """{user id: their "Daily report" chip}: the usual report on or off, and the teamspaces' reports they also get."""
    rows = DeadlineReportRecipient.objects.filter(workspace=workspace).prefetch_related("teamspaces")
    return {
        row.member_id: {
            "own": row.own,
            "all_teamspaces": row.all_teamspaces,
            "teamspace_ids": sorted(str(team.id) for team in row.teamspaces.all()),
        }
        for row in rows
    }


def _clean_daily_report(workspace, value):
    """(member id, {own, all_teamspaces, teamspace ids}) or (None, error message)."""
    if not isinstance(value, dict) or not isinstance(value.get("member_id"), str):
        return None, "daily_report must be {member_id, own, all_teamspaces, teamspace_ids}."
    if not _members(workspace).filter(member_id=value["member_id"]).exists():
        return None, "That person isn't an active member of this workspace."
    for flag in ("own", "all_teamspaces"):
        if flag in value and not isinstance(value[flag], bool):
            return None, f"{flag} must be true or false."
    ids = value.get("teamspace_ids", [])
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return None, "teamspace_ids must be a list of teamspace ids."
    teams = list(GlobalTeam.objects.filter(workspace=workspace, pk__in=ids))
    if len(teams) != len(set(ids)):
        return None, "Some of those teamspaces aren't in this workspace."
    return value["member_id"], {
        "own": value.get("own", True),
        "all_teamspaces": value.get("all_teamspaces", False),
        "teams": teams,
    }


def settings_state(workspace):
    members = list(
        _members(workspace)
        .order_by("member__display_name")
        .values(
            "member_id",
            "member__display_name",
            "member__first_name",
            "member__last_name",
            "member__email",
            "member__avatar",
            "role",
        )
    )
    preferences = {
        row["user_id"]: row
        for row in UserNotificationPreference.objects.filter(user_id__in=[row["member_id"] for row in members]).values(
            "user_id", *CATEGORIES
        )
    }
    daily_report = daily_report_settings(workspace)
    usual = {"own": True, "all_teamspaces": False, "teamspace_ids": []}
    return {
        "categories": list(CATEGORIES),
        # what the "Daily report" chips can add
        "teamspaces": [
            {"id": str(team_id), "name": name}
            for team_id, name in GlobalTeam.objects.filter(workspace=workspace)
            .order_by("sort_order", "name")
            .values_list("id", "name")
        ],
        # the workspace policy also covers missed deadlines (not a member setting)
        "policy_categories": list(POLICY_CATEGORIES),
        "policy": notification_policy.policy_for(workspace.id),
        "members": [
            {
                "id": str(row["member_id"]),
                "display_name": row["member__display_name"],
                "full_name": " ".join(part for part in [row["member__first_name"], row["member__last_name"]] if part),
                "email": row["member__email"],
                "avatar": row["member__avatar"],
                "role": row["role"],
                "preferences": {
                    category: bool(preferences[row["member_id"]][category]) if row["member_id"] in preferences else True
                    for category in CATEGORIES
                },
                # the evening report of missed deadlines (only the usual one when admins changed nothing)
                "daily_report": daily_report.get(row["member_id"], usual),
            }
            for row in members
        ],
    }


class WorkspaceNotificationSettingsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(settings_state(workspace), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        changed = 0

        # the workspace policy: {"policy": {"in_app": {...}, "email": {...}}}
        if "policy" in request.data:
            policy = request.data.get("policy")
            if not isinstance(policy, dict) or not policy or any(channel not in CHANNELS for channel in policy):
                return Response(
                    {
                        "error": "policy must be {in_app: {...}, email: {...}, telegram: {...}} with true/false "
                        "per kind of event."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            updates = {}
            for channel, flags in policy.items():
                if _valid_flags(flags, POLICY_CATEGORIES) is None:
                    return Response(
                        {"error": f"Unknown kind of event or non true/false value in {channel}."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                updates[channel] = flags
            setting, _ = WorkspaceNotificationSetting.objects.get_or_create(workspace=workspace)
            for channel, flags in updates.items():
                setattr(setting, channel, {**notification_policy.policy_for(workspace.id)[channel], **flags})
            setting.save()
            changed += 1

        # members' settings: {"member_ids": [...] | "all": true, "preferences": {category: bool}}
        if "preferences" in request.data:
            flags = _valid_flags(request.data.get("preferences"))
            if flags is None:
                return Response(
                    {"error": f"preferences must map kinds of event ({', '.join(CATEGORIES)}) to true/false."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            members = _members(workspace)
            if request.data.get("all") is True:
                user_ids = list(members.values_list("member_id", flat=True))
            else:
                ids = request.data.get("member_ids")
                if (
                    not isinstance(ids, list)
                    or not ids
                    or len(ids) > MAX_IDS
                    or not all(isinstance(i, str) for i in ids)
                ):
                    return Response(
                        {"error": "Give member_ids (a list of member ids) or all: true."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                user_ids = list(members.filter(member_id__in=ids).values_list("member_id", flat=True))
                if len(user_ids) != len(set(ids)):
                    return Response(
                        {"error": "Some of those people aren't active members of this workspace."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            existing = set(
                UserNotificationPreference.objects.filter(user_id__in=user_ids).values_list("user_id", flat=True)
            )
            UserNotificationPreference.objects.bulk_create(
                [UserNotificationPreference(user_id=user_id) for user_id in user_ids if user_id not in existing],
                batch_size=200,
            )
            UserNotificationPreference.objects.filter(user_id__in=user_ids).update(**flags)
            changed += len(user_ids)

        # one person's "Daily report" chip: {"daily_report": {member_id, own, all_teamspaces, teamspace_ids}}
        if "daily_report" in request.data:
            member_id, cleaned = _clean_daily_report(workspace, request.data.get("daily_report"))
            if member_id is None:
                return Response({"error": cleaned}, status=status.HTTP_400_BAD_REQUEST)
            teams = cleaned.pop("teams")
            if cleaned["own"] and not cleaned["all_teamspaces"] and not teams:
                # back to the usual report: no row needed
                DeadlineReportRecipient.objects.filter(workspace=workspace, member_id=member_id).delete()
            else:
                row, _ = DeadlineReportRecipient.objects.update_or_create(
                    workspace=workspace, member_id=member_id, defaults=cleaned
                )
                row.teamspaces.set([] if cleaned["all_teamspaces"] else teams)
            changed += 1

        if not changed and "policy" not in request.data:
            return Response({"error": "Nothing to change."}, status=status.HTTP_400_BAD_REQUEST)
        data = settings_state(workspace)
        data["changed"] = changed
        return Response(data, status=status.HTTP_200_OK)
