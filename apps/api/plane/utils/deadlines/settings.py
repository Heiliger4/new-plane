"""A workspace's deadline approvals setting. Deadline approvals are always on; admins only set each step's time."""

# Python imports
from datetime import date, timedelta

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


def _as_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def days_off_ranges(days_off):
    """The saved days off as (first, last) date pairs; a broken entry is left out."""
    ranges = []
    for entry in days_off or []:
        first = _as_date(entry.get("from")) if isinstance(entry, dict) else None
        last = _as_date(entry.get("to") or entry.get("from")) if isinstance(entry, dict) else None
        if first and last and first <= last:
            ranges.append((first, last))
    return ranges


def is_working_day(day, days_off=None):
    """Monday to Friday, and not one of the workspace's days off."""
    if day.weekday() >= 5:
        return False
    return not any(first <= day <= last for first, last in days_off_ranges(days_off))


# a guard: a long enough run of days off can't make the count go on for ever
MAX_DAYS_LOOKED_AT = 3650


def add_working_days(start, days, days_off=None):
    """
    `start` (a datetime) moved forward by `days` working days (Monday to Friday, skipping the workspace's days off),
    same time of day.
    """
    ranges = days_off_ranges(days_off)
    moment = start
    added = 0
    looked = 0
    while added < days and looked < MAX_DAYS_LOOKED_AT:
        moment += timedelta(days=1)
        looked += 1
        day = moment.date()
        if day.weekday() < 5 and not any(first <= day <= last for first, last in ranges):
            added += 1
    return moment


def today():
    return timezone.localdate()
