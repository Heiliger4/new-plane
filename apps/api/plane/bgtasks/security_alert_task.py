# Python imports
import logging
from html import escape

# Django imports
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils import timezone

# Third party imports
from celery import shared_task

# Module imports
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.exception_logger import log_exception
from plane.utils.security_alerts import EVENTS


def admin_emails():
    from plane.license.models import InstanceAdmin

    return sorted(
        set(
            InstanceAdmin.objects.filter(user__is_active=True, user__email__isnull=False).values_list(
                "user__email", flat=True
            )
        )
    )


@shared_task
def security_alert_email(event, account, ip, agent, details):
    """Email a security alert (see plane.utils.security_alerts) to the instance admins."""
    try:
        recipients = admin_emails()
        if not recipients:
            return
        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()
        if not EMAIL_HOST:
            return

        title = EVENTS.get(event, event)
        rows = [
            ("Event", title),
            ("Account", account or "-"),
            ("From address", ip or "-"),
            ("Browser", agent or "-"),
            ("Time (UTC)", timezone.now().strftime("%Y-%m-%d %H:%M:%S")),
            *[(str(key).replace("_", " ").capitalize(), str(value)) for key, value in (details or {}).items()],
        ]
        note = "If this wasn't expected, review the account and the workspace activity log in Eaglelion."
        text = "\n".join(f"{label}: {value}" for label, value in rows) + f"\n\n{note}\n"
        html = (
            f"<p><strong>Security alert: {escape(title)}</strong></p><table>"
            + "".join(f"<tr><td>{escape(label)}</td><td>{escape(value)}</td></tr>" for label, value in rows)
            + f"</table><p>{escape(note)}</p>"
        )

        connection = get_connection(
            host=EMAIL_HOST,
            port=int(EMAIL_PORT),
            username=EMAIL_HOST_USER,
            password=EMAIL_HOST_PASSWORD,
            use_tls=EMAIL_USE_TLS == "1",
            use_ssl=EMAIL_USE_SSL == "1",
        )
        message = EmailMultiAlternatives(
            subject=f"[Eaglelion security] {title}",
            body=text,
            from_email=EMAIL_FROM,
            to=recipients,
            connection=connection,
        )
        message.attach_alternative(html, "text/html")
        message.send()
        logging.getLogger("plane.worker").info("Security alert email sent.")
    except Exception as e:
        log_exception(e)
