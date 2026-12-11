"""Missed deadlines in the background: the daily check and the evening report (Celery beat), and their emails and
Telegram messages."""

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


@shared_task
def hourly_deadline_check():
    """Every 6 hours: open the cases of deadlines missed since the last check, so they reach Approvals the same day."""
    from plane.utils.deadlines.detection import hourly_open

    results = hourly_open()
    if results:
        logger.info("Hourly deadline check opened: %s", results)
    return results


@shared_task
def minute_deadline_check():
    """
    Every minute: open the case of a work item as soon as its due time passes (its own, else the default), and send
    the idle people alerts whose time came.
    """
    from plane.utils.deadlines.detection import hourly_open

    from plane.utils.deadlines.daily_report import send_due_idle_alerts

    results = hourly_open(recent=True)
    if results:
        logger.info("Deadline check opened: %s", results)
    # and, at each workspace's idle alert time, who became idle
    try:
        idle = send_due_idle_alerts()
        if idle:
            logger.info("Idle people alerts: %s", idle)
    except Exception:  # noqa: BLE001 - the case check above already ran
        logger.exception("Idle people alerts failed")
    return results


DEADLINE_EMAIL_FOOTER = (
    "Missed deadlines and their approvals. Workspace admins choose which of these are emailed in Workspace settings, "
    "Notifications."
)


@shared_task(bind=True, max_retries=3)
def send_deadline_email(self, receiver_id, subject, text, url, footer=None):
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
            f'<p style="color:#6b7280;font-size:12px">{html.escape(footer or DEADLINE_EMAIL_FOOTER)}</p></div>'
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
def send_deadline_telegram(self, receiver_id, text, url, heading="⏰  <b>Missed deadline</b>"):
    chat_id = connected_chat_id(str(receiver_id))
    if chat_id is None:
        return "not-connected"
    lines = [heading, RULE, html.escape(text)]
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


@shared_task
def send_deadline_reports():
    """Hourly: the evening report of the day's missed deadlines, for workspaces whose day reached the report hour."""
    from plane.utils.deadlines.daily_report import send_due_reports

    results = send_due_reports()
    if results:
        logger.info("Deadline reports: %s", results)
    return results


def _report_lines(items, total):
    """(key, name, who) per listed work item, and how many more there are."""
    rows = []
    for item in items:
        who = "yours" if item.get("mine") else ", ".join(item.get("owners") or []) or "unassigned"
        leads = item.get("team_leads") or []
        if leads:
            who += f" · lead {', '.join(leads)}"
        if item.get("days_late"):
            days = item["days_late"]
            who += f" · {days} day{'s' if days != 1 else ''} late"
        rows.append((item["key"], item["name"], who, item.get("url", "")))
    return rows, max(total - len(items), 0)


def _report_table(rows):
    return "".join(
        '<tr><td style="padding:6px 10px;border-bottom:1px solid #eee;white-space:nowrap">'
        f'<a href="{html.escape(link)}" style="color:#9d2a2f;font-weight:600;text-decoration:none">'
        f"{html.escape(key)}</a></td>"
        f'<td style="padding:6px 10px;border-bottom:1px solid #eee">{html.escape(name)}</td>'
        f'<td style="padding:6px 10px;border-bottom:1px solid #eee;color:#6b7280">{html.escape(who)}</td></tr>'
        for key, name, who, link in rows
    )


@shared_task(bind=True, max_retries=3)
def send_deadline_report_email(self, receiver_id, title, items, total, url, idle=None, overdue=None, overdue_count=0):
    from plane.utils.deadlines.notify import user_email

    email = user_email(receiver_id)
    if not email:
        return "no-email"
    try:
        host, user, password, port, use_tls, use_ssl, sender = get_email_configuration()
        if not host:
            return "no-email-settings"
        rows, more = _report_lines(items, total)
        text_lines = [title]
        if rows:
            text_lines += ["", "Missed today:"] + [f"- {key} {name} ({who}): {link}" for key, name, who, link in rows]
        if more:
            text_lines.append(f"... and {more} more")
        overdue = overdue or []
        late_rows, late_more = _report_lines(overdue, overdue_count or len(overdue))
        if late_rows:
            text_lines += ["", "Overdue:"] + [f"- {key} {name} ({who}): {link}" for key, name, who, link in late_rows]
        if late_more:
            text_lines.append(f"... and {late_more} more")
        idle = idle or []
        if idle:
            text_lines += ["", "Idle (no open work):"] + [f"- {p['name']}: {p.get('url', '')}" for p in idle]
        body = "\n".join(text_lines) + f"\n\nOpen Eaglelion: {url}"
        heading = '<p style="font-weight:600;margin-top:14px">{}</p>'
        more_html = ""
        if rows:
            more_html += heading.format("Missed today")
            more_html += f'<table style="border-collapse:collapse;font-size:13px">{_report_table(rows)}</table>'
        if more:
            more_html += f'<p style="color:#6b7280">… and {more} more</p>'
        if late_rows:
            more_html += heading.format("Overdue")
            more_html += f'<table style="border-collapse:collapse;font-size:13px">{_report_table(late_rows)}</table>'
        if late_more:
            more_html += f'<p style="color:#6b7280">… and {late_more} more</p>'
        if idle:
            people = ", ".join(
                f'<a href="{html.escape(p.get("url", ""))}" style="color:#9d2a2f;text-decoration:none">'
                f"{html.escape(p['name'])}</a>"
                for p in idle
            )
            more_html += f'<p style="font-weight:600;margin-top:14px">Idle (no open work)</p><p>{people}</p>'
        html_body = (
            '<div style="font-family:Arial,sans-serif;font-size:14px;color:#1f2937">'
            f'<p style="font-size:15px;font-weight:600">{html.escape(title)}</p>'
            f"{more_html}"
            f'<p><a href="{html.escape(url)}" style="color:#9d2a2f">Open Eaglelion</a></p>'
            '<p style="color:#6b7280;font-size:12px">Sent each evening with the missed deadlines of the day and '
            "what is still overdue. Workspace admins choose the channels in Workspace settings, Notifications "
            "(Daily missed-deadline report).</p></div>"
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
            subject=title[:200], body=body, from_email=sender, to=[email], connection=connection
        )
        message.attach_alternative(html_body, "text/html")
        message.send()
        return "sent"
    except Exception as error:  # noqa: BLE001 - retried a few times, then logged
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=60 * (self.request.retries + 1), exc=error) from None
        logger.error("Deadline report email to %s not sent: %s", receiver_id, error.__class__.__name__)
        return "failed"


# Telegram messages are limited to 4096 characters: list fewer there
TELEGRAM_REPORT_ITEMS = 20


@shared_task(bind=True, max_retries=3)
def send_deadline_report_telegram(
    self, receiver_id, title, items, total, url, idle=None, overdue=None, overdue_count=0
):
    chat_id = connected_chat_id(str(receiver_id))
    if chat_id is None:
        return "not-connected"
    rows, more = _report_lines(items[:TELEGRAM_REPORT_ITEMS], total)
    lines = ["📋  <b>Deadlines report</b>", RULE, html.escape(title)]
    if rows:
        lines += ["", "⏰  <b>Missed today</b>"]
        lines += [
            f"<b>{html.escape(key)}</b> {html.escape(name[:80])} · <i>{html.escape(who)}</i>"
            for key, name, who, _ in rows
        ]
    if more:
        lines.append(f"… and {more} more")
    overdue = overdue or []
    late_rows, late_more = _report_lines(overdue[:TELEGRAM_REPORT_ITEMS], overdue_count or len(overdue))
    if late_rows:
        lines += ["", "🔴  <b>Overdue</b>"]
        lines += [
            f"<b>{html.escape(key)}</b> {html.escape(name[:80])} · <i>{html.escape(who)}</i>"
            for key, name, who, _ in late_rows
        ]
    if late_more:
        lines.append(f"… and {late_more} more")
    if idle:
        lines += ["", "💤  <b>Idle (no open work)</b>", ", ".join(html.escape(p["name"]) for p in idle[:30])]
    markup = None
    if linkable(url):
        markup = {"inline_keyboard": [[{"text": "Open in Eaglelion  ↗", "url": url}]]}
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
        logger.error("Deadline report Telegram message for %s not delivered: %s", receiver_id, error.kind)
        return "failed"


@shared_task(bind=True, max_retries=3)
def send_idle_people_email(self, receiver_id, title, people, url):
    """A team lead's or director's daily list of their teamspaces' idle people."""
    from plane.utils.deadlines.notify import user_email

    email = user_email(receiver_id)
    if not email:
        return "no-email"
    try:
        host, user, password, port, use_tls, use_ssl, sender = get_email_configuration()
        if not host:
            return "no-email-settings"
        body = (
            "\n".join([title, "", "No open work:"] + [f"- {p['name']}: {p.get('url', '')}" for p in people])
            + f"\n\nOpen Eaglelion: {url}"
        )
        names = "".join(
            f'<li><a href="{html.escape(p.get("url", ""))}" style="color:#9d2a2f;text-decoration:none">'
            f"{html.escape(p['name'])}</a></li>"
            for p in people
        )
        html_body = (
            '<div style="font-family:Arial,sans-serif;font-size:14px;color:#1f2937">'
            f'<p style="font-size:15px;font-weight:600">{html.escape(title)}</p>'
            f"<p>No open work:</p><ul>{names}</ul>"
            f'<p><a href="{html.escape(url)}" style="color:#9d2a2f">Open Eaglelion</a></p>'
            '<p style="color:#6b7280;font-size:12px">Sent each evening to team leads and directors about their '
            "teamspace. Workspace admins choose the channels in Workspace settings, Notifications (Idle people).</p>"
            "</div>"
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
            subject=title[:200], body=body, from_email=sender, to=[email], connection=connection
        )
        message.attach_alternative(html_body, "text/html")
        message.send()
        return "sent"
    except Exception as error:  # noqa: BLE001 - retried a few times, then logged
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=60 * (self.request.retries + 1), exc=error) from None
        logger.error("Idle people email to %s not sent: %s", receiver_id, error.__class__.__name__)
        return "failed"


@shared_task(bind=True, max_retries=3)
def send_idle_people_telegram(self, receiver_id, title, people, url):
    """The idle people alert on Telegram."""
    chat_id = connected_chat_id(str(receiver_id))
    if chat_id is None:
        return "not-connected"
    lines = ["💤  <b>Idle people</b>", RULE, html.escape(title), ""]
    lines += [f"• {html.escape(p['name'])}" for p in people[:TELEGRAM_REPORT_ITEMS]]
    if len(people) > TELEGRAM_REPORT_ITEMS:
        lines.append(f"… and {len(people) - TELEGRAM_REPORT_ITEMS} more")
    markup = None
    if linkable(url):
        markup = {"inline_keyboard": [[{"text": "Open in Eaglelion  ↗", "url": url}]]}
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
        logger.error("Idle people Telegram message for %s not delivered: %s", receiver_id, error.kind)
        return "failed"
