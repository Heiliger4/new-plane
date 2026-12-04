"""Automatic work item timer driven by the project's start/stop states."""

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import IssueTimeTracking, IssueTimeTrackingLog, StateTimerConfig
from plane.db.models.state import StateGroup

FALLBACK_START_GROUPS = {StateGroup.STARTED.value}
FALLBACK_STOP_GROUPS = {StateGroup.ON_HOLD.value, StateGroup.COMPLETED.value, StateGroup.CANCELLED.value}


def get_timer_state_ids(project_id):
    """(start_state_id, stop_state_id) configured for the project; either may be None."""
    start_id = stop_id = None
    for state_id, is_start, is_stop in StateTimerConfig.objects.filter(project_id=project_id).values_list(
        "state_id", "is_timer_start", "is_timer_stop"
    ):
        if is_start:
            start_id = state_id
        if is_stop:
            stop_id = state_id
    return start_id, stop_id


def resolve_timer_action(state):
    """
    Return "start", "stop" or None for a work item entering `state`.
    A configured flag wins; without one the project falls back to the state group
    (Started starts the timer, On Hold/Completed/Cancelled stop it).
    """
    if state is None:
        return None
    start_id, stop_id = get_timer_state_ids(state.project_id)

    is_start = state.id == start_id if start_id else state.group in FALLBACK_START_GROUPS
    is_stop = state.id == stop_id if stop_id else state.group in FALLBACK_STOP_GROUPS
    # time on hold is never tracked, whichever state the project stops the timer on
    if state.group == StateGroup.ON_HOLD.value:
        is_stop = True

    if is_stop:
        return "stop"
    if is_start:
        return "start"
    return None


def apply_state_timer(issue, now=None):
    """Start or stop the issue's timer for its current state. Returns the tracking row, if any."""
    action = resolve_timer_action(issue.state)
    if action is None:
        return None

    now = now or timezone.now()
    with transaction.atomic():
        if action == "start":
            tracking, _ = IssueTimeTracking.objects.select_for_update().get_or_create(
                issue_id=issue.id, defaults={"project_id": issue.project_id, "workspace_id": issue.workspace_id}
            )
            if tracking.is_timer_running:
                return tracking
            tracking.auto_start_time = now
            tracking.auto_stop_time = None
            tracking.is_timer_running = True
            tracking.save(update_fields=["auto_start_time", "auto_stop_time", "is_timer_running", "updated_at"])
            IssueTimeTrackingLog.objects.create(
                tracking=tracking,
                issue_id=issue.id,
                project_id=issue.project_id,
                workspace_id=issue.workspace_id,
                event=IssueTimeTrackingLog.Event.TIMER_STARTED,
                state_id=issue.state_id,
                old_value=tracking.automatic_duration_seconds,
                occurred_at=now,
            )
            return tracking

        tracking = IssueTimeTracking.objects.select_for_update().filter(issue_id=issue.id).first()
        if tracking is None or not tracking.is_timer_running:
            return tracking
        previous = tracking.automatic_duration_seconds
        elapsed = max(0, int((now - tracking.auto_start_time).total_seconds())) if tracking.auto_start_time else 0
        tracking.automatic_duration_seconds = previous + elapsed
        tracking.auto_stop_time = now
        tracking.is_timer_running = False
        tracking.save(
            update_fields=["automatic_duration_seconds", "auto_stop_time", "is_timer_running", "updated_at"]
        )
        IssueTimeTrackingLog.objects.create(
            tracking=tracking,
            issue_id=issue.id,
            project_id=issue.project_id,
            workspace_id=issue.workspace_id,
            event=IssueTimeTrackingLog.Event.TIMER_STOPPED,
            state_id=issue.state_id,
            old_value=previous,
            new_value=tracking.automatic_duration_seconds,
            occurred_at=now,
        )
        return tracking
