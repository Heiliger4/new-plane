"""
Time a work item spends on hold (Internal On Hold, 3rd Party On Hold, Parked: the "On hold" state group) doesn't
count against its deadline: the deadline moves on by the days it was on hold, the days late of a missed one leave
them out, and nobody is chased about it while it is on hold.

The periods come from the work item's state history (each state change is logged with the states' ids).
"""

# Python imports
from datetime import timedelta

# Django imports
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import DeadlineChangeStatus, IssueActivity, State, WorkItemDeadline
from plane.db.models.state import StateGroup

ON_HOLD_KEYS = ("internal_on_hold", "third_party_on_hold", "parked")
# the deadline moves on at most this often while working out how far (a hold that starts once it has moved, too)
MAX_PASSES = 10


def on_hold_state_ids(project_id):
    """The project's on-hold states: the On hold group, and the built-in on-hold states whatever their group."""
    return set(
        State.all_state_objects.filter(project_id=project_id)
        .filter(Q(group=StateGroup.ON_HOLD.value) | Q(system_key__in=ON_HOLD_KEYS))
        .values_list("id", flat=True)
    )


def is_on_hold(issue):
    """Whether the work item is on hold now."""
    state = getattr(issue, "state", None)
    return bool(state and (state.group == StateGroup.ON_HOLD.value or state.system_key in ON_HOLD_KEYS))


def hold_periods(issue, now=None):
    """[(start, end)] datetimes the work item spent on hold, the last one ending now if it still is."""
    now = now or timezone.now()
    hold_ids = on_hold_state_ids(issue.project_id)
    if not hold_ids:
        return []
    changes = (
        IssueActivity.objects.filter(issue_id=issue.pk, field="state")
        .order_by("created_at")
        .values_list("created_at", "old_identifier", "new_identifier")
    )
    periods = []
    start = None
    seen_change = False
    for created_at, old_id, new_id in changes:
        if not seen_change and old_id in hold_ids:
            # on hold before the first change on record (e.g. created on hold)
            start = issue.created_at
        seen_change = True
        entering = new_id in hold_ids
        if entering and start is None:
            start = created_at
        elif not entering and start is not None:
            periods.append((start, created_at))
            start = None
    if start is None and not seen_change and issue.state_id in hold_ids:
        start = issue.created_at
    if start is not None:
        periods.append((start, now))
    return periods


def hold_days(periods, after, until):
    """How many whole days of the periods fall between the dates `after` and `until`."""
    if after is None or until is None or until <= after:
        return 0
    total = 0
    for start, end in periods:
        first = max(timezone.localtime(start).date(), after)
        last = min(timezone.localtime(end).date(), until)
        total += max(0, (last - first).days)
    return total


def _deadline_set_on(issue):
    """When the deadline in force was set: its latest approval, else when the work item was created."""
    approved = (
        WorkItemDeadline.objects.filter(issue_id=issue.pk, status=DeadlineChangeStatus.APPROVED)
        .order_by("-created_at")
        .values_list("decided_at", "created_at")
        .first()
    )
    moment = (approved[0] or approved[1]) if approved else issue.created_at
    return timezone.localtime(moment).date() if moment else None


def deadline_after_holds(issue, deadline, periods=None):
    """
    The deadline moved on by the days the work item was on hold since it was set (and up to the moved deadline: a
    hold that starts after it is already late only stops the days late from growing).
    """
    if deadline is None:
        return None
    periods = hold_periods(issue) if periods is None else periods
    if not periods:
        return deadline
    set_on = _deadline_set_on(issue)
    moved = deadline
    for _ in range(MAX_PASSES):
        extra = hold_days(periods, set_on, moved + timedelta(days=1))
        next_deadline = deadline + timedelta(days=extra)
        if next_deadline == moved:
            break
        moved = next_deadline
    return moved


def days_late(issue, missed_date, end_date, periods=None):
    """The days from the missed deadline to `end_date`, less the days the work item was on hold in between."""
    if missed_date is None or end_date is None:
        return 0
    periods = hold_periods(issue) if periods is None else periods
    return max(0, (end_date - missed_date).days - hold_days(periods, missed_date, end_date))
