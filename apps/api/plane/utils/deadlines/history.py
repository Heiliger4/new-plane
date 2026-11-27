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


def current_lock(issue_id):
    """The latest due date set (with its rank and who set it), or None: lower ranks can't change it."""
    return (
        WorkItemDeadline.objects.filter(issue_id=issue_id, status=DeadlineChangeStatus.APPROVED)
        .select_related("decided_by", "requested_by")
        .order_by("-created_at")
        .first()
    )


def deadline_edit_denied(user, issue):
    """
    Why `user` can't change this work item's due date, or None. While deadline approvals are on, a due date set by
    someone of a higher rank (e.g. a director, through an approved delay case) can only be changed by that rank or
    above; anyone else asks for a new date in Approvals.
    """
    if not is_enabled(issue.workspace_id):
        return None
    lock = current_lock(issue.pk)
    if lock is None or lock.level == roles.LEVEL_MEMBER:
        return None
    if roles.level_of(issue.workspace_id, issue.project_id, user.pk) >= lock.level:
        return None
    who = roles.display_name(lock.decided_by or lock.requested_by)
    return (
        f"This due date was set by {who or roles.LEVEL_LABELS[lock.level]} "
        f"({roles.LEVEL_LABELS[lock.level]}); ask for a new date in Approvals."
    )


def record_deadline_change(issue_id, actor_id, old_value, new_value):
    """
    Record a due date change (called from the work item's activity log, whatever path changed it), with the rank of
    whoever made it: that rank protects it from lower ones.
    """
    old, new = _as_date(old_value), _as_date(new_value)
    if old == new:
        return None
    issue = Issue.all_objects.select_related("project").filter(pk=issue_id).first()
    if issue is None:
        return None
    actor = User.objects.filter(pk=actor_id).first() if actor_id else None
    level = roles.level_of(issue.workspace_id, issue.project_id, actor.pk) if actor else roles.LEVEL_ADMIN
    now = timezone.now()
    with transaction.atomic():
        # anything still waiting from the old flow is replaced by this change
        WorkItemDeadline.objects.filter(issue_id=issue.pk, status=DeadlineChangeStatus.PENDING).update(
            status=DeadlineChangeStatus.SUPERSEDED, decided_at=now
        )
        return WorkItemDeadline.objects.create(
            workspace_id=issue.workspace_id,
            project_id=issue.project_id,
            issue=issue,
            issue_identifier=identifier_of(issue),
            issue_name=issue.name[:512],
            target_date=new,
            previous_date=old,
            requested_by=actor,
            status=DeadlineChangeStatus.APPROVED,
            decided_by=actor,
            decided_at=now,
            level=level,
        )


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
        "level": change.level,
        "created_at": change.created_at,
    }
