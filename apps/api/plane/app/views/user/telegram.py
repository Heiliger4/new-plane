# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.views.base import BaseAPIView
from plane.db.models import TelegramConnection
from plane.utils import telegram
from plane.utils.telegram.connections import create_link


def connection_details(connection):
    """What may be shown about a connection: never ids, chat ids or tokens."""
    if connection is None:
        return {"status": "not_connected", "telegram_username": "", "connected_at": None, "disconnected_at": None}
    return {
        "status": connection.status,
        "telegram_username": connection.telegram_username,
        "connected_at": connection.connected_at,
        "disconnected_at": connection.disconnected_at,
        "disconnect_reason": connection.disconnect_reason,
    }


class UserTelegramEndpoint(BaseAPIView):
    """The signed-in person's own Telegram connection: see it, start linking, disconnect."""

    def get(self, request):
        connection = TelegramConnection.objects.filter(user=request.user).first()
        return Response(
            {
                "configured": telegram.is_configured(),
                "bot_username": telegram.bot_username() if telegram.is_configured() else "",
                **connection_details(connection),
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        """A single-use link that opens the bot in Telegram (valid 10 minutes); pressing Start there connects."""
        if not telegram.is_configured():
            return Response(
                {"error": "Telegram isn't set up on this instance.", "code": "TELEGRAM_NOT_CONFIGURED"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        username = telegram.bot_username()
        if not username:
            return Response(
                {"error": "Telegram can't be reached right now. Try again later.", "code": "TELEGRAM_UNAVAILABLE"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        token, expires_at = create_link(request.user)
        return Response(
            {"link": f"https://t.me/{username}?start={token}", "expires_at": expires_at},
            status=status.HTTP_201_CREATED,
        )

    def delete(self, request):
        connection = telegram.disconnect(
            request.user.id, TelegramConnection.Reason.USER, by=request.user, request=request
        )
        if connection is None:
            # nothing connected: still void any pending link (done by disconnect) and answer the same way
            connection = TelegramConnection.objects.filter(user=request.user).first()
        return Response(connection_details(connection), status=status.HTTP_200_OK)
