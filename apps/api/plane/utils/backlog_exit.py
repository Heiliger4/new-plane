"""
A work item leaves Backlog only once it is planned: it needs a start date, a due date and at least one assignee
before it moves to any other state (Todo, In Progress, On Hold, Done...). Cancelling needs none of them. Values sent
in the same update count, so the item can be planned and moved in one go (the app asks for whatever is missing).
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import IssueAssignee, State, StateGroup

# where a work item may go from Backlog without being planned
UNPLANNED_GROUPS = (StateGroup.BACKLOG.value, StateGroup.CANCELLED.value, StateGroup.TRIAGE.value)
# what is missing, in the order the app asks for it
FIELD_LABELS = {"start_date": "a start date", "target_date": "a due date", "assignees": "an assignee"}
ERROR_CODE = "backlog_exit_incomplete"


def _new_state_group(data):
    """The group of the state the update moves the item to (`state_id` from the app, `state` from the public API)."""
    state_key = next((key for key in ("state_id", "state") if key in (data or {})), None)
    if state_key is None or not data.get(state_key):
        return None
    return State.objects.filter(pk=data.get(state_key)).values_list("group", flat=True).first()


def _has_assignee(issue, data):
    for key in ("assignee_ids", "assignees"):
        if key in (data or {}):
            return bool([value for value in (data.get(key) or []) if value])
    return IssueAssignee.objects.filter(issue_id=issue.id, deleted_at__isnull=True).exists()


def missing_for_backlog_exit(issue, data):
    """What the item still lacks to leave Backlog with this update (empty when it may, or doesn't leave Backlog)."""
    old_group = issue.state.group if issue.state_id else None
    if old_group != StateGroup.BACKLOG.value:
        return []
    new_group = _new_state_group(data)
    if new_group is None or new_group in UNPLANNED_GROUPS:
        return []
    data = data or {}
    start = data.get("start_date") if "start_date" in data else issue.start_date
    due = data.get("target_date") if "target_date" in data else issue.target_date
    missing = []
    if not start:
        missing.append("start_date")
    if not due:
        missing.append("target_date")
    if not _has_assignee(issue, data):
        missing.append("assignees")
    return missing


def backlog_exit_denied(issue, data):
    """The refusal for moving an unplanned work item out of Backlog, or None."""
    missing = missing_for_backlog_exit(issue, data)
    if not missing:
        return None
    labels = [FIELD_LABELS[field] for field in missing]
    needs = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + f" and {labels[-1]}"
    key = f"{issue.project.identifier}-{issue.sequence_id}"
    return Response(
        {
            "error": f"{key} needs {needs} before it leaves Backlog.",
            "code": ERROR_CODE,
            "missing": missing,
        },
        status=status.HTTP_400_BAD_REQUEST,
    )
