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


def default_due_time(workspace_id):
    """The time of day a due date without a due time is due at, in the workspace."""
    from plane.db.models import WorkspaceDeadlineSetting
    from plane.db.models.deadline import DEFAULT_DUE_TIME

    saved = (
        WorkspaceDeadlineSetting.objects.filter(workspace_id=workspace_id)
        .values_list("default_due_time", flat=True)
        .first()
    )
    return saved or DEFAULT_DUE_TIME


def due_time_of(issue, deadline, default_time=None):
    """
    The time of day `deadline` is due at: the work item's own due time when the deadline is its due date, else the
    workspace's default due time.
    """
    own = getattr(issue, "target_time", None)
    if own is not None and _as_date(issue.target_date) == deadline:
        return own
    return default_time or default_due_time(issue.workspace_id)


def past_due(issue, deadline, now=None, default_time=None):
    """
    Whether `deadline` (a work item's due date, maybe moved on by days on hold) has passed, in the workspace's
    timezone: the day after it, or on the day itself once its due time is past (the work item's own, else the
    workspace's default due time).
    """
    from plane.utils.workspace_timezone import workspace_zone

    if deadline is None:
        return False
    local = (now or timezone.now()).astimezone(workspace_zone(workspace_id=issue.workspace_id))
    if deadline < local.date():
        return True
    return deadline == local.date() and local.time().replace(tzinfo=None) >= due_time_of(issue, deadline, default_time)


def overdue(issue, today=None, now=None):
    """
    Whether the work item's due date has passed: the date moved on by its days on hold (time on hold already moves
    the deadline), and on its due date once its due time is past. A work item on hold now is not overdue. With
    `today` (a report for a past day) only the date counts.
    """
    from .on_hold import deadline_after_holds, is_on_hold

    if issue.target_date is None or is_on_hold(issue):
        return False
    deadline = deadline_after_holds(issue, _as_date(issue.target_date))
    if today is not None:
        return deadline < today
    return past_due(issue, deadline, now)


def deadline_edit_denied(user, issue):
    """
    Why `user` can't change this work item's due date, or None.
    - A due date set by someone of a higher rank (e.g. a director, through an approved delay case) can only be
      changed by that rank or above.
    - A due date that has passed can only be moved through the approval chain (Ask for a new date), or directly by
      someone whose role has "Change a passed due date" (Roles & permissions; admins only when it is ticked for
      their role): otherwise a late item could be moved before its case is decided.
    Anyone else asks for a new date in Approvals.
    """
    level = roles.level_of(issue.workspace_id, issue.project_id, user.pk)
    lock = current_lock(issue.pk)
    if lock is not None and lock.kind and _leads_new_stretch(user, issue):
        # the lead of the teamspace a work item was just handed to may adjust its date on the first day
        lock = None
    if lock is not None and lock.level != roles.LEVEL_MEMBER and level < lock.level:
        who = roles.display_name(lock.decided_by or lock.requested_by)
        return (
            f"This due date was set by {who or roles.LEVEL_LABELS[lock.level]} "
            f"({roles.LEVEL_LABELS[lock.level]}); ask for a new date in Approvals."
        )
    if overdue(issue) and not can_change_passed_date(user, issue):
        return "This due date has passed; ask for a new date in Approvals."
    return None


def can_change_passed_date(user, issue):
    """Whether `user`'s role lets them move this work item's due date after it has passed."""
    from plane.utils.permissions.access import has_permission
    from plane.utils.permissions.registry import DEADLINES_CHANGE_PASSED

    return user is not None and has_permission(user, DEADLINES_CHANGE_PASSED, workspace_id=issue.workspace_id)


def _leads_new_stretch(user, issue):
    """Whether `user` leads a teamspace the work item was handed to (or sent back to) in the last day."""
    from datetime import timedelta

    from plane.db.models import ProjectTeam, WorkStretch

    stretch = WorkStretch.objects.filter(issue_id=issue.pk).order_by("-created_at").first()
    if stretch is None or not stretch.team_ids or timezone.now() - stretch.created_at > timedelta(days=1):
        return False
    return ProjectTeam.leads.through.objects.filter(projectteam_id__in=stretch.team_ids, user_id=user.pk).exists()


COMPLETION_REFUSAL = (
    "This work item is past its due date and its delay is still waiting for justification or approval. "
    "It can be completed once Approvals decides."
)


def completion_denied(issue, new_state_id, user=None):
    """
    Why the work item can't move to this state, or None: a late work item whose delay case is still open (waiting
    for the developer's justification or for approval) can't be completed until the case is decided.
    """
    from plane.db.models import OPEN_CASE_STATUSES, DelayCase, State

    if issue is None or not new_state_id or (user is not None and roles.is_super_admin(user.pk)):
        return None
    group = State.all_state_objects.filter(pk=new_state_id).values_list("group", flat=True).first()
    if group != "completed":
        return None
    if DelayCase.objects.filter(issue_id=issue.pk, status__in=OPEN_CASE_STATUSES).exists():
        return COMPLETION_REFUSAL
    return None


STATE_LOCK_REFUSAL = "This work item is past its due date; its state can't change until Approvals decides its delay."


def late_and_undecided(issue):
    """
    Whether the work item is late and Approvals hasn't decided its delay yet: its delay case is open, or its due
    date has passed and no case for that date was approved or rejected (before the daily check opens one).
    """
    from plane.db.models import OPEN_CASE_STATUSES, DelayCase, DelayCaseStatus

    cases = DelayCase.objects.filter(issue_id=issue.pk)
    if cases.filter(status__in=OPEN_CASE_STATUSES).exists():
        return True
    if not overdue(issue):
        return False
    decided = cases.filter(
        status__in=[DelayCaseStatus.APPROVED, DelayCaseStatus.REJECTED],
        missed_date__gte=_as_date(issue.target_date),
    )
    return not decided.exists()


def state_change_denied(user, issue, new_state_id):
    """
    Why `user` can't move this work item to another state, or None. Like its due date, a late work item's state is
    locked below director until Approvals approves (a new date) or rejects its delay; directors, CTOs and admins
    still move it.
    """
    if issue is None or not new_state_id or str(new_state_id) == str(issue.state_id):
        return None
    if roles.level_of(issue.workspace_id, issue.project_id, user.pk) >= roles.LEVEL_DIRECTOR:
        return None
    return STATE_LOCK_REFUSAL if late_and_undecided(issue) else None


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
    latest = (
        WorkItemDeadline.objects.filter(issue_id=issue.pk, status=DeadlineChangeStatus.APPROVED)
        .order_by("-created_at")
        .values("target_date")
        .first()
    )
    if latest is not None and latest["target_date"] == new:
        # already recorded where it was set (a hand-over, a send-back, an approval)
        return None
    actor = User.objects.filter(pk=actor_id).first() if actor_id else None
    level = roles.level_of(issue.workspace_id, issue.project_id, actor.pk) if actor else roles.LEVEL_ADMIN
    now = timezone.now()
    with transaction.atomic():
        # anything still waiting from the old flow is replaced by this change (a later rework or resume date asked
        # for at a hand-over still waits for its approvers)
        WorkItemDeadline.objects.filter(issue_id=issue.pk, status=DeadlineChangeStatus.PENDING, kind="").update(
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
            status=DeadlineChangeStatus.APPROVED,
            decided_by=actor,
            decided_at=now,
            level=level,
        )
        # a director or above set the new date: the delay case it would have decided has nothing left to decide
        from .cases import close_for_new_date

        close_for_new_date(issue.pk, actor, level, new)
        return change


def _apply_approved_date(change, user):
    """An approved rework or resume date becomes the work item's due date (and its stretch's)."""
    import json

    from plane.bgtasks.issue_activities_task import issue_activity
    from plane.db.models import WorkStretch

    issue = Issue.issue_objects.filter(pk=change.issue_id).first()
    if issue is None or change.target_date is None:
        return
    old = issue.target_date
    Issue.issue_objects.filter(pk=issue.pk).update(target_date=change.target_date, updated_at=timezone.now())
    stretch = (
        WorkStretch.objects.filter(issue_id=issue.pk, requested_due_date=change.target_date)
        .order_by("-created_at")
        .first()
    )
    if stretch is not None:
        stretch.due_date, stretch.requested_due_date = change.target_date, None
        stretch.save(update_fields=["due_date", "requested_due_date", "updated_at"])
    issue_activity.delay(
        type="issue.activity.updated",
        requested_data=json.dumps({"target_date": change.target_date.isoformat()}),
        actor_id=str(user.pk),
        issue_id=str(issue.pk),
        project_id=str(issue.project_id),
        current_instance=json.dumps({"target_date": old.isoformat() if old else None}),
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=None,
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
    if approve and change.kind and change.issue_id:
        _apply_approved_date(change, user)
    if approve and change.issue_id:
        from .cases import close_for_new_date

        level = roles.level_of(change.workspace_id, change.project_id, user.pk)
        close_for_new_date(change.issue_id, user, level, change.target_date)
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
        # "" for a plain change; handoff, rework or resume when set by a move between teamspaces
        "kind": change.kind,
        "created_at": change.created_at,
    }
