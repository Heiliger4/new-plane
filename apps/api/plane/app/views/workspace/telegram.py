"""
Workspace admins see their members' Telegram connections and can disconnect one (e.g. when someone leaves). Only the
Telegram link is touched: the account and everything else stay as they are.
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.app.views.user.telegram import connection_details
from plane.db.models import TelegramConnection, UserAuditLog, WorkspaceMember
from plane.utils import telegram
from plane.utils.user_audit import log_user_audit


class WorkspaceMemberTelegramEndpoint(BaseAPIView):
    """Telegram connection of every active member, for admins (members without one are not connected)."""

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        member_ids = WorkspaceMember.objects.filter(
            workspace__slug=slug, is_active=True, member__is_bot=False
        ).values_list("member_id", flat=True)
        connections = TelegramConnection.objects.filter(user_id__in=member_ids)
        return Response(
            {
                "configured": telegram.is_configured(),
                "members": {str(connection.user_id): connection_details(connection) for connection in connections},
            },
            status=status.HTTP_200_OK,
        )


class WorkspaceMemberTelegramDisconnectEndpoint(BaseAPIView):
    """An admin disconnects a member's Telegram account; recorded in the audit log."""

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace_member = (
            WorkspaceMember.objects.filter(pk=pk, workspace__slug=slug, member__is_bot=False, is_active=True)
            .select_related("member", "workspace")
            .first()
        )
        if workspace_member is None:
            return Response({"error": "Workspace member not found."}, status=status.HTTP_404_NOT_FOUND)
        user = workspace_member.member
        reason = TelegramConnection.Reason.USER if user.id == request.user.id else TelegramConnection.Reason.ADMIN
        connection = telegram.disconnect(user.id, reason, by=request.user, request=request)
        if connection is None:
            return Response(
                {
                    "error": f"{user.display_name or user.email} doesn't have Telegram connected.",
                    "code": "NOT_CONNECTED",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.TELEGRAM_DISCONNECTED_BY_ADMIN,
            target_user=user,
            workspace=workspace_member.workspace,
            metadata={"telegram_username": connection.telegram_username},
        )
        return Response(connection_details(connection), status=status.HTTP_200_OK)
