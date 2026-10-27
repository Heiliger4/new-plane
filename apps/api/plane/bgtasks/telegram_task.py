"""
Delivering notifications to Telegram (see plane.utils.telegram): mentions by default, and whatever other kinds of event
the workspace's admins turn on for Telegram (Workspace settings, Notifications).

- The connection is checked when the message is sent, not when it was queued: once someone disconnects (or an admin
  does), queued messages for them are dropped.
- Each mention is sent once: the same mention event processed twice, or the task run twice, sends one message.
- Network trouble, Telegram server errors and rate limits are retried (MAX_RETRIES, growing waits); a chat that
  can't be reached (the bot was blocked) closes the connection; other errors are logged and dropped.
- Nothing here can affect in-app or email notifications, which are saved before this runs.
"""

# Python imports
import hashlib
import logging

# Third party imports
from celery import shared_task

# Django imports
from django.core.cache import cache

# Module imports
from plane.utils import notification_policy
from plane.utils.telegram.client import TelegramError, answer_callback, edit_message, send_message
from plane.utils.telegram.connections import connected_chat_id, disconnect
from plane.utils.telegram.messages import category, describe, render

logger = logging.getLogger("plane.worker")

MAX_RETRIES = 5
REPEAT_SECONDS = 30
SENT_TTL_SECONDS = 2 * 24 * 3600


def _backoff(retries):
    return min(30 * 2**retries, 900)


@shared_task(bind=True, max_retries=MAX_RETRIES, acks_late=True)
def send_mention_to_telegram(self, notification_id):
    from plane.db.models import Notification

    notification = (
        Notification.objects.select_related("workspace", "triggered_by", "receiver").filter(pk=notification_id).first()
    )
    if notification is None:
        return "skipped"
    receiver = str(notification.receiver_id)
    chat_id = connected_chat_id(receiver)
    if chat_id is None:
        return "not-connected"
    # what the workspace sends to Telegram and the person's own (admin-managed) settings
    policy = notification_policy.policy_for(notification.workspace_id)
    preferences = notification_policy.preferences_for(receiver)
    if not notification_policy.allows(policy, preferences, "telegram", category(notification)):
        return "muted"

    details = describe(notification)
    sent_key = f"telegram:sent:{details['event']}"
    # claim the mention event: a duplicate (same event, or this task delivered twice) finds it taken
    if not cache.add(sent_key, notification_id, SENT_TTL_SECONDS):
        return "duplicate"
    try:
        text, markup = render(details)
        send_message(chat_id, text, markup)
        return "sent"
    except TelegramError as error:
        if error.kind == "unreachable":
            logger.warning("Telegram chat unreachable for user %s; disconnecting", receiver)
            disconnect(receiver, "bot_blocked")
            return "unreachable"
        if error.kind in ("transient", "rate_limited") and self.request.retries < MAX_RETRIES:
            cache.delete(sent_key)
            countdown = error.retry_after if error.kind == "rate_limited" else _backoff(self.request.retries)
            raise self.retry(countdown=countdown, exc=error) from None
        logger.error("Telegram mention for user %s not delivered: %s", receiver, error.kind)
        return "failed"


@shared_task(bind=True, max_retries=3)
def send_telegram_reply(self, action, text=None):
    """
    The bot's answer to a message or a button: {"method": "send" | "edit" | "answer", ...}. The same text isn't sent
    to the same chat twice within REPEAT_SECONDS (pressing Start again and again gets one answer).
    """
    if not isinstance(action, dict):  # (chat_id, text) from before buttons existed
        action = {"method": "send", "chat_id": action, "text": text}
    method = action.get("method")
    try:
        if method == "answer":
            answer_callback(action["callback_query_id"], action.get("text") or "")
        elif method == "edit":
            edit_message(action["chat_id"], action["message_id"], action["text"], action.get("reply_markup"))
        else:
            digest = hashlib.sha256(str(action["text"]).encode()).hexdigest()[:24]
            if not cache.add(f"telegram:reply:{action['chat_id']}:{digest}", 1, REPEAT_SECONDS):
                return "repeat"
            try:
                send_message(action["chat_id"], action["text"], action.get("reply_markup"))
            except TelegramError:
                cache.delete(f"telegram:reply:{action['chat_id']}:{digest}")
                raise
        return "done"
    except TelegramError as error:
        if error.kind in ("transient", "rate_limited") and self.request.retries < 3:
            raise self.retry(countdown=error.retry_after or _backoff(self.request.retries), exc=error) from None
        logger.warning("Telegram reply not delivered: %s", error.kind)
        return "failed"
