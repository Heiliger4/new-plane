"""
A work item can't be marked Done while work under it is still open: a parent may be put in a Done (completed) state
only once all its sub-work items, at every level, are completed or cancelled (cancelled work counts as finished).
After that, its sub-work items stay free to change: reopening one, or adding an open one, leaves the parent Done, and
the lists show its progress ("1/2") next to it.
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import Issue, State
from plane.db.models.state import StateGroup

FINISHED_GROUPS = (StateGroup.COMPLETED.value, StateGroup.CANCELLED.value)
# the open sub-work items named in a refusal
NAMED = 3


def open_sub_items(issue_id):
    """The open sub-work items under a work item, at every level, as identifiers (e.g. "FASTTAXI-32")."""
    found, seen, frontier = [], {str(issue_id)}, [issue_id]
    while frontier:
        children = Issue.issue_objects.filter(parent_id__in=frontier).values(
            "id", "state__group", "project__identifier", "sequence_id"
        )
        frontier = []
        for row in children:
            if str(row["id"]) in seen:
                continue
            seen.add(str(row["id"]))
            frontier.append(row["id"])
            if row["state__group"] not in FINISHED_GROUPS:
                found.append(f"{row['project__identifier']}-{row['sequence_id']}")
    return sorted(found)


def open_sub_items_message(label, open_items):
    count = len(open_items)
    named = ", ".join(open_items[:NAMED]) + (f" and {count - NAMED} more" if count > NAMED else "")
    items = "sub-work item is" if count == 1 else "sub-work items are"
    them = "it" if count == 1 else "them"
    return f"{label} can't be marked done yet: {count} {items} still open ({named}). Finish or cancel {them} first."


def completion_update_denied(issue, data):
    """
    The refusal for marking a work item Done while work under it is open, or None. `data` is the update, with the new
    state as `state_id` (the app) or `state` (the public API).
    """
    state_key = next((key for key in ("state_id", "state") if key in (data or {})), None)
    if state_key is None:
        return None
    old_group = issue.state.group if issue.state_id else None
    new_group = State.objects.filter(pk=data.get(state_key)).values_list("group", flat=True).first()
    if new_group != StateGroup.COMPLETED.value or old_group == StateGroup.COMPLETED.value:
        return None
    open_items = open_sub_items(issue.id)
    if not open_items:
        return None
    return Response(
        {"error": open_sub_items_message(f"{issue.project.identifier}-{issue.sequence_id}", open_items)},
        status=status.HTTP_400_BAD_REQUEST,
    )
