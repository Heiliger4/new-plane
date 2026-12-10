"""
A work item can't be marked Done while work under it is still open: a parent may be put in a Done (completed) state
only once all its sub-work items, at every level, are completed or cancelled (cancelled work counts as finished).
After that, its sub-work items stay free to change: reopening one, or adding an open one, leaves the parent Done, and
the lists show its progress ("1/2") next to it. The other way round, finishing the last open sub-work item moves the
parent to Done by itself (when at least one of them is done, not all cancelled), and so on up the tree.
"""

# Python imports
import json

# Django imports
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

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


def complete_finished_parents(issue, actor_id, origin=None):
    """
    After `issue` was finished: each work item above it whose work is now all finished, with at least one sub-work
    item done (not all cancelled), moves to its project's first Done state, recorded in its activity like any state
    change. Returns the ids of the work items moved.
    """
    # imported here: serializers and tasks import the models this module is imported next to
    from plane.app.serializers import IssueSerializer
    from plane.bgtasks.issue_activities_task import issue_activity

    moved, seen, parent_id = [], set(), issue.parent_id
    while parent_id and str(parent_id) not in seen:
        seen.add(str(parent_id))
        parent = Issue.issue_objects.select_related("state").filter(pk=parent_id).first()
        if parent is None or (parent.state_id and parent.state.group in FINISHED_GROUPS):
            break
        groups = list(Issue.issue_objects.filter(parent_id=parent.id).values_list("state__group", flat=True))
        if StateGroup.COMPLETED.value not in groups or open_sub_items(parent.id):
            break
        done_state = (
            State.objects.filter(project_id=parent.project_id, group=StateGroup.COMPLETED.value)
            .order_by("sequence")
            .first()
        )
        if done_state is None:
            break
        # a late parent waiting for its delay to be decided stays open
        from plane.utils.deadlines.history import completion_denied

        if completion_denied(parent, done_state.id):
            break
        current_instance = json.dumps(IssueSerializer(parent).data, cls=DjangoJSONEncoder)
        parent.state = done_state
        parent.save(update_fields=["state", "updated_at"])
        issue_activity.delay(
            type="issue.activity.updated",
            requested_data=json.dumps({"state_id": str(done_state.id)}),
            actor_id=str(actor_id),
            issue_id=str(parent.id),
            project_id=str(parent.project_id),
            current_instance=current_instance,
            epoch=int(timezone.now().timestamp()),
            notification=True,
            origin=origin,
        )
        moved.append(str(parent.id))
        parent_id = parent.parent_id
    return moved
