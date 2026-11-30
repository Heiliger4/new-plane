"""Delay cases and their history as the app shows them."""

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import DelayCategory, DelayDecision, WorkItemDeadline

from . import roles
from .access import case_actions
from .cases import current_step
from .history import serialize_change


def developer_teamspace(case):
    """The developer's teamspaces in the work item's project, as one label ("Backend, QA"); empty when in none."""
    if not case.project_id or not case.developer_id:
        return ""
    names = sorted({team.name for team in roles.developer_teams(case.project_id, case.developer_id)}, key=str.lower)
    return ", ".join(names)


# roles that belong to the developer's teamspace, so they show with its name ("Backend Team Lead")
TEAM_ROLES = ("team_lead", "director")


def role_label(case, role, teamspace=None):
    """
    How a step or a role shows next to a person: the developer by their teamspace ("Backend"), its leads and
    directors with it ("Backend Team Lead"), everyone else by their role ("CTO").
    """
    if role in ("developer", *TEAM_ROLES):
        teamspace = developer_teamspace(case) if teamspace is None else teamspace
    if role == "developer":
        return teamspace
    label = roles.ROLE_LABELS.get(role, role)
    return f"{teamspace} {label}" if role in TEAM_ROLES and teamspace else label


def serialize_decision(decision, teamspace=None):
    return {
        "id": str(decision.id),
        "step": decision.step,
        "step_label": role_label(decision.case, decision.step, teamspace),
        "decision": decision.decision,
        "actor_id": str(decision.actor_id) if decision.actor_id else None,
        "actor_name": decision.actor_name,
        "acting_as": decision.acting_as,
        "acting_as_label": role_label(decision.case, decision.acting_as, teamspace),
        "comment": decision.comment,
        "justification": decision.justification,
        "category": decision.category,
        "date": decision.date,
        "created_at": decision.created_at,
    }


def serialize_case(case, user=None, with_history=False):
    step = current_step(case)
    teamspace = developer_teamspace(case)
    data = {
        "id": str(case.id),
        "project_id": str(case.project_id) if case.project_id else None,
        "issue_id": str(case.issue_id) if case.issue_id else None,
        "issue_identifier": case.issue_identifier,
        "issue_name": case.issue_name,
        "developer_id": str(case.developer_id) if case.developer_id else None,
        "developer_name": case.developer_name,
        # shown next to the developer instead of "Developer"
        "developer_teamspace": teamspace,
        "missed_date": case.missed_date,
        "status": case.status,
        "step": step,
        "step_label": role_label(case, step, teamspace) if step else "",
        "is_open": case.is_open,
        "justification": case.justification,
        "category": case.category,
        "category_label": DelayCategory(case.category).label if case.category in DelayCategory.values else "",
        "requested_date": case.requested_date,
        "return_count": case.return_count,
        "current_approver_ids": case.current_approver_ids or [],
        "step_due_at": case.step_due_at,
        "is_past_due": bool(case.is_open and case.step_due_at and case.step_due_at < timezone.now()),
        "escalated_at": case.escalated_at,
        "days_late": case.days_late,
        "submitted_at": case.submitted_at,
        "closed_at": case.closed_at,
        "created_at": case.created_at,
    }
    if user is not None:
        data.update(case_actions(case, user))
        if data.get("acting_as"):
            data["acting_as_label"] = role_label(case, data["acting_as"], teamspace)
    if with_history:
        data["decisions"] = [
            serialize_decision(decision, teamspace)
            for decision in DelayDecision.objects.filter(case=case).select_related("case").order_by("created_at")
        ]
        data["deadline_changes"] = (
            [
                serialize_change(change)
                for change in WorkItemDeadline.objects.filter(issue_id=case.issue_id)
                .select_related("requested_by", "decided_by")
                .order_by("created_at")
            ]
            if case.issue_id
            else []
        )
    return data


CATEGORY_OPTIONS = [{"key": key, "label": label} for key, label in DelayCategory.choices]
