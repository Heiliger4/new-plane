"""Missed deadlines in the background: the daily check (Celery beat), and deadline emails and Telegram messages."""

# Python imports
import html
import logging

# Third party imports
from celery import shared_task

# Django imports
from django.core.mail import EmailMultiAlternatives, get_connection

# Module imports
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.telegram.client import TelegramError, send_message
from plane.utils.telegram.connections import connected_chat_id, disconnect
from plane.utils.telegram.messages import RULE, linkable

logger = logging.getLogger("plane.worker")


@shared_task
def daily_deadline_check():
    """Open, update and escalate delay cases in every workspace with deadline approvals on."""
    from plane.utils.deadlines.detection import daily_check

    results = daily_check()
    logger.info("Deadline check: %s", results)
    return results


@shared_task(bind=True, max_retries=3)
def send_deadline_email(self, receiver_id, subject, text, url):
    from plane.utils.deadlines.notify import user_email

    email = user_email(receiver_id)
    if not email:
        return "no-email"
    try:
        host, user, password, port, use_tls, use_ssl, sender = get_email_configuration()
        if not host:
            return "no-email-settings"
        body = f"{text}\n\nOpen it in Eaglelion: {url}"
        html_body = (
            '<div style="font-family:Arial,sans-serif;font-size:14px;color:#1f2937">'
            f"<p>{html.escape(text)}</p>"
            f'<p><a href="{html.escape(url)}" style="color:#9d2a2f">Open it in Eaglelion</a></p>'
            '<p style="color:#6b7280;font-size:12px">Missed deadlines and their approvals. Workspace admins choose '
            "which of these are emailed in Workspace settings, Notifications.</p></div>"
        )
        connection = get_connection(
            host=host,
            port=int(port),
            username=user,
            password=password,
            use_tls=use_tls == "1",
            use_ssl=use_ssl == "1",
        )
        message = EmailMultiAlternatives(
            subject=subject[:200], body=body, from_email=sender, to=[email], connection=connection
        )
        message.attach_alternative(html_body, "text/html")
        message.send()
        return "sent"
    except Exception as error:  # noqa: BLE001 - retried a few times, then logged
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=60 * (self.request.retries + 1), exc=error) from None
        logger.error("Deadline email to %s not sent: %s", receiver_id, error.__class__.__name__)
        return "failed"


@shared_task(bind=True, max_retries=3)
def send_deadline_telegram(self, receiver_id, text, url):
    chat_id = connected_chat_id(str(receiver_id))
    if chat_id is None:
        return "not-connected"
    lines = ["⏰  <b>Missed deadline</b>", RULE, html.escape(text)]
    markup = None
    if linkable(url):
        markup = {"inline_keyboard": [[{"text": "Open in Eaglelion  ↗", "url": url}]]}
    else:
        lines += ["", f"🔗  {html.escape(url)}"]
    try:
        send_message(chat_id, "\n".join(lines), markup)
        return "sent"
    except TelegramError as error:
        if error.kind == "unreachable":
            disconnect(str(receiver_id), "bot_blocked")
            return "unreachable"
        if error.kind in ("transient", "rate_limited") and self.request.retries < self.max_retries:
            countdown = error.retry_after if error.kind == "rate_limited" else 30 * (self.request.retries + 1)
            raise self.retry(countdown=countdown, exc=error) from None
        logger.error("Deadline Telegram message for %s not delivered: %s", receiver_id, error.kind)
        return "failed"
