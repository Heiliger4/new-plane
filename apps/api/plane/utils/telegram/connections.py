"""
Linking a person's Telegram account, and unlinking it.

Linking proves both sides: the person asks for a link while signed in to Eaglelion (a random single-use token, valid
LINK_TTL_SECONDS, bound to them), opens it in Telegram and presses Start. Telegram then sends the bot "/start <token>"
from their account, with their Telegram user id and the chat id, so nobody types an id and nobody can link an
account they can't use. Only a hash of the token is kept; asking for a new link, connecting or disconnecting voids
the previous one.
"""

# Python imports
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone as dt_timezone

# Django imports
from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

LINK_TTL_SECONDS = 10 * 60
# Telegram allows A-Z, a-z, 0-9, _ and - in a start parameter, up to 64 characters
TOKEN_BYTES = 24


def _digest(token):
    return hmac.new(settings.SECRET_KEY.encode(), str(token).encode(), hashlib.sha256).hexdigest()[:48]


def _token_key(token_hash):
    return f"telegram:link:{token_hash}"


def _user_key(user_id):
    return f"telegram:link-user:{user_id}"


def _pending_key(user_id):
    return f"telegram:link-pending:{user_id}"


def void_link(user_id):
    """Void the person's outstanding link, if any."""
    token_hash = cache.get(_user_key(user_id))
    if token_hash:
        cache.delete(_token_key(token_hash))
    cache.delete(_user_key(user_id))
    cache.delete(_pending_key(user_id))


REUSE_MIN_SECONDS = 60


def create_link(user):
    """
    The person's link token, and when it expires. While a link is still open (more than REUSE_MIN_SECONDS left) the
    same one is returned, so asking again (a second click) can't void the link about to be used; otherwise a new one.
    The token itself is only kept encrypted, for that reuse.
    """
    from plane.utils.crypto import DecryptionError, seal, unseal_text

    pending = cache.get(_pending_key(user.id))
    if pending and pending.get("expires", 0) - time.time() > REUSE_MIN_SECONDS:
        try:
            token = unseal_text(pending["token"], context=f"telegram-link:{user.id}")
            if cache.get(_token_key(_digest(token))):
                return token, datetime.fromtimestamp(pending["expires"], tz=dt_timezone.utc)
        except DecryptionError:
            pass
    void_link(user.id)
    token = secrets.token_urlsafe(TOKEN_BYTES)
    token_hash = _digest(token)
    expires = time.time() + LINK_TTL_SECONDS
    cache.set(_token_key(token_hash), {"user_id": str(user.id), "expires": expires}, LINK_TTL_SECONDS)
    cache.set(_user_key(user.id), token_hash, LINK_TTL_SECONDS)
    cache.set(
        _pending_key(user.id),
        {"token": seal(token, context=f"telegram-link:{user.id}"), "expires": expires},
        LINK_TTL_SECONDS,
    )
    return token, datetime.fromtimestamp(expires, tz=dt_timezone.utc)


def claim_link(token):
    """The user id a valid token was made for, using it up; None if it's unknown, expired or already used."""
    if not token or len(token) > 64:
        return None
    token_hash = _digest(token)
    record = cache.get(_token_key(token_hash))
    if not record or record.get("expires", 0) < time.time():
        return None
    # only one claim can win, even if Telegram delivers the same /start twice at once
    if not cache.add(f"telegram:link-used:{token_hash}", 1, LINK_TTL_SECONDS):
        return None
    cache.delete(_token_key(token_hash))
    if cache.get(_user_key(record["user_id"])) == token_hash:
        cache.delete(_user_key(record["user_id"]))
        cache.delete(_pending_key(record["user_id"]))
    return record["user_id"]


class LinkRefused(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def connect(user_id, telegram_user, chat):
    """
    Connect the Telegram account that pressed Start to the person the token was for. `telegram_user` and `chat` are
    the "from" and "chat" objects of Telegram's message. Returns the connection; LinkRefused when it can't be done.
    """
    from plane.db.models import TelegramConnection, User
    from plane.utils.activity_log import record_account_event

    if chat.get("type") != "private" or telegram_user.get("is_bot") or chat.get("id") != telegram_user.get("id"):
        raise LinkRefused("private_chat_only")
    telegram_user_id = int(telegram_user["id"])
    username = str(telegram_user.get("username") or "")[:64]
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=user_id, is_active=True, is_bot=False).first()
            if user is None:
                raise LinkRefused("account_inactive")
            taken = (
                TelegramConnection.objects.select_for_update()
                .filter(telegram_user_id=telegram_user_id, status=TelegramConnection.Status.CONNECTED)
                .exclude(user_id=user.id)
                .exists()
            )
            if taken:
                raise LinkRefused("telegram_account_in_use")
            connection, _ = TelegramConnection.objects.select_for_update().get_or_create(
                user=user,
                defaults={"status": TelegramConnection.Status.DISCONNECTED},
            )
            connection.status = TelegramConnection.Status.CONNECTED
            connection.telegram_user_id = telegram_user_id
            connection.chat_id = int(chat["id"])
            connection.telegram_username = username
            connection.connected_at = timezone.now()
            connection.disconnected_at = None
            connection.disconnected_by = None
            connection.disconnect_reason = ""
            connection.save()
    except IntegrityError:
        # the same Telegram account connected elsewhere at the same moment
        raise LinkRefused("telegram_account_in_use") from None
    void_link(user.id)
    record_account_event(user, "telegram-connected", details={"telegram": f"@{username}" if username else "connected"})
    return connection


def disconnect(user_id, reason, by=None, request=None):
    """
    Disconnect the person's Telegram account: the chat id is forgotten at once, so nothing (not even a message queued
    earlier) reaches it any more, and any pending link is voided. Returns the connection, or None if it wasn't
    connected.
    """
    from plane.db.models import TelegramConnection
    from plane.utils.activity_log import record_account_event

    void_link(user_id)
    with transaction.atomic():
        connection = (
            TelegramConnection.objects.select_for_update()
            .filter(user_id=user_id, status=TelegramConnection.Status.CONNECTED)
            .select_related("user")
            .first()
        )
        if connection is None:
            return None
        connection.status = (
            TelegramConnection.Status.DISCONNECTED_BY_ADMIN
            if reason == TelegramConnection.Reason.ADMIN
            else TelegramConnection.Status.DISCONNECTED
        )
        connection.chat_id = None
        connection.telegram_user_id = None
        connection.disconnected_at = timezone.now()
        connection.disconnected_by = by
        connection.disconnect_reason = reason
        connection.save()
    details = {"reason": connection.get_disconnect_reason_display()}
    if by is not None and by.id != connection.user_id:
        details["by"] = by.display_name or by.email
    record_account_event(connection.user, "telegram-disconnected", request=request, details=details)
    return connection


def connected_chat_id(user_id):
    """The chat to message the person in, or None when they aren't connected (checked at the moment of sending)."""
    from plane.db.models import TelegramConnection

    return (
        TelegramConnection.objects.filter(
            user_id=user_id,
            status=TelegramConnection.Status.CONNECTED,
            chat_id__isnull=False,
            user__is_active=True,
        )
        .values_list("chat_id", flat=True)
        .first()
    )
