# Django imports
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import DirectMessage, Workspace, WorkspaceMember

from .. import BaseAPIView

MAX_BODY = 5000
PAGE = 200


def serialize_message(message):
    return {
        "id": str(message.id),
        "sender_id": str(message.sender_id),
        "receiver_id": str(message.receiver_id),
        "body": message.body,
        "created_at": message.created_at,
        "read_at": message.read_at,
    }


def conversation(workspace, me, other_id):
    return DirectMessage.objects.filter(workspace=workspace).filter(
        Q(sender=me, receiver_id=other_id) | Q(sender_id=other_id, receiver=me)
    )


class DirectMessageListEndpoint(BaseAPIView):
    """
    The signed-in person's conversations, most recent first: the other person, the last message and how many of
    theirs are unread.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        me = request.user
        messages = (
            DirectMessage.objects.filter(workspace=workspace)
            .filter(Q(sender=me) | Q(receiver=me))
            .order_by("-created_at")
            .values("id", "sender_id", "receiver_id", "body", "created_at", "read_at")[:2000]
        )
        conversations = {}
        for message in messages:
            other = message["receiver_id"] if message["sender_id"] == me.id else message["sender_id"]
            row = conversations.get(other)
            if row is None:
                row = conversations[other] = {
                    "user_id": str(other),
                    "last_message": {
                        "body": message["body"][:200],
                        "created_at": message["created_at"],
                        "mine": message["sender_id"] == me.id,
                    },
                    "unread": 0,
                }
            if message["sender_id"] == other and message["read_at"] is None:
                row["unread"] += 1
        active = set(
            WorkspaceMember.objects.filter(
                workspace=workspace, is_active=True, member_id__in=list(conversations)
            ).values_list("member_id", flat=True)
        )
        return Response([row for other, row in conversations.items() if other in active])


class DirectMessageEndpoint(BaseAPIView):
    """
    The private conversation between the signed-in person and one other member of the workspace (from their profile
    page): only these two can read or write it. GET returns the latest messages, oldest first, and marks the other
    person's messages as read; POST {"body": "..."} sends one.
    """

    def _other(self, slug, user_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not WorkspaceMember.objects.filter(workspace=workspace, member_id=user_id, is_active=True).exists():
            return workspace, Response({"error": "This person is not in the workspace."}, status=404)
        return workspace, None

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, user_id):
        workspace, error = self._other(slug, user_id)
        if error:
            return error
        messages = list(conversation(workspace, request.user, user_id).order_by("-created_at")[:PAGE])
        DirectMessage.objects.filter(
            workspace=workspace, sender_id=user_id, receiver=request.user, read_at__isnull=True
        ).update(read_at=timezone.now())
        return Response([serialize_message(m) for m in reversed(messages)])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, user_id):
        if str(user_id) == str(request.user.id):
            return Response({"error": "You can't message yourself."}, status=status.HTTP_400_BAD_REQUEST)
        workspace, error = self._other(slug, user_id)
        if error:
            return error
        body = str(request.data.get("body") or "").strip()
        if not body:
            return Response({"body": ["Write a message."]}, status=status.HTTP_400_BAD_REQUEST)
        if len(body) > MAX_BODY:
            return Response({"body": [f"Keep it under {MAX_BODY} characters."]}, status=status.HTTP_400_BAD_REQUEST)
        message = DirectMessage.objects.create(workspace=workspace, sender=request.user, receiver_id=user_id, body=body)
        return Response(serialize_message(message), status=status.HTTP_201_CREATED)


class DirectMessageDetailEndpoint(BaseAPIView):
    """Delete a message you sent."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, user_id, message_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        message = conversation(workspace, request.user, user_id).filter(pk=message_id).first()
        if message is None:
            return Response({"error": "Message not found."}, status=status.HTTP_404_NOT_FOUND)
        if message.sender_id != request.user.id:
            return Response({"error": "You can only delete your own messages."}, status=status.HTTP_403_FORBIDDEN)
        message.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
