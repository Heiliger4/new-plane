"""
Project plans in the background (Celery beat): the stored plan status the AI assistant and the portfolio read, the
Thursday reminder to write the week's status update, and saving the drafts nobody published by Friday evening.
"""

# Python imports
import html
import logging

# Third party imports
from celery import shared_task

# Django imports
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils import timezone

# Module imports
from plane.license.utils.instance_value import get_email_configuration

logger = logging.getLogger("plane.worker")

# Thursday 09:00 the PM is reminded; Friday 18:00 the drafts left are saved as they are (company time)
REMINDER_DAY, REMINDER_HOUR = 3, 9
AUTO_PUBLISH_DAY, AUTO_PUBLISH_HOUR = 4, 18


@shared_task
def refresh_plan_status():
    """Recompute the `project_plan_status` table (at most one refresh at a time; a busy one is skipped)."""
    from plane.utils.project_plan.plan import refresh_status_view

    if not cache.add("plan-status-refresh", 1, timeout=120):
        return "busy"
    try:
        refresh_status_view()
        return "refreshed"
    finally:
        cache.delete("plan-status-refresh")


def _plans():
    from plane.db.models import ProjectPlan

    return ProjectPlan.objects.filter(
        project__plan_view=True, project__archived_at__isnull=True, project__deleted_at__isnull=True
    ).select_related("project", "project__workspace")


@shared_task
def weekly_plan_updates():
    """Hourly: on Thursday morning draft each plan's update and remind its PM; on Friday evening save the rest."""
    from plane.db.models import PlanStatusUpdate
    from plane.utils.project_plan.plan import ADDIS_ABABA, draft_for_week, publish, week_start

    now = timezone.localtime(timezone=ADDIS_ABABA)
    day, hour = now.weekday(), now.hour
    counts = {"reminded": 0, "saved": 0}
    week = week_start(now.date())
    for plan in _plans():
        if (day, hour) >= (REMINDER_DAY, REMINDER_HOUR):
            update = draft_for_week(plan, week)
            manager_ids = list(plan.project.project_managers.values_list("id", flat=True))
            if update.status == PlanStatusUpdate.Status.DRAFT and manager_ids and not update.data.get("reminded"):
                update.data["reminded"] = True
                update.save(update_fields=["data", "updated_at"])
                for manager_id in manager_ids:
                    send_plan_reminder.delay(str(manager_id), plan.project.name, plan_url(plan))
                counts["reminded"] += 1
            if (day, hour) >= (AUTO_PUBLISH_DAY, AUTO_PUBLISH_HOUR) and update.status == PlanStatusUpdate.Status.DRAFT:
                publish(update, auto=True)
                counts["saved"] += 1
    logger.info("Plan updates: %s", counts)
    return counts


def plan_url(plan):
    from plane.utils.telegram.messages import app_url

    return app_url(f"{plan.project.workspace.slug}/projects/{plan.project_id}/plan/updates")


@shared_task(bind=True, max_retries=3)
def send_plan_reminder(self, receiver_id, project_name, url):
    from plane.db.models import User

    email = User.objects.filter(pk=receiver_id, is_active=True).values_list("email", flat=True).first()
    if not email:
        return "no-email"
    text = f"This week's status update for {project_name} is drafted and waits for you to check and publish."
    try:
        host, user, password, port, use_tls, use_ssl, sender = get_email_configuration()
        if not host:
            return "no-email-settings"
        connection = get_connection(
            host=host,
            port=int(port),
            username=user,
            password=password,
            use_tls=use_tls == "1",
            use_ssl=use_ssl == "1",
        )
        message = EmailMultiAlternatives(
            subject=f"{project_name}: weekly status update",
            body=f"{text}\n\nOpen it in Eaglelion: {url}",
            from_email=sender,
            to=[email],
            connection=connection,
        )
        message.attach_alternative(
            '<div style="font-family:Arial,sans-serif;font-size:14px;color:#1f2937">'
            f"<p>{html.escape(text)}</p>"
            f'<p><a href="{html.escape(url)}" style="color:#9d2a2f">Open the status update</a></p>'
            '<p style="color:#6b7280;font-size:12px">Not published by Friday evening, it is saved as drafted.</p>'
            "</div>",
            "text/html",
        )
        message.send()
        return "sent"
    except Exception as error:  # noqa: BLE001 - retried a few times, then logged
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=60 * (self.request.retries + 1), exc=error) from None
        logger.error("Plan reminder to %s not sent: %s", receiver_id, error.__class__.__name__)
        return "failed"
