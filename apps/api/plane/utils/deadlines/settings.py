"""A workspace's deadline approvals setting. Deadline approvals are always on; admins only set each step's time."""

# Python imports
from datetime import timedelta

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import WorkspaceDeadlineSetting


def setting_for(workspace_id):
    """
    The workspace's setting, made the first time it is needed. Deadline approvals count from then (`enabled_at`): a
    deadline missed before a workspace had them never opens a case.
    """
    setting, _ = WorkspaceDeadlineSetting.objects.get_or_create(
        workspace_id=workspace_id, defaults={"enabled": True, "enabled_at": timezone.now()}
    )
    if not setting.enabled or setting.enabled_at is None:
        # saved while they could still be switched off: on from now
        setting.enabled, setting.enabled_at = True, timezone.now()
        setting.save(update_fields=["enabled", "enabled_at", "updated_at"])
    return setting


def is_working_day(day):
    return day.weekday() < 5


def add_working_days(start, days):
    """`start` (a datetime) moved forward by `days` working days (Monday to Friday), same time of day."""
    moment = start
    added = 0
    while added < days:
        moment += timedelta(days=1)
        if is_working_day(moment.date()):
            added += 1
    return moment


def today():
    return timezone.localdate()
