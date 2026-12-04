# Django imports
from django.conf import settings
from django.db import models

# Module imports
from .base import BaseModel


class UserAuditLog(BaseModel):
    """
    Append-only record of sensitive admin actions on user accounts, such as
    direct account creation and forced password changes.
    """

    class Action(models.TextChoices):
        USER_DIRECT_CREATED = "USER_DIRECT_CREATED", "User Directly Created"
        PASSWORD_CHANGE_FORCED = "PASSWORD_CHANGE_FORCED", "Password Change Forced"
        FORCED_PASSWORD_CHANGED = "FORCED_PASSWORD_CHANGED", "Forced Password Changed"
        TELEGRAM_DISCONNECTED_BY_ADMIN = "TELEGRAM_DISCONNECTED_BY_ADMIN", "Telegram Disconnected By Admin"
        PASSWORD_RESET_BY_ADMIN = "PASSWORD_RESET_BY_ADMIN", "Password Reset By Admin"
        MEMBER_DETAILS_UPDATED = "MEMBER_DETAILS_UPDATED", "Member Details Updated"
        MEMBER_SUSPENDED = "MEMBER_SUSPENDED", "Member Suspended"
        MEMBER_REACTIVATED = "MEMBER_REACTIVATED", "Member Reactivated"
        MEMBER_DELETED = "MEMBER_DELETED", "Member Deleted"
        MEMBER_AVATAR_CHANGED = "MEMBER_AVATAR_CHANGED", "Member Avatar Changed"
        MEMBER_AVATAR_REMOVED = "MEMBER_AVATAR_REMOVED", "Member Avatar Removed"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="audit_actions_performed",
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="audit_events",
    )
    workspace = models.ForeignKey(
        "db.Workspace",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_audit_logs",
    )
    action = models.CharField(max_length=64, choices=Action.choices)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        verbose_name = "User Audit Log"
        verbose_name_plural = "User Audit Logs"
        db_table = "user_audit_logs"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.action} <{self.target_user_id}>"
