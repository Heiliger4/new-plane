# Django imports
from django.conf import settings
from django.db import models

# Module imports
from .base import BaseModel


class AssistantConversation(BaseModel):
    """One of the C-Suite's conversations with Griffin, the AI assistant. Only its owner can see it."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="assistant_conversations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assistant_conversations")
    title = models.CharField(max_length=255)
    last_message_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Assistant Conversation"
        verbose_name_plural = "Assistant Conversations"
        db_table = "assistant_conversations"
        ordering = ("-last_message_at",)

    def __str__(self):
        return self.title


class AssistantMessage(BaseModel):
    """A question or an answer in an assistant conversation."""

    ROLE_CHOICES = (("user", "User"), ("assistant", "Assistant"))

    conversation = models.ForeignKey(AssistantConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    text = models.TextField()
    model = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        verbose_name = "Assistant Message"
        verbose_name_plural = "Assistant Messages"
        db_table = "assistant_messages"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.role}: {self.text[:40]}"


class AssistantRule(BaseModel):
    """
    A rule in the assistant's knowledge base, written by a workspace admin: how Griffin should behave, company
    terms and facts, what to focus on. Every active rule goes into the assistant's instructions.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="assistant_rules")
    title = models.CharField(max_length=255)
    content = models.TextField()
    is_active = models.BooleanField(default=True)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "Assistant Rule"
        verbose_name_plural = "Assistant Rules"
        db_table = "assistant_rules"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.title
