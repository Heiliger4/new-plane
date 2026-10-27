"""
The Telegram message for a notification: a short card with what happened, who did it, where, the words that matter
and a button to open it in Eaglelion. Everything that comes from people is escaped.
"""

# Python imports
import hashlib
import html
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

# Django imports
from django.conf import settings

MENTION_SENDERS = (
    "in_app:issue_activities:mentioned",
    "in_app:page:mentioned",
    "in_app:project_team_comment:mentioned",
)
MAX_EXCERPT = 400
RULE = "┈┈┈┈┈┈┈┈┈┈┈┈┈┈"
DEFAULT_TIMEZONE = "Africa/Addis_Ababa"

HEADERS = {
    "mention": "💬  <b>You were mentioned</b>",
    "comment": "🗨  <b>New comment</b>",
    "comment_edited": "✏️  <b>Comment edited</b>",
    "comment_deleted": "🗑  <b>Comment deleted</b>",
    "state_change": "🔄  <b>Status changed</b>",
    "issue_completed": "✅  <b>Work item completed</b>",
    "property_change": "✏️  <b>Work item updated</b>",
}
FIELD_NAMES = {
    "priority": "priority",
    "assignees": "assignees",
    "labels": "labels",
    "start_date": "start date",
    "target_date": "due date",
    "estimate_point": "estimate",
    "cycles": "cycle",
    "modules": "module",
    "parent": "parent",
    "name": "title",
    "description": "description",
}


def is_mention(notification):
    return notification.sender in MENTION_SENDERS


def category(notification):
    from plane.bgtasks.notification_task import _category

    return _category(notification)


def app_url(path):
    base = (settings.APP_BASE_URL or settings.WEB_URL or "http://localhost:3000").rstrip("/")
    return f"{base}/{path.lstrip('/')}"


def _clean(value):
    value = "" if value in (None, "None") else str(value)
    return " ".join(value.split())


def _shorten(text, limit=MAX_EXCERPT):
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _html_text(content, receiver_id):
    """The words of editor HTML, mentions written as @name (the block around the receiver's mention if there's one)."""
    from plane.bgtasks.mention_notification_task import _display_names, mention_excerpt, user_mentions

    if not content or content == "None":
        return ""
    names = _display_names(user_mentions(content))
    return mention_excerpt(content, str(receiver_id), names)


def _when(notification):
    """When it happened, in the receiver's own timezone: "Tue, 27 Oct 2026 · 11:58 EAT"."""
    moment = notification.created_at
    if moment is None:
        return ""
    receiver = getattr(notification, "receiver", None)
    try:
        zone = ZoneInfo(getattr(receiver, "user_timezone", None) or DEFAULT_TIMEZONE)
    except Exception:
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    local = moment.astimezone(zone)
    return f"{local:%a, %d %b %Y} · {local:%H:%M} {local.tzname()}"


def describe(notification):
    """The parts of the message: {"header", "line", "slot", "title", "excerpt", "when", "url", "event"}."""
    data = notification.data or {}
    slug = notification.workspace.slug
    actor = notification.triggered_by
    actor_name = _clean(actor.display_name or actor.first_name or actor.email) if actor else "Someone"
    kind = category(notification)
    header = HEADERS.get(kind, HEADERS["property_change"])

    if notification.entity_name == "issue":
        issue = data.get("issue") or {}
        activity = data.get("issue_activity") or {}
        key = f"{issue.get('identifier')}-{issue.get('sequence_id')}"
        slot = f"🗂  <b>Work item</b> · {html.escape(key)}"
        title = html.escape(_clean(issue.get("name")))
        url = app_url(f"{quote(slug)}/browse/{quote(key)}/")
        event = f"issue:{notification.entity_identifier}:{activity.get('id')}"
        field = activity.get("field")
        new_value, old_value = _clean(activity.get("new_value")), _clean(activity.get("old_value"))
        excerpt = ""
        if kind == "mention":
            where = "in a comment" if field == "comment" else "in the description"
            line = f"<b>{html.escape(actor_name)}</b> mentioned you {where}"
            excerpt = _html_text(activity.get("new_value"), notification.receiver_id)
        elif kind == "comment" and activity.get("verb") == "deleted":
            # the comment is gone: say so, never "New comment"
            header = HEADERS["comment_deleted"]
            line = f"<b>{html.escape(actor_name)}</b> deleted a comment"
            # what was deleted, so the reader knows which comment it was
            excerpt = _html_text(activity.get("old_value"), notification.receiver_id)
        elif kind == "comment" and activity.get("verb") == "updated":
            header = HEADERS["comment_edited"]
            line = f"<b>{html.escape(actor_name)}</b> edited a comment"
            excerpt = _html_text(activity.get("new_value"), notification.receiver_id)
        elif kind == "comment":
            line = f"<b>{html.escape(actor_name)}</b> commented"
            excerpt = _html_text(activity.get("new_value"), notification.receiver_id)
        elif kind == "issue_completed":
            line = f"<b>{html.escape(actor_name)}</b> marked it <b>{html.escape(new_value or 'done')}</b>"
        elif kind == "state_change":
            line = f"<b>{html.escape(actor_name)}</b> moved it to <b>{html.escape(new_value or 'another state')}</b>"
        else:
            label = FIELD_NAMES.get(field, _clean(field).replace("_", " ") or "details")
            if activity.get("verb") == "deleted":
                line = f"<b>{html.escape(actor_name)}</b> deleted the {html.escape(label)}"
            elif new_value and old_value and len(new_value) < 80 and len(old_value) < 80:
                change = f"{html.escape(old_value)} → <b>{html.escape(new_value)}</b>"
                line = f"<b>{html.escape(actor_name)}</b> changed the {html.escape(label)}: {change}"
            elif new_value and len(new_value) < 80:
                line = (
                    f"<b>{html.escape(actor_name)}</b> set the {html.escape(label)} to <b>{html.escape(new_value)}</b>"
                )
            else:
                line = f"<b>{html.escape(actor_name)}</b> updated the {html.escape(label)}"
    else:
        mention = data.get("mention") or {}
        excerpt = _clean(mention.get("excerpt") or notification.message_stripped)
        project_id = mention.get("project_id")
        title = html.escape(_clean(mention.get("name")) or "Untitled")
        if mention.get("kind") == "page":
            line = f"<b>{html.escape(actor_name)}</b> mentioned you in a page"
            slot = "📄  <b>Page</b>"
            url = app_url(f"{quote(slug)}/projects/{project_id}/pages/{mention.get('page_id')}")
        else:
            line = f"<b>{html.escape(actor_name)}</b> mentioned you in a teamspace discussion"
            slot = "👥  <b>Teamspace discussion</b>"
            url = app_url(f"{quote(slug)}/projects/{project_id}/teamspaces/{mention.get('teamspace_id')}")
        digest = hashlib.sha256(excerpt.encode()).hexdigest()[:16]
        event = f"{mention.get('kind')}:{notification.entity_identifier}:{mention.get('comment_id') or digest}"
    return {
        "header": header,
        "line": line,
        "slot": slot,
        "title": title,
        "excerpt": _shorten(excerpt),
        "when": _when(notification),
        "url": url,
        "event": f"{notification.receiver_id}:{event}",
    }


def linkable(url):
    """Telegram only accepts public https addresses in buttons and links."""
    host = urlparse(url).hostname or ""
    return url.startswith("https://") and host not in ("localhost", "127.0.0.1") and "." in host


def render(details):
    """
    (text, reply_markup): the card, and an "Open in Eaglelion" button when Telegram can open the address.

        🗑  Comment deleted
        ┈┈┈┈┈┈┈┈┈┈┈┈┈┈
        👤  amanuel deleted a comment
        🗂  Work item · CBECN-16
        📌  Webhook signature verification guide

        ▍ the comment

        🕒  Tue, 27 Oct 2026 · 11:58 EAT
    """
    lines = [details["header"], RULE, f"👤  {details['line']}", details["slot"], f"📌  <b>{details['title']}</b>"]
    if details["excerpt"]:
        lines += ["", f"<blockquote>{html.escape(details['excerpt'])}</blockquote>"]
    if details.get("when"):
        lines += ["", f"🕒  <i>{html.escape(details['when'])}</i>"]
    markup = None
    if linkable(details["url"]):
        markup = {"inline_keyboard": [[{"text": "Open in Eaglelion  ↗", "url": details["url"]}]]}
    else:
        # local addresses can't be buttons; still shown so it can be copied
        lines += ["", f"🔗  {html.escape(details['url'])}"]
    return "\n".join(lines), markup
