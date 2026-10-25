"""
Telegram mention notifications: people link their Telegram account to Eaglelion through the bot (connections), the
bot answers what Telegram sends it (updates), and mentions are delivered by plane.bgtasks.telegram_task (messages).
"""

from .client import TelegramError, bot_username, is_configured  # noqa: F401
from .connections import connected_chat_id, create_link, disconnect  # noqa: F401


def queue_mention_notifications(notifications):
    """
    Queue a Telegram message for each notification its receiver should get there: they connected Telegram, and the
    workspace sends that kind of event to Telegram (mentions by default) and their own settings allow it. Called right
    after notifications are saved; never raises, so Telegram can't get in the way of in-app notifications.
    """
    try:
        if not is_configured() or not notifications:
            return 0
        from plane.bgtasks.telegram_task import send_mention_to_telegram
        from plane.db.models import TelegramConnection
        from plane.utils import notification_policy

        from .messages import category

        connected = {
            str(user_id)
            for user_id in TelegramConnection.objects.filter(
                user_id__in={notification.receiver_id for notification in notifications},
                status=TelegramConnection.Status.CONNECTED,
            ).values_list("user_id", flat=True)
        }
        policies, preferences, queued = {}, {}, 0
        for notification in notifications:
            receiver = str(notification.receiver_id)
            if receiver not in connected:
                continue
            workspace = str(notification.workspace_id)
            if workspace not in policies:
                policies[workspace] = notification_policy.policy_for(workspace)
            if receiver not in preferences:
                preferences[receiver] = notification_policy.preferences_for(receiver)
            if notification_policy.allows(
                policies[workspace], preferences[receiver], "telegram", category(notification)
            ):
                send_mention_to_telegram.delay(str(notification.id))
                queued += 1
        return queued
    except Exception as error:
        import logging

        logging.getLogger("plane.worker").error("Queueing Telegram messages failed: %s", error.__class__.__name__)
        return 0


queue_notifications = queue_mention_notifications
