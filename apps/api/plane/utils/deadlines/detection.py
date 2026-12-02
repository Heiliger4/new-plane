"""
The daily check (Celery beat): open delay cases for deadlines missed since deadline approvals were switched on, keep
open cases up to date (approvers, days late, escalation), and cancel the cases of deleted work items.
"""

# Python imports
import logging
from datetime import timedelta

# Django imports
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    Issue,
    OPEN_CASE_STATUSES,
    User,
    WorkItemDeadline,
    Workspace,
)

from . import cases
from .history import approved_deadline
from .on_hold import ON_HOLD_KEYS, deadline_after_holds
from .settings import setting_for, today

logger = logging.getLogger("plane.worker")

CLOSED_GROUPS = ("completed", "cancelled")
# completed work items looked at again for a late finish (the check runs daily; a few days covers missed runs)
COMPLETED_LOOKBACK_DAYS = 3
# open longer than this: in the directors' and CTOs' daily summary
STALE_DAYS = 7


def _late(deadline, setting, on_day):
    """Whether a deadline counts as missed on `on_day`, and was missed after deadline approvals were switched on."""
    if deadline is None:
        return False
    if setting.enabled_at and deadline < timezone.localtime(setting.enabled_at).date():
        return False
    # overdue the day after its due date
    return deadline < on_day


def _assignees(issue):
    return list(
        User.objects.filter(
            issue_assignee__issue=issue, issue_assignee__deleted_at__isnull=True, is_active=True, is_bot=False
        ).distinct()
    )


def _open_for(issue, deadline, setting):
    opened = 0
    for developer in _assignees(issue):
        _, created = cases.open_case(issue, developer, deadline, setting)
        opened += int(created)
    return opened


def check_workspace(setting, on_day=None):
    """Open, update and escalate the delay cases of one workspace. Returns counts for the log."""
    on_day = on_day or today()
    cutoff = on_day
    counts = {"opened": 0, "escalated": 0, "advanced": 0, "cancelled": 0}
    work_items = Issue.issue_objects.filter(workspace_id=setting.workspace_id).select_related("project", "state")

    # open work items: past their due date, or with a due date change still waiting for approval
    pending_ids = WorkItemDeadline.objects.filter(
        workspace_id=setting.workspace_id, status=DeadlineChangeStatus.PENDING
    ).values("issue_id")
    open_items = (
        work_items.exclude(state__group__in=CLOSED_GROUPS)
        # on hold: not late while it waits (and the days it waits move its deadline on)
        .exclude(Q(state__system_key__in=ON_HOLD_KEYS) | Q(state__group="on_hold"))
        .filter(Q(target_date__lt=cutoff) | Q(id__in=pending_ids) | Q(deadline_changes__isnull=False))
        .distinct()
    )
    for issue in open_items.iterator(chunk_size=200):
        deadline = deadline_after_holds(issue, approved_deadline(issue))
        if _late(deadline, setting, on_day):
            counts["opened"] += _open_for(issue, deadline, setting)

    # finished late: completed after the approved deadline (and its grace)
    since = timezone.now() - timedelta(days=COMPLETED_LOOKBACK_DAYS)
    for issue in work_items.filter(state__group="completed", completed_at__gte=since).iterator(chunk_size=200):
        deadline = deadline_after_holds(issue, approved_deadline(issue))
        finished = timezone.localtime(issue.completed_at).date()
        if _late(deadline, setting, finished):
            counts["opened"] += _open_for(issue, deadline, setting)

    now = timezone.now()
    for case in DelayCase.objects.filter(
        workspace_id=setting.workspace_id, status__in=OPEN_CASE_STATUSES
    ).select_related("issue", "project"):
        reason = gone_reason(case)
        if reason:
            cases.cancel(case, reason)
            counts["cancelled"] += 1
            continue
        result = cases.refresh(case, now=now, setting=setting)
        if result:
            counts[result] += 1

    # directors and CTOs: one summary of the cases unresolved for over a week
    stale = list(
        DelayCase.objects.filter(
            workspace_id=setting.workspace_id,
            status__in=OPEN_CASE_STATUSES,
            created_at__lt=now - timedelta(days=STALE_DAYS),
        )
    )
    if stale:
        from .notify import daily_summary

        daily_summary(setting.workspace, stale)
    return counts


def gone_reason(case):
    """Why an open case can't go on (its work item or project is gone), or None."""
    if case.issue_id is None or case.issue.deleted_at is not None:
        return "The work item was deleted"
    if case.project_id is None or case.project.deleted_at is not None:
        return "The project was deleted"
    if case.project.archived_at is not None:
        return "The project was archived"
    return None


def daily_check(on_day=None):
    """Every workspace (deadline approvals are always on); one workspace's error never stops the others."""
    results = {}
    for workspace_id in Workspace.objects.values_list("id", flat=True):
        try:
            setting = setting_for(workspace_id)
            results[str(workspace_id)] = check_workspace(setting, on_day=on_day)
        except Exception:  # noqa: BLE001 - logged, and the next workspace still runs
            logger.exception("Deadline check failed for workspace %s", workspace_id)
    return results
