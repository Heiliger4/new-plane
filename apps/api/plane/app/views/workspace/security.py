# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.authentication import two_factor
from plane.db.models import User, UserTwoFactor, Workspace, WorkspaceMember
from plane.utils.activity_log import record_account_event

from .. import BaseAPIView

MAX_IDS = 1000


def _members(workspace):
    return WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False)


def security_state(workspace, user, request):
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
            "require_two_factor",
        )
    )
    enrolled = set(
        UserTwoFactor.objects.filter(
            user_id__in=[row["member_id"] for row in members], confirmed_at__isnull=False
        ).values_list("user_id", flat=True)
    )
    return {
        # two-factor can be switched off for the whole instance (settings.TWO_FACTOR_REQUIRED)
        "available": two_factor.is_required(),
        "you_are_enrolled": user.id in enrolled,
        "your_session_verified": two_factor.is_session_verified(request),
        "members_total": len(members),
        "members_enrolled": len([row for row in members if row["member_id"] in enrolled]),
        "members_required": len([row for row in members if row["require_two_factor"]]),
        "members": [
            {
                "id": str(row["member_id"]),
                "display_name": row["member__display_name"],
                "full_name": " ".join(part for part in [row["member__first_name"], row["member__last_name"]] if part),
                "email": row["member__email"],
                "avatar": row["member__avatar"],
                "role": row["role"],
                "enrolled": row["member_id"] in enrolled,
                "required": row["require_two_factor"],
            }
            for row in members
        ],
    }


class WorkspaceSecurityEndpoint(BaseAPIView):
    """
    Which members must sign in with two-factor authentication. Nobody is asked for a code unless an admin requires it
    here, one member at a time or in bulk. Admins only. A required member without an authenticator is walked through
    setting one up at their next visit; an admin can only require it for themselves once their own authenticator is
    set up and this session confirmed, so they can't lock themselves out. Every change is recorded in the activity log.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(security_state(workspace, request.user, request), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        require = request.data.get("require")
        if not isinstance(require, bool):
            return Response({"error": "require must be true or false."}, status=status.HTTP_400_BAD_REQUEST)

        members = _members(workspace)
        if request.data.get("all") is True:
            targets = members
        else:
            ids = request.data.get("member_ids")
            if not isinstance(ids, list) or not ids or len(ids) > MAX_IDS or not all(isinstance(i, str) for i in ids):
                return Response(
                    {"error": "Give member_ids (a list of member ids) or all: true."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            targets = members.filter(member_id__in=ids)
            if targets.count() != len(set(ids)):
                return Response(
                    {"error": "Some of those people aren't active members of this workspace."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        if require:
            if not two_factor.is_required():
                return Response(
                    {"error": "Two-factor authentication is switched off for this instance."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            includes_you = targets.filter(member=request.user).exists()
            if includes_you and not (two_factor.is_enrolled(request.user) and two_factor.is_session_verified(request)):
                return Response(
                    {
                        "error": "Set up two-factor authentication on your own account and confirm this session with "
                        "a code before requiring it for yourself.",
                        "code": "ADMIN_TWO_FACTOR_REQUIRED",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        changed = list(targets.exclude(require_two_factor=require).values_list("member_id", flat=True))
        if changed:
            WorkspaceMember.objects.filter(workspace=workspace, member_id__in=changed).update(
                require_two_factor=require
            )
            # the people affected see it in their own activity too
            for person in User.objects.filter(id__in=changed):
                record_account_event(
                    person,
                    "two-factor-required" if require else "two-factor-not-required",
                    request,
                    {"by": request.user.display_name, "workspace": workspace.name},
                )
        data = security_state(workspace, request.user, request)
        data["changed"] = len(changed)
        return Response(data, status=status.HTTP_200_OK)
