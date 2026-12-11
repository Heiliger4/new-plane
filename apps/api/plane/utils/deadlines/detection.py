"""
The daily check (Celery beat): open delay cases for deadlines missed since deadline approvals were switched on, keep
open cases up to date (approvers, days late, escalation), and cancel the cases of deleted work items.
"""

# Python imports
import logging
from datetime import timedelta

# Django imports
from django.db.models import Case, Count, DateField, Exists, F, IntegerField, OuterRef, Q, Subquery, When
from django.db.models.functions import Coalesce
from django.utils import timezone

# Module imports
from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    Issue,
    IssueAssignee,
    OPEN_CASE_STATUSES,
    User,
    WorkItemDeadline,
    Workspace,
)

from . import cases
from .history import approved_deadline, past_due
from .on_hold import ON_HOLD_KEYS, deadline_after_holds
from .settings import setting_for, today

logger = logging.getLogger("plane.worker")

CLOSED_GROUPS = ("completed", "cancelled")
# completed work items looked at again for a late finish (the check runs daily; a few days covers missed runs)
COMPLETED_LOOKBACK_DAYS = 3
# open longer than this: in the directors' and CTOs' daily summary
STALE_DAYS = 7


def _late(deadline, setting, on_day, issue=None, now=None):
    """
    Whether a deadline counts as missed on `on_day`, and was missed after deadline approvals were switched on: the day
    after its due date, or (with `issue` and `now`) on the day itself once the work item's due time is past.
    """
    if deadline is None:
        return False
    if setting.enabled_at and deadline < timezone.localtime(setting.enabled_at).date():
        return False
    if deadline < on_day:
        return True
    return issue is not None and now is not None and past_due(issue, deadline, now, setting.default_due_time)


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


def _with_approved_deadline(work_items):
    """
    The work items with `approved` (their approved deadline, as approved_deadline works it out, in SQL) and the
    number of their active assignees (`developer_count`) and of those with a case for that deadline already
    (`covered_count`): the checks then only look one by one at the work items that may need a case.
    """
    changes = WorkItemDeadline.objects.filter(issue_id=OuterRef("pk"))
    latest_approved = changes.filter(status=DeadlineChangeStatus.APPROVED).order_by("-created_at").values("target_date")
    first_previous = changes.order_by("created_at").values("previous_date")
    developers = IssueAssignee.objects.filter(
        issue_id=OuterRef("pk"), deleted_at__isnull=True, assignee__is_active=True, assignee__is_bot=False
    )
    # the same, one subquery further in (inside the cases' subquery)
    developer_ids = IssueAssignee.objects.filter(
        issue_id=OuterRef(OuterRef("pk")), deleted_at__isnull=True, assignee__is_active=True, assignee__is_bot=False
    ).values("assignee_id")
    developer_count = developers.values("issue_id").annotate(n=Count("assignee_id", distinct=True)).values("n")
    return work_items.annotate(
        approved=Coalesce(
            Subquery(latest_approved[:1], output_field=DateField()),
            Case(
                When(Exists(changes), then=Subquery(first_previous[:1], output_field=DateField())),
                default=F("target_date"),
                output_field=DateField(),
            ),
        ),
        developer_count=Coalesce(Subquery(developer_count, output_field=IntegerField()), 0),
    ).annotate(
        # a case is opened once per developer and missed date; days on hold only move a deadline later
        covered_count=Coalesce(
            Subquery(
                DelayCase.objects.filter(
                    issue_id=OuterRef("pk"),
                    missed_date__gte=OuterRef("approved"),
                    developer_id__in=developer_ids,
                )
                .values("issue_id")
                .annotate(n=Count("developer_id", distinct=True))
                .values("n"),
                output_field=IntegerField(),
            ),
            0,
        )
    )


def _still_open(work_items):
    return (
        work_items.exclude(state__group__in=CLOSED_GROUPS)
        # on hold: not late while it waits (and the days it waits move its deadline on)
        .exclude(Q(state__system_key__in=ON_HOLD_KEYS) | Q(state__group="on_hold"))
    )


def _needing_a_case(work_items, setting, on_day, now=None):
    """
    The open work items whose approved deadline is today or before (today only once its due time, its own else the
    default, is past, when `now` is given) and with a developer who has no case for it yet.
    """
    due = Q(approved__lt=on_day)
    counted = Q()
    if setting.enabled_at:
        # missed before the workspace's deadlines counted: never a case
        counted = Q(approved__gte=timezone.localtime(setting.enabled_at).date())
    if now is not None:
        from plane.utils.workspace_timezone import workspace_zone

        local_time = now.astimezone(workspace_zone(workspace_id=setting.workspace_id)).time().replace(tzinfo=None)
        own_time = Q(target_date=F("approved"), target_time__isnull=False)
        due |= Q(approved=on_day) & own_time & Q(target_time__lte=local_time)
        if setting.default_due_time and setting.default_due_time <= local_time:
            due |= Q(approved=on_day) & ~own_time
    return (
        _with_approved_deadline(_still_open(work_items))
        .filter(due, counted, developer_count__gt=0, covered_count__lt=F("developer_count"))
        .order_by()
    )


def _open_each(work_items, setting, on_day, now=None):
    opened = 0
    for issue in work_items.iterator(chunk_size=200):
        deadline = deadline_after_holds(issue, approved_deadline(issue))
        if _late(deadline, setting, on_day, issue, now):
            opened += _open_for(issue, deadline, setting)
    return opened


def open_missed(setting, on_day=None, now=None, recent=False):
    """
    Open the cases of one workspace's missed deadlines (the open work items past them, and those finished late).
    With `now`, a work item due today whose due time (its own, else the default) is past counts too. `recent` (the
    every-minute check): only the work items due today or yesterday. Only the work items with a developer still
    without a case are looked at one by one, so a check that finds nothing new is one query. Returns how many opened.
    """
    on_day = on_day or today()
    work_items = Issue.issue_objects.filter(workspace_id=setting.workspace_id).select_related("project", "state")
    if recent:
        window = work_items.filter(target_date__gte=on_day - timedelta(days=1), target_date__lte=on_day)
        return _open_each(_needing_a_case(window, setting, on_day, now or timezone.now()), setting, on_day, now)

    opened = _open_each(_needing_a_case(work_items, setting, on_day, now), setting, on_day, now)

    # finished late: completed after the approved deadline (and its grace)
    since = timezone.now() - timedelta(days=COMPLETED_LOOKBACK_DAYS)
    for issue in work_items.filter(state__group="completed", completed_at__gte=since).iterator(chunk_size=200):
        deadline = deadline_after_holds(issue, approved_deadline(issue))
        finished = timezone.localtime(issue.completed_at).date()
        if _late(deadline, setting, finished):
            opened += _open_for(issue, deadline, setting)
    return opened


def check_workspace(setting, on_day=None):
    """Open, update and escalate the delay cases of one workspace. Returns counts for the log."""
    counts = {"opened": open_missed(setting, on_day), "escalated": 0, "advanced": 0, "cancelled": 0}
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


def hourly_open(now=None, recent=False):
    """
    Every workspace: open the cases of deadlines missed since the last check (a due date passed, or a due time today),
    so they reach Approvals as soon as they are missed. `recent`: the every-minute check, of the work items due today
    or yesterday only; every 6 hours all of them are looked at. Escalation and the summaries stay with the daily check.
    """
    now = now or timezone.now()
    results = {}
    for workspace_id in Workspace.objects.values_list("id", flat=True):
        try:
            from plane.utils.workspace_timezone import workspace_zone

            setting = setting_for(workspace_id)
            # the workspace's own date: its evening can already be the next day on the server, or the other way round
            local_day = now.astimezone(workspace_zone(workspace_id=workspace_id)).date()
            opened = open_missed(setting, local_day, now=now, recent=recent)
            if opened:
                results[str(workspace_id)] = opened
        except Exception:  # noqa: BLE001 - logged, and the next workspace still runs
            logger.exception("Hourly deadline check failed for workspace %s", workspace_id)
    return results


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
