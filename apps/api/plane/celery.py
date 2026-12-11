# Python imports
import os
import logging

# Third party imports
from celery import Celery
from pythonjsonlogger.json import JsonFormatter
from celery.signals import after_setup_logger, after_setup_task_logger
from celery.schedules import crontab

# Module imports
from plane.settings.redis import redis_instance

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")

ri = redis_instance()

app = Celery("plane")

# Using a string here means the worker will not have to
# pickle the object when using Windows.
app.config_from_object("django.conf:settings", namespace="CELERY")

app.conf.beat_schedule = {
    # Intra day recurring jobs
    "check-every-five-minutes-to-send-email-notifications": {
        "task": "plane.bgtasks.email_notification_task.stack_email_notification",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    # Occurs once every day
    "check-every-day-to-delete-hard-delete": {
        "task": "plane.bgtasks.deletion_task.hard_delete",
        "schedule": crontab(hour=0, minute=0),  # UTC 00:00
    },
    "check-every-day-to-trim-activity-logs": {
        "task": "plane.bgtasks.activity_log_task.trim_activity_logs",
        "schedule": crontab(hour=2, minute=0),  # UTC 02:00
    },
    "check-every-day-to-recalculate-kpi-scores": {
        "task": "plane.bgtasks.kpi_framework_task.scheduled_kpi_calculation",
        "schedule": crontab(hour=0, minute=0),  # UTC 00:00
    },
    "check-every-day-to-archive-and-close": {
        "task": "plane.bgtasks.issue_automation_task.archive_and_close_old_issues",
        "schedule": crontab(hour=1, minute=0),  # UTC 01:00
    },
    "check-every-day-to-delete_exporter_history": {
        "task": "plane.bgtasks.exporter_expired_task.delete_old_s3_link",
        "schedule": crontab(hour=1, minute=30),  # UTC 01:30
    },
    "check-every-day-to-delete-file-asset": {
        "task": "plane.bgtasks.file_asset_task.delete_unuploaded_file_asset",
        "schedule": crontab(hour=2, minute=0),  # UTC 02:00
    },
    "check-every-day-to-delete-api-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_api_logs",
        "schedule": crontab(hour=2, minute=30),  # UTC 02:30
    },
    "check-every-day-to-delete-email-notification-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_email_notification_logs",
        "schedule": crontab(hour=2, minute=45),  # UTC 02:45
    },
    "check-every-day-to-delete-page-versions": {
        "task": "plane.bgtasks.cleanup_task.delete_page_versions",
        "schedule": crontab(hour=3, minute=0),  # UTC 03:00
    },
    "check-every-day-to-delete-issue-description-versions": {
        "task": "plane.bgtasks.cleanup_task.delete_issue_description_versions",
        "schedule": crontab(hour=3, minute=15),  # UTC 03:15
    },
    "check-every-day-to-delete-webhook-logs": {
        "task": "plane.bgtasks.cleanup_task.delete_webhook_logs",
        "schedule": crontab(hour=3, minute=30),  # UTC 03:30
    },
    # missed deadlines: opens delay cases, escalates late steps (only in workspaces that switched it on)
    "check-every-day-for-missed-deadlines": {
        "task": "plane.bgtasks.deadline_task.daily_deadline_check",
        "schedule": crontab(hour=3, minute=5),  # UTC 03:05 (06:05 in Addis Ababa)
    },
    # and every 6 hours: the cases of deadlines missed since (a due date passed, or a due time today), the same day
    "open-missed-deadline-cases-every-6-hours": {
        "task": "plane.bgtasks.deadline_task.hourly_deadline_check",
        "schedule": crontab(minute=7, hour="*/6"),  # every 6 hours at :07 (00:07, 06:07, 12:07, 18:07 UTC)
    },
    # as soon as a due time passes: the work items due today or yesterday, every minute
    "open-due-deadline-cases-every-minute": {
        "task": "plane.bgtasks.deadline_task.minute_deadline_check",
        "schedule": crontab(),
    },
    # the evening report of the day's missed deadlines: hourly, each workspace's goes out once from 18:00 its time
    "send-the-evening-missed-deadline-reports": {
        "task": "plane.bgtasks.deadline_task.send_deadline_reports",
        "schedule": crontab(minute=2),  # every hour at :02
    },
    # a module's status follows its work items (saves keep it current; this catches bulk changes)
    "sync-module-statuses-every-hour": {
        "task": "plane.bgtasks.module_status_task.sync_module_statuses",
        "schedule": crontab(minute=12),  # every hour at :12
    },
    # project plans: the stored status the AI and the portfolio read, and the weekly status updates
    "refresh-project-plan-status": {
        "task": "plane.bgtasks.project_plan_task.refresh_plan_status",
        "schedule": crontab(minute="*/10"),
    },
    "draft-and-save-weekly-plan-updates": {
        "task": "plane.bgtasks.project_plan_task.weekly_plan_updates",
        "schedule": crontab(minute=5),  # every hour at :05
    },
    "check-every-day-to-delete-exporter-history": {
        "task": "plane.bgtasks.exporter_expired_task.delete_old_s3_link",
        "schedule": crontab(hour=3, minute=45),  # UTC 03:45
    },
}


# Setup logging
@after_setup_logger.connect
def setup_loggers(logger, *args, **kwargs):
    formatter = JsonFormatter('"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s')
    handler = logging.StreamHandler()
    handler.setFormatter(fmt=formatter)
    logger.addHandler(handler)


@after_setup_task_logger.connect
def setup_task_loggers(logger, *args, **kwargs):
    formatter = JsonFormatter('"%(levelname)s %(asctime)s %(module)s %(name)s %(message)s')
    handler = logging.StreamHandler()
    handler.setFormatter(fmt=formatter)
    logger.addHandler(handler)


# Load task modules from all registered Django app configs.
app.autodiscover_tasks()

app.conf.beat_scheduler = "django_celery_beat.schedulers.DatabaseScheduler"
