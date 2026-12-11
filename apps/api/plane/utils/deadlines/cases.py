"""
A delay case's flow. The developer justifies the delay and proposes a new due date. The team lead keeps that date or
sets their own and approves; the director keeps or sets a date and approves, which is final and sets the work item's
due date, or sends it on to the CTO, who decides finally. Any approver can send it back to the developer or reject
it, and the developer can always resubmit. A date set this way carries the rank of whoever set it: lower ranks can't
change it afterwards (history.deadline_edit_denied).

- A step nobody holds is recorded as skipped. Without a CTO, the last approval is final. With nobody in the chain at
  all, workspace admins decide.
- Nobody approves their own case. Someone holding the next role too approves both at once (a row per step).
- Workspace admins can act at any step.
- A step that runs past its time limit escalates once: the next level up is told, and the person whose step it is
  is reminded. The decision stays with them: nobody else is ever given it.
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
    OPEN_CASE_STATUSES,
    WorkspaceMember,
)

from . import roles
from .history import identifier_of
from .settings import add_working_days, setting_for, today

# kept for older clients; sending back is no longer limited
MAX_RETURNS = 10_000
# a decision at these steps is final: it sets the due date and closes the case
FINAL_STEPS = ("director", "cto", "admin")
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


def _log(case, step, decision, actor=None, acting_as="", comment="", with_justification=False, date=None):
    return DelayDecision.objects.create(
        date=date,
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
    case.step_due_at = add_working_days(now, setting.step_days or 2, setting.days_off)
    case.escalated_at = None


def _days_late(case):
    """Days past the missed deadline, less the days the work item was on hold since (they don't count)."""
    from .on_hold import days_late

    issue = case.issue
    end = issue.completed_at.date() if issue is not None and issue.completed_at else today()
    if issue is None:
        return max(0, (end - case.missed_date).days)
    return days_late(issue, case.missed_date, end)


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


def _advance(case, after_step, now, setting, actor=None, acting_as=None):
    """
    Move to the next chain step after `after_step` that someone holds; an approval at a final step (director, CTO,
    admin), or with nobody left, approves the case and sets its date.
    """
    holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)
    if after_step in FINAL_STEPS:
        _close(case, DelayCaseStatus.APPROVED, now)
        _apply_requested_date(case, actor, now, roles.STEP_LEVELS.get(acting_as or after_step, roles.LEVEL_LEAD))
        return
    start = _index_after(after_step)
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
                date=case.requested_date,
            )
            if step in FINAL_STEPS:
                _close(case, DelayCaseStatus.APPROVED, now)
                _apply_requested_date(case, actor, now, roles.STEP_LEVELS[step])
                return
            continue
        _enter_step(case, step, ids, now, setting)
        return
    # nobody holds a director or CTO role for it: the Super Admin gives the final approval (a team lead's approval is
    # never the last one)
    finals = [user_id for user_id in roles.final_fallback_ids(case.workspace_id) if user_id != str(case.developer_id)]
    if finals and not (actor is not None and str(actor.pk) in finals):
        _enter_step(case, "admin", finals, now, setting)
        return
    _close(case, DelayCaseStatus.APPROVED, now)
    _apply_requested_date(case, actor, now, roles.STEP_LEVELS.get(acting_as or after_step or "", roles.LEVEL_LEAD))


def _apply_requested_date(case, actor, now, level=0):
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
        level=level,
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
            # their team leads are told it opened, so they can follow it from the start
            leads = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)["team_lead"]
            case.participant_ids = sorted(set(case.participant_ids or []) | set(leads))
            case.days_late = _days_late(case)
            case.save()
    except IntegrityError:
        return DelayCase.objects.get(issue=issue, developer=developer, missed_date=missed_date), False
    from .notify import case_event

    transaction.on_commit(lambda: case_event(case, "opened"))
    return case, True


STEP_OF_LEVEL = {roles.LEVEL_DIRECTOR: "director", roles.LEVEL_CTO: "cto", roles.LEVEL_ADMIN: "admin"}


def close_for_new_date(issue_id, actor, level, new_date):
    """
    Someone whose approval is final (director, CTO, admin) set the work item a new due date after today: its open
    delay cases have nothing left to decide, so they close as approved with that date. Returns how many closed.
    """
    from plane.db.models import Issue
    from plane.utils.workspace_timezone import workspace_zone

    step = STEP_OF_LEVEL.get(level)
    if step is None or new_date is None:
        return 0
    now = timezone.now()
    workspace_id = Issue.all_objects.filter(pk=issue_id).values_list("workspace_id", flat=True).first()
    # the workspace's own date: its evening can already be the next day on the server, or the other way round
    if workspace_id is None or new_date <= now.astimezone(workspace_zone(workspace_id=workspace_id)).date():
        return 0
    closed = []
    with transaction.atomic():
        for case in DelayCase.objects.select_for_update().filter(issue_id=issue_id, status__in=OPEN_CASE_STATUSES):
            if actor is not None and str(actor.pk) == str(case.developer_id):
                continue
            case.requested_date = new_date
            _log(
                case,
                step,
                DelayDecisionKind.APPROVED,
                actor,
                acting_as=step,
                comment=f"{roles.ROLE_LABELS[step]} set the due date to {new_date:%d %b %Y}; no justification needed",
                date=new_date,
            )
            _close(case, DelayCaseStatus.APPROVED, now)
            case.save()
            closed.append(case)
    if closed:
        from .notify import case_event

        for case in closed:
            transaction.on_commit(lambda case=case: case_event(case, "closed_by_date", actor=actor))
    return len(closed)


def _as_date(value):
    from .history import _as_date as parse

    return parse(value)


def submit(case, user, justification, category, requested_date=None):
    """
    The developer's justification, and optionally the new due date they ask for (it becomes the work item's approved
    due date when the case is approved). Returns an error message, or None when it went to the next step.
    """
    if case.status not in RESUBMITTABLE:
        return "This case isn't waiting for a justification."
    if str(case.developer_id) != str(user.pk):
        return "Only the developer of this case justifies the delay."
    justification = (justification or "").strip()
    if not justification:
        return "Write why the deadline was missed."
    if len(justification) > MAX_JUSTIFICATION:
        return f"Keep the justification under {MAX_JUSTIFICATION} characters."
    # the category is optional: a justification without one counts as "Other"
    category = category or DelayCategory.OTHER
    if category not in DelayCategory.values:
        return "Choose a reason category."
    new_date = _as_date(requested_date) if requested_date else None
    if new_date is None:
        return "Propose the new due date."
    if new_date <= today():
        return "Propose a due date after today."
    now = timezone.now()
    setting = setting_for(case.workspace_id)
    with transaction.atomic():
        case = DelayCase.objects.select_for_update().get(pk=case.pk)
        if case.status not in RESUBMITTABLE:
            return "This case isn't waiting for a justification."
        # a rejected case comes back to life when its developer resubmits it
        case.closed_at = None
        case.justification = justification
        case.category = category
        case.requested_date = new_date
        case.submitted_at = now
        _log(
            case,
            "developer",
            DelayDecisionKind.SUBMITTED,
            user,
            acting_as="developer",
            with_justification=True,
            date=new_date,
        )
        _advance(case, "developer", now, setting)
        case.save()
    from .notify import case_event

    case_event(case, "submitted", actor=user)
    return None


# the developer submits (again) a case waiting for them or one that was rejected
RESUBMITTABLE = (DelayCaseStatus.AWAITING_JUSTIFICATION, DelayCaseStatus.REJECTED)


def _is_above(role, step):
    """Whether chain role `role` comes after chain step `step` (a director above the team lead)."""
    return role in roles.CHAIN and step in roles.CHAIN and roles.CHAIN.index(role) > roles.CHAIN.index(step)


def acting_role(case, user):
    """The role `user` acts as on the case's current step, or None when they may not act on it."""
    step = current_step(case)
    if step is None:
        return None
    if step == "developer":
        # still waiting for the developer's justification: only the Super Admin decides it now
        if (
            roles.is_super_admin(user.pk)
            and roles.is_workspace_admin(case.workspace_id, user.pk)
            and str(user.pk) != str(case.developer_id)
        ):
            return "admin"
        return None
    if step in roles.CHAIN:
        held = roles.roles_of(case.workspace_id, case.project_id, case.developer_id, user.pk)
        if step in held:
            return step
        if str(user.pk) in (case.current_approver_ids or []) and held:
            # escalated to them: they act as their own (higher) role
            return held[-1]
        above = [role for role in held if roles.CHAIN.index(role) > roles.CHAIN.index(step)]
        if above:
            # a director (or CTO) of this chain decides a step below theirs in its place, as their own role
            return above[-1]
    if step == "admin" and str(user.pk) in (case.current_approver_ids or []):
        return "admin"
    # the Super Admin decides any step, and their approval is final; other admins and managers act only through a
    # role in the chain
    if (
        roles.is_super_admin(user.pk)
        and roles.is_workspace_admin(case.workspace_id, user.pk)
        and str(user.pk) != str(case.developer_id)
    ):
        return "admin"
    return None


def cto_ids(case):
    return roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)["cto"]


def decide(case, user, decision, comment, date=None):
    """
    approve / return / reject the case's current step, or forward it to the CTO (directors only). An approver may set
    their own due date (`date`) instead of the one proposed. Returns an error message or None.
    """
    comment = (comment or "").strip()
    if decision not in ("approve", "return", "reject", "forward"):
        return "Choose approve, send back, reject or send to the CTO."
    if not comment:
        return "A comment is required."
    if len(comment) > MAX_COMMENT:
        return f"Keep the comment under {MAX_COMMENT} characters."
    new_date = _as_date(date) if date else None
    if date and new_date is None:
        return "The due date isn't a date."
    if new_date is not None and new_date <= today():
        return "Set a due date after today."
    now = timezone.now()
    setting = setting_for(case.workspace_id)
    with transaction.atomic():
        case = DelayCase.objects.select_for_update().get(pk=case.pk)
        step = current_step(case)
        if step is None:
            return "This case isn't waiting for an approval."
        if str(user.pk) == str(case.developer_id):
            return "Nobody approves their own delay."
        role = acting_role(case, user)
        if role is None:
            if step == "developer":
                return "This case isn't waiting for an approval."
            return "You can't decide this step of the case."
        if step == "developer" and decision == "return":
            return "It is already with the developer."
        if decision == "forward":
            if (role != "director" and not (step == "director" and role == "admin")) or not [
                uid for uid in cto_ids(case) if uid != str(case.developer_id)
            ]:
                return "Only a director sends a case to the project's CTO."
        if decision in ("approve", "forward") and new_date is not None:
            # the approver's own date replaces the proposed one
            case.requested_date = new_date
        if decision in ("approve", "forward") and case.requested_date is None:
            return "Set the due date."
        if decision == "approve":
            _log(
                case, step, DelayDecisionKind.APPROVED, user, acting_as=role, comment=comment, date=case.requested_date
            )
            # the Super Admin's approval is final at any step; a director or CTO deciding in a lead's place approves
            # as themselves (final, as at their own step)
            after = "admin" if role == "admin" else role if _is_above(role, step) else step
            _advance(case, after, now, setting, actor=user, acting_as=role)
        elif decision == "forward":
            _log(
                case, step, DelayDecisionKind.FORWARDED, user, acting_as=role, comment=comment, date=case.requested_date
            )
            _enter_step(case, "cto", cto_ids(case), now, setting)
        elif decision == "return":
            _log(case, step, DelayDecisionKind.RETURNED, user, acting_as=role, comment=comment)
            case.return_count += 1
            _enter_step(case, "developer", [str(case.developer_id)], now, setting)
        else:
            _log(case, step, DelayDecisionKind.REJECTED, user, acting_as=role, comment=comment)
            # rejected, but the developer can resubmit it
            _close(case, DelayCaseStatus.REJECTED, now)
        case.save()
    from .notify import case_event

    event = {"approve": "approved", "return": "returned", "reject": "rejected", "forward": "forwarded"}[decision]
    case_event(case, event, actor=user)
    return None


def cancel(case, reason):
    now = timezone.now()
    _log(case, "system", DelayDecisionKind.CANCELLED, comment=reason)
    _close(case, DelayCaseStatus.CANCELLED, now)
    case.save()


def cancel_open_cases(cases, reason):
    """Cancels the open ones among `cases` (their work item or project is gone). Returns how many."""
    from plane.db.models import OPEN_CASE_STATUSES

    count = 0
    for case in cases.filter(status__in=OPEN_CASE_STATUSES):
        cancel(case, reason)
        count += 1
    return count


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
            # only the step's own people decide it, escalated or not (an older escalation may have added others)
            case.current_approver_ids = sorted(holders)
            case.participant_ids = sorted(set(case.participant_ids or []) | set(holders))
        elif step == "admin":
            finals = [
                user_id for user_id in roles.final_fallback_ids(case.workspace_id) if user_id != str(case.developer_id)
            ]
            if finals:
                case.current_approver_ids = finals
        # nobody is chased about a work item while it is on hold
        from .on_hold import is_on_hold

        if case.step_due_at and case.step_due_at < now and case.escalated_at is None and not is_on_hold(case.issue):
            result = _escalate(case, step, now)
        case.save()
    if result:
        from .notify import case_event

        case_event(case, "escalated", recipients=result)
        return "escalated"
    return None


def next_level_ids(case, step):
    """
    Who a step past its time limit goes to: the holders of the next step up the chain that has anyone, else the
    workspace's Admins (the Admin role itself, not every role built on it). Never the developer.
    """
    holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id)
    recipients = []
    for next_step in roles.CHAIN[_index_after(step) :]:
        if holders[next_step]:
            recipients = holders[next_step]
            break
    if not recipients:
        recipients = roles.admin_role_ids(case.workspace_id)
    return [user_id for user_id in recipients if user_id != str(case.developer_id)]


def _escalate(case, step, now):
    """Tell the next level up about a step past its time limit. They're informed only: the decision stays put."""
    recipients = next_level_ids(case, step)
    if not recipients:
        return None
    case.escalated_at = now
    case.participant_ids = sorted(set(case.participant_ids or []) | set(recipients))
    _log(
        case,
        step,
        DelayDecisionKind.ESCALATED,
        comment=f"Past its time limit: the next level up was told ({len(recipients)} people)",
    )
    return recipients
