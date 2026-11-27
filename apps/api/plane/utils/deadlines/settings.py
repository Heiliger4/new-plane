"""A workspace's deadline approvals setting (off by default)."""

# Python imports
from datetime import timedelta

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import WorkspaceDeadlineSetting


def setting_for(workspace_id):
    """The workspace's setting, or an unsaved one with the defaults (off) when an admin never saved it."""
    setting = WorkspaceDeadlineSetting.objects.filter(workspace_id=workspace_id).first()
    return setting or WorkspaceDeadlineSetting(workspace_id=workspace_id)


def is_enabled(workspace_id):
    return WorkspaceDeadlineSetting.objects.filter(workspace_id=workspace_id, enabled=True).exists()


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
