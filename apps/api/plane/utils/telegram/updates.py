"""
What the bot does with the updates Telegram sends it (by webhook or polling, see plane.app.views.telegram and the
telegram_bot command), and what it says. Commands:

- "/start <token>" (from the Connect link in Eaglelion): connect this Telegram account;
- "/start" alone: the connection status if connected, otherwise how to connect;
- "/status", "/help";
- "/disconnect": asks to confirm with buttons, then unlinks;
- blocking the bot: the connection is closed.

Each update is handled once, even if Telegram delivers it again. Returns the actions to perform, as dicts for
plane.bgtasks.telegram_task.send_telegram_reply: {"method": "send" | "edit" | "answer", ...}.
"""

# Python imports
import html

# Django imports
from django.core.cache import cache

# Module imports
from .connections import LinkRefused, claim_link, connect, disconnect

BOT_NAME = "EagleUp"

STEPS = (
    "<b>Connect in three steps</b>\n"
    "1️⃣  In Eaglelion, open <b>Profile settings → Notifications</b>\n"
    "2️⃣  Choose <b>Connect to Telegram</b>\n"
    "3️⃣  Press <b>Start</b> in the chat that opens"
)
WELCOME = (
    f"🦅  <b>Welcome to {BOT_NAME}</b>\n"
    "Eaglelion's notification bot: your mentions and updates, right here in Telegram.\n\n"
    f"{STEPS}\n\n"
    "<i>Already connected? Send /status.</i>"
)
HELP = (
    f"🦅  <b>{BOT_NAME} commands</b>\n\n"
    "/status  ·  your connection\n"
    "/disconnect  ·  stop notifications here\n"
    "/help  ·  this list\n\n"
    "<i>To connect, use the link from Eaglelion (Profile settings → Notifications).</i>"
)
REFUSALS = {
    "private_chat_only": "🔒  <b>Private chats only</b>\nPlease connect from a private chat with the bot.",
    "account_inactive": (
        "⛔️  <b>This account can't be connected</b>\nThe Eaglelion account isn't active. Ask your administrator."
    ),
    "telegram_account_in_use": (
        "⚠️  <b>Already connected elsewhere</b>\n"
        "This Telegram account is connected to another Eaglelion account.\n"
        "Send /disconnect first, then use a new link from Eaglelion."
    ),
    "invalid_link": (
        "⏳  <b>This link has expired</b>\n"
        "Connection links work once, for 10 minutes.\n"
        "In Eaglelion choose <b>Connect to Telegram</b> again to get a new one."
    ),
}
STATUS_BUTTONS = {"inline_keyboard": [[{"text": "🔌  Disconnect", "callback_data": "disconnect"}]]}
CONFIRM_BUTTONS = {
    "inline_keyboard": [
        [
            {"text": "Yes, disconnect", "callback_data": "disconnect:yes"},
            {"text": "Keep connected", "callback_data": "disconnect:no"},
        ]
    ]
}
DISCONNECT_QUESTION = (
    "⚠️  <b>Disconnect Telegram?</b>\n"
    "You'll stop getting Eaglelion notifications here.\n"
    "You can reconnect any time from your profile settings."
)
DISCONNECTED = "🔌  <b>Disconnected</b>\nYou won't get Eaglelion notifications here any more."
NOT_CONNECTED = "⚪️  <b>Not connected</b>\nThis Telegram account isn't connected to Eaglelion.\n\n" + STEPS


def _mask(email):
    name, _, domain = str(email or "").partition("@")
    return f"{name[:2]}***@{domain}" if domain else "your account"


def _connection_for(telegram_user_id):
    from plane.db.models import TelegramConnection

    if not telegram_user_id:
        return None
    return (
        TelegramConnection.objects.filter(telegram_user_id=telegram_user_id, status=TelegramConnection.Status.CONNECTED)
        .select_related("user")
        .first()
    )


def _card(connection, title):
    user = connection.user
    since = connection.connected_at.strftime("%d %b %Y") if connection.connected_at else "today"
    name = html.escape(user.display_name or user.first_name or "you")
    return (
        f"{title}\n\n"
        f"👤  {name}\n"
        f"✉️  {html.escape(_mask(user.email))}\n"
        f"📅  Connected {since}\n\n"
        "You'll get a message here when you're mentioned, and for any other updates your admins turn on."
    )


def _send(chat_id, text, reply_markup=None):
    return {"method": "send", "chat_id": chat_id, "text": text, "reply_markup": reply_markup}


def handle_update(update):
    update_id = update.get("update_id")
    if update_id is not None and not cache.add(f"telegram:update:{update_id}", 1, 24 * 3600):
        return []
    if update.get("my_chat_member"):
        return _handle_member_update(update["my_chat_member"])
    if update.get("callback_query"):
        return _handle_button(update["callback_query"])

    message = update.get("message") or {}
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    # the bot only works in a private chat; it stays silent in groups
    if chat.get("type") != "private" or not chat.get("id"):
        return []
    text = str(message.get("text") or "").strip()
    command, _, argument = text.partition(" ")
    command = command.split("@")[0].lower()
    argument = argument.strip()

    if command == "/start" and argument:
        user_id = claim_link(argument)
        if user_id is None:
            # a link pressed again after it connected: say so instead of "expired"
            connection = _connection_for(sender.get("id"))
            if connection is not None:
                return [_send(chat["id"], _card(connection, "✅  <b>You're connected</b>"), STATUS_BUTTONS)]
            return [_send(chat["id"], REFUSALS["invalid_link"])]
        try:
            connection = connect(user_id, sender, chat)
        except LinkRefused as refused:
            return [_send(chat["id"], REFUSALS.get(refused.reason, REFUSALS["invalid_link"]))]
        return [_send(chat["id"], _card(connection, "✅  <b>You're connected</b>"), STATUS_BUTTONS)]

    connection = _connection_for(sender.get("id"))
    if command in ("/start", "/status"):
        if connection is None:
            return [_send(chat["id"], WELCOME if command == "/start" else NOT_CONNECTED)]
        return [_send(chat["id"], _card(connection, "📡  <b>Connection status</b>"), STATUS_BUTTONS)]
    if command in ("/disconnect", "/stop"):
        if connection is None:
            return [_send(chat["id"], NOT_CONNECTED)]
        return [_send(chat["id"], DISCONNECT_QUESTION, CONFIRM_BUTTONS)]
    return [_send(chat["id"], HELP)]


def _handle_button(query):
    """The buttons under the bot's messages; only ever act on the presser's own connection."""
    message = query.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    message_id = message.get("message_id")
    data = str(query.get("data") or "")
    actions = [{"method": "answer", "callback_query_id": query.get("id"), "text": ""}]
    if not chat_id or not message_id:
        return actions
    connection = _connection_for((query.get("from") or {}).get("id"))

    def edit(text, markup=None):
        return {"method": "edit", "chat_id": chat_id, "message_id": message_id, "text": text, "reply_markup": markup}

    if connection is None:
        actions.append(edit(NOT_CONNECTED))
    elif data == "disconnect":
        actions.append(edit(DISCONNECT_QUESTION, CONFIRM_BUTTONS))
    elif data == "disconnect:yes":
        disconnect(connection.user_id, "user_in_telegram")
        actions[0]["text"] = "Disconnected"
        actions.append(edit(DISCONNECTED))
    elif data == "disconnect:no":
        actions[0]["text"] = "Still connected"
        actions.append(edit(_card(connection, "👍  <b>Still connected</b>"), STATUS_BUTTONS))
    return actions


def _handle_member_update(member_update):
    """The person blocked (or stopped) the bot: their connection can't be used any more."""
    chat = member_update.get("chat") or {}
    status = (member_update.get("new_chat_member") or {}).get("status")
    if chat.get("type") == "private" and status in ("kicked", "left"):
        connection = _connection_for((member_update.get("from") or {}).get("id"))
        if connection is not None:
            disconnect(connection.user_id, "bot_blocked")
    return []


BOT_COMMANDS = [
    {"command": "status", "description": "Your Eaglelion connection"},
    {"command": "disconnect", "description": "Stop notifications here"},
    {"command": "help", "description": "What this bot does"},
]
BOT_DESCRIPTION = (
    "EagleUp is Eaglelion's notification bot. Connect it from Eaglelion (Profile settings → Notifications) to get "
    "your mentions and updates here."
)
BOT_SHORT_DESCRIPTION = "Eaglelion notifications: your mentions and updates, in Telegram."


def configure_bot(force=False):
    """The bot's command menu and descriptions (once a day at most)."""
    from .client import TelegramError, call

    if not force and (cache.get("telegram:bot-configured") or cache.get("telegram:bot-configure-wait")):
        return True
    try:
        call("setMyCommands", {"commands": BOT_COMMANDS})
        call("setMyDescription", {"description": BOT_DESCRIPTION})
        call("setMyShortDescription", {"short_description": BOT_SHORT_DESCRIPTION})
    except TelegramError:
        # Telegram unreachable: try again in a few minutes, not on every poll
        cache.set("telegram:bot-configure-wait", 1, 300)
        return False
    cache.set("telegram:bot-configured", 1, 24 * 3600)
    return True
