"""Who sees which delay cases and due date changes, and what the current person may do with a case."""

# Django imports
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    DelayDecision,
    DelayDecisionKind,
    Project,
    ProjectTeam,
    WorkItemDeadline,
)
from plane.utils.directors import is_director

from . import roles
from .cases import FINAL_STEPS, acting_role, cto_ids, current_step


def oversees_everything(workspace_id, user_id):
    """Workspace admins and Directors see every case."""
    return roles.is_workspace_admin(workspace_id, user_id) or is_director(workspace_id, user_id)


def overseen_project_ids(workspace_id, user_id):
    """Projects whose cases someone oversees: as a CTO, project lead or Project Manager."""
    return set(
        Project.objects.filter(workspace_id=workspace_id)
        .filter(Q(ctos=user_id) | Q(project_leads=user_id) | Q(project_managers=user_id))
        .values_list("id", flat=True)
    )


def can_see_all(workspace_id, user_id):
    """The "All cases" tab and the deadline metrics: admins, Directors, CTOs, project leads and Project Managers."""
    return oversees_everything(workspace_id, user_id) or bool(overseen_project_ids(workspace_id, user_id))


def holds_approver_role(workspace_id, user_id):
    if oversees_everything(workspace_id, user_id) or overseen_project_ids(workspace_id, user_id):
        return True
    return (
        ProjectTeam.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True)
        .filter(Q(leads=user_id) | Q(directors=user_id))
        .exists()
    )


# a case whose work item or project is gone (deleted, or the project archived): it no longer waits on anyone, so the
# Approvals lists leave it out (it stays in the database and the export, as history)
GONE_WORK = (
    Q(issue__isnull=True)
    | Q(issue__deleted_at__isnull=False)
    | Q(project__isnull=True)
    | Q(project__deleted_at__isnull=False)
    | Q(project__archived_at__isnull=False)
)


def on_live_work(cases):
    """The cases whose work item and project still exist."""
    return cases.exclude(GONE_WORK)


def visible_cases(workspace_id, user_id):
    cases = on_live_work(DelayCase.objects.filter(workspace_id=workspace_id))
    if oversees_everything(workspace_id, user_id):
        return cases
    return cases.filter(
        Q(developer_id=user_id)
        | Q(participant_ids__contains=[str(user_id)])
        | Q(project_id__in=overseen_project_ids(workspace_id, user_id))
    )


def waiting_on(workspace_id, user_id):
    """
    Cases at a step the person may decide now (not the developer's own step). The Super Admin decides any open case,
    so every one waits on them, also those still waiting for the developer's justification.
    """
    if roles.is_super_admin(user_id) and roles.is_workspace_admin(workspace_id, user_id):
        from plane.db.models import OPEN_CASE_STATUSES

        return on_live_work(
            DelayCase.objects.filter(workspace_id=workspace_id, status__in=OPEN_CASE_STATUSES).exclude(
                developer_id=user_id
            )
        )
    mine = DelayCase.objects.filter(
        workspace_id=workspace_id,
        status__in=("pending_lead", "pending_director", "pending_cto", "pending_admin"),
        current_approver_ids__contains=[str(user_id)],
    ).exclude(developer_id=user_id)
    return on_live_work(
        DelayCase.objects.filter(Q(pk__in=mine.values("pk")) | Q(pk__in=stalled_below(workspace_id, user_id)))
    )


def stalled_below(workspace_id, user_id):
    """
    Ids of cases past their step's time limit at a step below the person's own role in the chain (a team lead who
    didn't act): a director or CTO of that chain can decide them in the lower role's place.
    """
    from django.contrib.auth import get_user_model

    candidates = (
        DelayCase.objects.filter(
            workspace_id=workspace_id,
            status__in=("pending_lead", "pending_director"),
            step_due_at__lt=timezone.now(),
        )
        .exclude(developer_id=user_id)
        .exclude(current_approver_ids__contains=[str(user_id)])
    )
    user = get_user_model().objects.filter(pk=user_id).first()
    if user is None:
        return []
    return [case.pk for case in candidates if acting_role(case, user) in ("director", "cto")]


def decided_by(workspace_id, user_id):
    case_ids = DelayDecision.objects.filter(
        case__workspace_id=workspace_id,
        actor_id=user_id,
        decision__in=(DelayDecisionKind.APPROVED, DelayDecisionKind.RETURNED, DelayDecisionKind.REJECTED),
    ).values("case_id")
    return on_live_work(DelayCase.objects.filter(id__in=case_ids))


def pending_changes_for(workspace_id, user_id):
    """Due date changes waiting for approval that the person may decide."""
    changes = WorkItemDeadline.objects.filter(workspace_id=workspace_id, status=DeadlineChangeStatus.PENDING)
    if oversees_everything(workspace_id, user_id):
        return list(changes)
    allowed = {}
    result = []
    for change in changes:
        if change.project_id not in allowed:
            allowed[change.project_id] = roles.can_approve_deadlines(workspace_id, change.project_id, user_id)
        if allowed[change.project_id] and str(change.requested_by_id) != str(user_id):
            result.append(change)
    return result


def case_actions(case, user):
    """What the person may do with the case now."""
    step = current_step(case)
    is_developer = str(case.developer_id) == str(user.pk)
    role = acting_role(case, user) if case.is_open and not is_developer else None
    holders = roles.chain_holders(case.workspace_id, case.project_id, case.developer_id) if role else {}
    later = any(holders.get(later_step) for later_step in ("director", "cto")) if step == "team_lead" else False
    return {
        # waiting for them, or rejected: they can always (re)submit
        "can_submit": is_developer and (step == "developer" or case.status == "rejected"),
        "can_decide": role is not None,
        "can_return": role is not None and step != "developer",
        # a director can hand the decision to the project's CTO instead of making it
        "can_forward": role is not None
        and (role == "director" or (step == "director" and role == "admin"))
        and bool([uid for uid in cto_ids(case) if uid != str(case.developer_id)]),
        # whether approving now sets the due date (else it goes on to the next approver)
        # (a director or CTO deciding in the team lead's place approves as themselves: final)
        "approve_is_final": role is not None and (step in FINAL_STEPS or role in FINAL_STEPS or not later),
        "acting_as": role,
    }
