"""
A delay case's flow. The developer justifies the delay; then each step of the chain (team lead, director, CTO)
approves, sends it back to the developer (at most MAX_RETURNS times) or rejects it (final: an unjustified delay).

- A step nobody holds is recorded as skipped. Without a CTO, the last approval is final. With nobody in the chain at
  all, workspace admins decide.
- Nobody approves their own case. Someone holding the next role too approves both at once (a row per step).
- Workspace admins can act at any step.
- A step that runs past its time limit escalates once: the next level up is told and may decide it.
- Every action adds a DelayDecision row; nothing is edited or removed.
"""

# Django imports
from django.db import IntegrityError, transaction
from django.utils import timezone

# Module imports
from plane.db.models import (
    DelayCase,
    DelayCaseStatus,
    DelayCategory,
    DelayDecision,
    DelayDecisionKind,
    WorkspaceMember,
)

from . import roles
from .history import identifier_of
from .settings import add_working_days, setting_for, today

MAX_RETURNS = 2
MAX_JUSTIFICATION = 5000
MAX_COMMENT = 2000

STATUS_OF_STEP = {
    "developer": DelayCaseStatus.AWAITING_JUSTIFICATION,
    "team_lead": DelayCaseStatus.PENDING_LEAD,
    "director": DelayCaseStatus.PENDING_DIRECTOR,
    "cto": DelayCaseStatus.PENDING_CTO,
    "admin": DelayCaseStatus.PENDING_ADMIN,
}
STEP_OF_STATUS = {status: step for step, status in STATUS_OF_STEP.items()}


def current_step(case):
    return STEP_OF_STATUS.get(case.status)


def _log(case, step, decision, actor=None, acting_as="", comment="", with_justification=False):
    return DelayDecision.objects.create(
        case=case,
        step=step,
        decision=decision,
        actor=actor,
        actor_name=roles.display_name(actor) if actor else "Eaglelion",
        acting_as=acting_as or ("system" if actor is None else ""),
        comment=comment[:MAX_COMMENT],
        justification=case.justification if with_justification else "",
        category=case.category if with_justification else "",
    )


def _enter_step(case, step, approver_ids, now, setting):
    case.status = STATUS_OF_STEP[step]
    case.current_approver_ids = sorted(set(approver_ids))
    case.participant_ids = sorted(set(case.participant_ids or []) | set(approver_ids))
    case.step_started_at = now
    case.step_due_at = add_working_days(now, setting.step_days or 2)
    case.escalated_at = None


def _days_late(case):
    issue = case.issue
    end = issue.completed_at.date() if issue is not None and issue.completed_at else today()
    return max(0, (end - case.missed_date).days)


def _close(case, status, now):
    case.status = status
    case.closed_at = now
    case.current_approver_ids = []
    case.step_due_at = None
    case.days_late = _days_late(case)


def _index_after(step):
    """Where the chain continues after `step` (the developer's step comes before the whole chain)."""
    if step in ("developer", None):
        return 0
    return roles.CHAIN.index(step) + 1 if step in roles.CHAIN else len(roles.CHAIN)


def _advance(case, after_step, now, setting, actor=None):
    """Move to the next chain step after `after_step` that someone holds; with none left, the case is approved."""
    holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)
    start = _index_after(after_step)
    someone_in_chain = any(holders[step] for step in roles.CHAIN)
    for step in roles.CHAIN[start:]:
        ids = holders[step]
        if not ids:
            _log(case, step, DelayDecisionKind.SKIPPED, comment=f"No {roles.ROLE_LABELS[step]} for this work item")
            continue
        if actor is not None and after_step not in ("developer", None) and str(actor.pk) in ids:
            # the same person holds this role too: their approval covers it
            _log(
                case,
                step,
                DelayDecisionKind.APPROVED,
                actor,
                acting_as=step,
                comment="Approved together with the previous step (same person)",
            )
            continue
        _enter_step(case, step, ids, now, setting)
        return
    if not someone_in_chain and after_step in ("developer", None):
        # nobody holds a role in the chain: workspace admins decide
        admins = [user_id for user_id in roles.admin_ids(case.workspace_id) if user_id != str(case.developer_id)]
        _enter_step(case, "admin", admins, now, setting)
        return
    _close(case, DelayCaseStatus.APPROVED, now)
    _apply_requested_date(case, actor, now)


def _apply_requested_date(case, actor, now):
    """An approved case with a requested date: that date becomes the work item's due date, recorded as approved."""
    from plane.db.models import DeadlineChangeStatus, Issue, IssueActivity, WorkItemDeadline

    if not case.requested_date or case.issue_id is None:
        return
    issue = Issue.all_objects.filter(pk=case.issue_id).first()
    if issue is None or issue.deleted_at is not None or issue.target_date == case.requested_date:
        return
    previous = issue.target_date
    Issue.all_objects.filter(pk=issue.pk).update(target_date=case.requested_date, updated_at=now)
    WorkItemDeadline.objects.create(
        workspace_id=case.workspace_id,
        project_id=case.project_id,
        issue_id=issue.pk,
        issue_identifier=case.issue_identifier,
        issue_name=case.issue_name,
        target_date=case.requested_date,
        previous_date=previous,
        requested_by_id=case.developer_id,
        reason="Asked for in the delay justification",
        status=DeadlineChangeStatus.APPROVED,
        decided_by=actor,
        decided_at=now,
        comment="Approved with the delay case",
    )
    # the work item's own activity shows the new due date too
    IssueActivity.objects.create(
        issue_id=issue.pk,
        project_id=issue.project_id,
        workspace_id=issue.workspace_id,
        actor=actor,
        verb="updated",
        field="target_date",
        old_value=str(previous or ""),
        new_value=str(case.requested_date),
        comment="updated the target date to",
        epoch=int(now.timestamp()),
    )


def open_case(issue, developer, missed_date, setting=None):
    """The case for a developer who missed `missed_date` on `issue`; opened once (returns (case, created))."""
    setting = setting or setting_for(issue.workspace_id)
    now = timezone.now()
    defaults = {
        "workspace_id": issue.workspace_id,
        "project_id": issue.project_id,
        "issue_identifier": identifier_of(issue),
        "issue_name": issue.name[:512],
        "developer_name": roles.display_name(developer),
    }
    try:
        with transaction.atomic():
            case, created = DelayCase.objects.get_or_create(
                issue=issue, developer=developer, missed_date=missed_date, defaults=defaults
            )
            if not created:
                return case, False
            _log(case, "system", DelayDecisionKind.OPENED, comment=f"The deadline {missed_date:%d %b %Y} was missed")
            _enter_step(case, "developer", [str(developer.pk)], now, setting)
            case.days_late = _days_late(case)
            case.save()
    except IntegrityError:
        return DelayCase.objects.get(issue=issue, developer=developer, missed_date=missed_date), False
    from .notify import case_event

    transaction.on_commit(lambda: case_event(case, "opened"))
    return case, True


def _as_date(value):
    from .history import _as_date as parse

    return parse(value)


def submit(case, user, justification, category, requested_date=None):
    """
    The developer's justification, and optionally the new due date they ask for (it becomes the work item's approved
    due date when the case is approved). Returns an error message, or None when it went to the next step.
    """
    if case.status != DelayCaseStatus.AWAITING_JUSTIFICATION:
        return "This case isn't waiting for a justification."
    if str(case.developer_id) != str(user.pk):
        return "Only the developer of this case justifies the delay."
    justification = (justification or "").strip()
    if not justification:
        return "Write why the deadline was missed."
    if len(justification) > MAX_JUSTIFICATION:
        return f"Keep the justification under {MAX_JUSTIFICATION} characters."
    if category not in DelayCategory.values:
        return "Choose a reason category."
    new_date = _as_date(requested_date) if requested_date else None
    if requested_date and new_date is None:
        return "The new due date isn't a date."
    if new_date is not None and new_date <= today():
        return "Ask for a due date after today."
    now = timezone.now()
    setting = setting_for(case.workspace_id)
    with transaction.atomic():
        case = DelayCase.objects.select_for_update().get(pk=case.pk)
        if case.status != DelayCaseStatus.AWAITING_JUSTIFICATION:
            return "This case isn't waiting for a justification."
        case.justification = justification
        case.category = category
        case.requested_date = new_date
        case.submitted_at = now
        _log(case, "developer", DelayDecisionKind.SUBMITTED, user, acting_as="developer", with_justification=True)
        _advance(case, "developer", now, setting)
        case.save()
    from .notify import case_event

    case_event(case, "submitted", actor=user)
    return None


def acting_role(case, user):
    """The role `user` acts as on the case's current step, or None when they may not act on it."""
    step = current_step(case)
    if step in (None, "developer"):
        return None
    if step in roles.CHAIN:
        held = roles.roles_of(case.workspace_id, case.project_id, case.developer_id, user.pk)
        if step in held:
            return step
        if str(user.pk) in (case.current_approver_ids or []) and held:
            # escalated to them: they act as their own (higher) role
            return held[-1]
    if step == "admin" and str(user.pk) in (case.current_approver_ids or []):
        return "admin"
    if roles.is_workspace_admin(case.workspace_id, user.pk) and str(user.pk) != str(case.developer_id):
        return "admin"
    return None


def decide(case, user, decision, comment):
    """approve / return / reject the case's current step. Returns an error message or None."""
    comment = (comment or "").strip()
    if decision not in ("approve", "return", "reject"):
        return "Choose approve, return or reject."
    if not comment:
        return "A comment is required."
    if len(comment) > MAX_COMMENT:
        return f"Keep the comment under {MAX_COMMENT} characters."
    now = timezone.now()
    setting = setting_for(case.workspace_id)
    with transaction.atomic():
        case = DelayCase.objects.select_for_update().get(pk=case.pk)
        step = current_step(case)
        if step in (None, "developer"):
            return "This case isn't waiting for an approval."
        if str(user.pk) == str(case.developer_id):
            return "Nobody approves their own delay."
        role = acting_role(case, user)
        if role is None:
            return "You can't decide this step of the case."
        if decision == "approve":
            _log(case, step, DelayDecisionKind.APPROVED, user, acting_as=role, comment=comment)
            _advance(case, step, now, setting, actor=user)
        elif decision == "return":
            if case.return_count >= MAX_RETURNS:
                return f"It was sent back {MAX_RETURNS} times already: approve or reject it."
            _log(case, step, DelayDecisionKind.RETURNED, user, acting_as=role, comment=comment)
            case.return_count += 1
            _enter_step(case, "developer", [str(case.developer_id)], now, setting)
        else:
            _log(case, step, DelayDecisionKind.REJECTED, user, acting_as=role, comment=comment)
            _close(case, DelayCaseStatus.REJECTED, now)
        case.save()
    from .notify import case_event

    case_event(case, {"approve": "approved", "return": "returned", "reject": "rejected"}[decision], actor=user)
    return None


def cancel(case, reason):
    now = timezone.now()
    _log(case, "system", DelayDecisionKind.CANCELLED, comment=reason)
    _close(case, DelayCaseStatus.CANCELLED, now)
    case.save()


def _developer_is_active(case):
    return (
        case.developer_id is not None
        and WorkspaceMember.objects.filter(
            workspace_id=case.workspace_id, member_id=case.developer_id, is_active=True
        ).exists()
    )


def refresh(case, now=None, setting=None):
    """
    Daily upkeep of an open case: who may act now (roles change), the days late, a developer who left, and the
    escalation of a step past its time limit. Returns what happened: "escalated", "advanced" or None.
    """
    now = now or timezone.now()
    setting = setting or setting_for(case.workspace_id)
    result = None
    with transaction.atomic():
        case = DelayCase.objects.select_for_update().get(pk=case.pk)
        if not case.is_open:
            return None
        step = current_step(case)
        case.days_late = _days_late(case)
        if step == "developer" and not _developer_is_active(case):
            _log(case, "developer", DelayDecisionKind.SKIPPED, comment="The developer is no longer an active member")
            _advance(case, "developer", now, setting)
            case.save()
            return "advanced"
        if step in roles.CHAIN:
            holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)[step]
            if not holders:
                _log(case, step, DelayDecisionKind.SKIPPED, comment=f"No {roles.ROLE_LABELS[step]} any more")
                _advance(case, step, now, setting)
                case.save()
                return "advanced"
            escalated = set(case.current_approver_ids or []) - set(holders) if case.escalated_at else set()
            case.current_approver_ids = sorted(set(holders) | escalated)
            case.participant_ids = sorted(set(case.participant_ids or []) | set(holders))
        if case.step_due_at and case.step_due_at < now and case.escalated_at is None:
            result = _escalate(case, step, now)
        case.save()
    if result:
        from .notify import case_event

        case_event(case, "escalated", recipients=result)
        return "escalated"
    return None


def _escalate(case, step, now):
    """Tell the next level up about a step past its time limit; above the developer they may decide it too."""
    holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)
    after = _index_after(step)
    recipients = []
    for next_step in roles.CHAIN[after:]:
        if holders[next_step]:
            recipients = holders[next_step]
            break
    if not recipients:
        recipients = roles.admin_ids(case.workspace_id)
    recipients = [user_id for user_id in recipients if user_id != str(case.developer_id)]
    if not recipients:
        return None
    case.escalated_at = now
    case.participant_ids = sorted(set(case.participant_ids or []) | set(recipients))
    if step != "developer":
        # the next level up may decide the late step themselves
        case.current_approver_ids = sorted(set(case.current_approver_ids or []) | set(recipients))
    _log(
        case,
        step,
        DelayDecisionKind.ESCALATED,
        comment=f"Past its time limit: sent to the next level up ({len(recipients)} people)",
    )
    return recipients
