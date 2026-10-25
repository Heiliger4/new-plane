"""
Calls to the Telegram Bot API. The bot token never leaves the server: it is only part of the request URL, which is
never logged or put in an error message.
"""

# Python imports
import logging

# Third party imports
import requests

# Django imports
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger("plane.worker")

TIMEOUT_SECONDS = 15


class TelegramError(Exception):
    """
    A failed Bot API call. `kind` says what to do about it:
    - "transient": network trouble or a Telegram server error, worth retrying;
    - "rate_limited": retry after `retry_after` seconds;
    - "unreachable": the chat can't receive messages (the bot was blocked, the chat or user is gone): stop sending;
    - "invalid": the request itself is wrong; retrying won't help.
    """

    def __init__(self, kind, description="", retry_after=None):
        super().__init__(f"Telegram {kind}: {description}"[:300])
        self.kind = kind
        self.description = description
        self.retry_after = retry_after


def is_configured():
    return bool(settings.TELEGRAM_BOT_TOKEN)


def call(method, payload=None, timeout=TIMEOUT_SECONDS):
    """The `result` of a Bot API method, or TelegramError."""
    if not is_configured():
        raise TelegramError("invalid", "the bot isn't configured")
    url = f"{settings.TELEGRAM_API_BASE_URL.rstrip('/')}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    try:
        response = requests.post(url, json=payload or {}, timeout=timeout)
    except requests.RequestException as error:
        # the message of a requests error contains the URL, so the token: only its kind is kept
        raise TelegramError("transient", error.__class__.__name__) from None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.ok and body.get("ok"):
        return body.get("result")
    description = str(body.get("description") or response.reason or "")[:200]
    code = body.get("error_code") or response.status_code
    if code == 429:
        retry_after = (body.get("parameters") or {}).get("retry_after") or 30
        raise TelegramError("rate_limited", description, retry_after=int(retry_after))
    if code >= 500:
        raise TelegramError("transient", description)
    lowered = description.lower()
    if code == 403 or "chat not found" in lowered or "user is deactivated" in lowered or "bot was blocked" in lowered:
        raise TelegramError("unreachable", description)
    raise TelegramError("invalid", description)


def send_message(chat_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return call("sendMessage", payload)


def edit_message(chat_id, message_id, text, reply_markup=None):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
        "reply_markup": reply_markup or {"inline_keyboard": []},
    }
    return call("editMessageText", payload)


def answer_callback(callback_query_id, text=""):
    return call("answerCallbackQuery", {"callback_query_id": callback_query_id, "text": text[:190]})


def bot_username():
    """The bot's @username (without @), from the settings or asked from Telegram once a day."""
    if settings.TELEGRAM_BOT_USERNAME:
        return settings.TELEGRAM_BOT_USERNAME.lstrip("@")
    cached = cache.get("telegram:bot_username")
    if cached:
        return cached
    try:
        username = (call("getMe") or {}).get("username") or ""
    except TelegramError as error:
        logger.warning("Telegram getMe failed: %s", error.kind)
        return ""
    if username:
        cache.set("telegram:bot_username", username, 24 * 3600)
    return username
