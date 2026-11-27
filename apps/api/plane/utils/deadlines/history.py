"""
A work item's approved deadline and the history of its due date. Every due date change is recorded. A change by
someone who approves deadlines in that project (see roles.deadline_approver_ids) is approved at once; anyone else's
goes through as usual but waits for approval, and missed deadlines are measured against the last approved date. The
due date a work item had before the first recorded change counts as approved.
"""

# Python imports
from datetime import date

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.db.models import DeadlineChangeStatus, Issue, User, WorkItemDeadline

from . import roles
from .settings import is_enabled


def _as_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def identifier_of(issue):
    identifier = getattr(issue.project, "identifier", "") if issue.project_id else ""
    return f"{identifier}-{issue.sequence_id}" if identifier else str(issue.sequence_id)


def approved_deadline(issue):
    """
    The deadline a missed date is measured against: the latest approved change, else the due date before the first
    change waiting for approval, else the work item's due date.
    """
    changes = list(
        WorkItemDeadline.objects.filter(issue_id=issue.pk)
        .order_by("-created_at")
        .values("status", "target_date", "previous_date")
    )
    for change in changes:
        if change["status"] == DeadlineChangeStatus.APPROVED:
            return change["target_date"]
    if changes:
        return changes[-1]["previous_date"]
    return issue.target_date


def record_deadline_change(issue_id, actor_id, old_value, new_value):
    """Record a due date change (called from the work item's activity log, whatever path changed it)."""
    old, new = _as_date(old_value), _as_date(new_value)
    if old == new:
        return None
    issue = Issue.all_objects.select_related("project").filter(pk=issue_id).first()
    if issue is None:
        return None
    actor = User.objects.filter(pk=actor_id).first() if actor_id else None
    approves = actor is None or roles.can_approve_deadlines(issue.workspace_id, issue.project_id, actor.pk)
    # with deadline approvals off, nothing waits for approval: every change is the approved deadline
    approved = approves or not is_enabled(issue.workspace_id)
    now = timezone.now()
    with transaction.atomic():
        # an undecided earlier change is replaced by this one
        WorkItemDeadline.objects.filter(issue_id=issue.pk, status=DeadlineChangeStatus.PENDING).update(
            status=DeadlineChangeStatus.SUPERSEDED, decided_at=now
        )
        change = WorkItemDeadline.objects.create(
            workspace_id=issue.workspace_id,
            project_id=issue.project_id,
            issue=issue,
            issue_identifier=identifier_of(issue),
            issue_name=issue.name[:512],
            target_date=new,
            previous_date=old,
            requested_by=actor,
            status=DeadlineChangeStatus.APPROVED if approved else DeadlineChangeStatus.PENDING,
            decided_by=actor if approves else None,
            decided_at=now if approved else None,
            comment="Deadline approvals were off" if approved and not approves else "",
        )
    if change.status == DeadlineChangeStatus.PENDING:
        from .notify import deadline_change_requested

        transaction.on_commit(lambda: deadline_change_requested(change))
    return change


def decide_deadline_change(change, user, approve, comment):
    """An approver approves or rejects a due date change that waits for approval. Returns an error message or None."""
    if change.status != DeadlineChangeStatus.PENDING:
        return "This due date change was already decided."
    if not roles.can_approve_deadlines(change.workspace_id, change.project_id, user.pk):
        return "Only the project's leads, directors, CTOs and admins approve due dates."
    if not (comment or "").strip():
        return "A comment is required."
    change.status = DeadlineChangeStatus.APPROVED if approve else DeadlineChangeStatus.REJECTED
    change.decided_by = user
    change.decided_at = timezone.now()
    change.comment = comment.strip()
    change.save(update_fields=["status", "decided_by", "decided_at", "comment", "updated_at"])
    from .notify import deadline_change_decided

    deadline_change_decided(change)
    return None


def serialize_change(change):
    return {
        "id": str(change.id),
        "issue_id": str(change.issue_id) if change.issue_id else None,
        "project_id": str(change.project_id) if change.project_id else None,
        "issue_identifier": change.issue_identifier,
        "issue_name": change.issue_name,
        "target_date": change.target_date,
        "previous_date": change.previous_date,
        "requested_by": str(change.requested_by_id) if change.requested_by_id else None,
        "requested_by_name": roles.display_name(change.requested_by),
        "reason": change.reason,
        "status": change.status,
        "decided_by": str(change.decided_by_id) if change.decided_by_id else None,
        "decided_by_name": roles.display_name(change.decided_by),
        "decided_at": change.decided_at,
        "comment": change.comment,
        "created_at": change.created_at,
    }
