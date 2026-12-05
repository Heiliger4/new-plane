# Django imports
from django.conf import settings
from django.db import models

from .base import BaseModel


class DirectMessage(BaseModel):
    """
    A private message between two people of a workspace, sent from a profile page. Only the sender and the receiver
    can read it; it is never written to the activity log.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="direct_messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_direct_messages")
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_direct_messages"
    )
    # plain text, never HTML
    body = models.TextField()
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Direct Message"
        verbose_name_plural = "Direct Messages"
        db_table = "direct_messages"
        ordering = ("created_at",)
        indexes = [models.Index(fields=["workspace", "sender", "receiver", "created_at"], name="dm_conversation_idx")]

    def __str__(self):
        return f"{self.sender_id} -> {self.receiver_id}"
