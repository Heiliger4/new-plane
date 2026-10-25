# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel


class TelegramConnection(BaseModel):
    """
    A person's Telegram account, linked through the bot (plane.utils.telegram) so mentions reach them there.

    One row per person, kept after a disconnect so admins can see who disconnected it and when; the Telegram ids
    are only filled while connected. A Telegram account can be connected to one person at a time.
    """

    class Status(models.TextChoices):
        CONNECTED = "connected", "Connected"
        DISCONNECTED = "disconnected", "Disconnected"
        DISCONNECTED_BY_ADMIN = "disconnected_by_admin", "Disconnected by admin"

    class Reason(models.TextChoices):
        USER = "user", "Disconnected by the user"
        USER_IN_TELEGRAM = "user_in_telegram", "Disconnected by the user in Telegram"
        ADMIN = "admin", "Disconnected by an admin"
        BOT_BLOCKED = "bot_blocked", "The user blocked the bot"
        ACCOUNT_DEACTIVATED = "account_deactivated", "Account deactivated"
        OFFBOARDED = "offboarded", "Removed from their last workspace"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram_connection")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.CONNECTED)
    # the Telegram account (user id) and the private chat with the bot; both empty when not connected
    telegram_user_id = models.BigIntegerField(null=True, blank=True)
    chat_id = models.BigIntegerField(null=True, blank=True)
    telegram_username = models.CharField(max_length=64, blank=True, default="")
    connected_at = models.DateTimeField(null=True, blank=True)
    disconnected_at = models.DateTimeField(null=True, blank=True)
    disconnected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    disconnect_reason = models.CharField(max_length=32, choices=Reason.choices, blank=True, default="")

    class Meta:
        verbose_name = "Telegram Connection"
        verbose_name_plural = "Telegram Connections"
        db_table = "telegram_connections"
        ordering = ("-created_at",)
        constraints = [
            # a Telegram account belongs to one person at a time
            models.UniqueConstraint(
                fields=["telegram_user_id"],
                condition=Q(status="connected"),
                name="telegram_connection_one_person_per_account",
            ),
            # connected means both ids are known; otherwise neither is kept
            models.CheckConstraint(
                condition=(
                    Q(status="connected", telegram_user_id__isnull=False, chat_id__isnull=False)
                    | (~Q(status="connected") & Q(chat_id__isnull=True))
                ),
                name="telegram_connection_ids_match_status",
            ),
        ]

    @property
    def is_connected(self):
        return self.status == self.Status.CONNECTED and self.chat_id is not None

    def __str__(self):
        return f"{self.user_id} <{self.status}>"
