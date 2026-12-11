"""The workflow's API shapes: the project's settings and one feature's steps."""

# Python imports
from collections import defaultdict

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import IssueAssignee, ProjectTeam, WorkflowStepItem, WorkflowTeamLabel

from .engine import BACKLOG, FINISHED, active_items, active_steps, within_a_step


def label_map(project_id):
    return {
        (str(row.team_id), str(row.state_id)): row.label
        for row in WorkflowTeamLabel.objects.filter(project_id=project_id, team__deleted_at__isnull=True)
    }


def settings_data(project):
    steps = active_steps(project.id)
    return {
        "enabled": project.workflow_view,
        "steps": [
            {
                "id": str(step.id),
                "name": step.name,
                "sequence": step.sequence,
                "team_ids": [str(team.id) for team in step.teams.all() if team.deleted_at is None],
                "after": [str(other.id) for other in step.after.all()],
                "send_back_to": [str(other.id) for other in step.send_back_to.all()],
                "send_back_needs_bug": step.send_back_needs_bug,
                "state_ids": [str(state.id) for state in step.states.all() if state.deleted_at is None],
            }
            for step in steps
        ],
        "labels": [
            {"team_id": team_id, "state_id": state_id, "label": label}
            for (team_id, state_id), label in label_map(project.id).items()
        ],
        "teams": [
            {"id": str(team.id), "name": team.name, "lead_id": str(team.lead_id) if team.lead_id else None}
            for team in ProjectTeam.objects.filter(project_id=project.id).order_by("name")
        ],
    }


def _step_status(items):
    if not items:
        return "next"
    groups = [item.issue.state.group if item.issue.state_id else BACKLOG for item in items]
    if all(group in FINISHED for group in groups):
        return "done"
    if any(group != BACKLOG for group in groups):
        return "now"
    return "next"


def feature_data(project, issue):
    """The steps of the feature this work item is, or is a step of."""
    own = (
        WorkflowStepItem.objects.filter(issue_id=issue.id, step__deleted_at__isnull=True)
        .select_related("feature", "feature__project")
        .first()
    )
    feature = own.feature if own else issue
    items = active_items(feature.id)
    steps = active_steps(project.id)
    labels = label_map(project.id)
    assignees = {}
    for row in IssueAssignee.objects.filter(issue_id__in=[item.issue_id for item in items]).values(
        "issue_id", "assignee_id"
    ):
        assignees.setdefault(str(row["issue_id"]), []).append(str(row["assignee_id"]))

    by_step = {}
    for item in items:
        by_step.setdefault(item.step_id, []).append(item)
    shown = [step for step in steps if step.id in by_step] if items else steps

    def item_data(item):
        state = item.issue.state
        state_id = str(item.issue.state_id) if item.issue.state_id else None
        team_id = str(item.team_id) if item.team_id else None
        return {
            "issue_id": str(item.issue_id),
            "name": item.issue.name,
            "sequence_id": item.issue.sequence_id,
            "state_id": state_id,
            "state_name": state.name if state else "",
            "state_group": state.group if state else BACKLOG,
            "team_id": team_id,
            "team_name": item.team.name if item.team else "",
            "label": labels.get((team_id, state_id)) or (state.name if state else ""),
            "assignee_ids": assignees.get(str(item.issue_id), []),
            "rework_count": item.rework_count,
        }

    return {
        "enabled": project.workflow_view,
        "feature": {
            "id": str(feature.id),
            "name": feature.name,
            "sequence_id": feature.sequence_id,
            "project_identifier": project.identifier,
        },
        "current_issue_id": str(issue.id) if own else None,
        "can_add_steps": not own and not items and bool(steps) and not within_a_step(issue),
        "steps": [
            {
                "id": str(step.id),
                "name": step.name,
                "status": _step_status(by_step.get(step.id, [])),
                "team_names": [team.name for team in step.teams.all() if team.deleted_at is None],
                "after": [str(other.id) for other in step.after.all()],
                "send_back_to": [str(other.id) for other in step.send_back_to.all()],
                "send_back_needs_bug": step.send_back_needs_bug,
                "items": [item_data(item) for item in by_step.get(step.id, [])],
            }
            for step in shown
        ],
    }


# a step item sitting in an open state this long is stuck
STUCK_DAYS = 5


def board_data(project):
    """Every feature with steps, one cell per step: the Workflow layout of the work items page."""
    steps = active_steps(project.id)
    labels = label_map(project.id)
    rows = (
        WorkflowStepItem.objects.filter(
            project_id=project.id,
            step__deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
            issue__archived_at__isnull=True,
            feature__deleted_at__isnull=True,
            feature__archived_at__isnull=True,
        )
        .select_related("issue", "issue__state", "feature", "feature__state", "team")
        .order_by("feature__sequence_id")
    )
    items = list(rows)
    assignees = defaultdict(list)
    for row in IssueAssignee.objects.filter(issue_id__in=[item.issue_id for item in items]).values(
        "issue_id", "assignee_id"
    ):
        assignees[str(row["issue_id"])].append(str(row["assignee_id"]))
    names = {step.id: step.name for step in steps}
    now = timezone.now()

    features = {}
    for item in items:
        feature = features.setdefault(item.feature_id, {"feature": item.feature, "by_step": defaultdict(list)})
        feature["by_step"][item.step_id].append(item)

    def cell_item(item):
        state = item.issue.state
        state_id = str(item.issue.state_id) if item.issue.state_id else None
        team_id = str(item.team_id) if item.team_id else None
        since = item.issue.state_changed_at or item.issue.created_at
        days = (now - since).days if since else 0
        group = state.group if state else BACKLOG
        return {
            "issue_id": str(item.issue_id),
            "sequence_id": item.issue.sequence_id,
            "name": item.issue.name,
            "team_name": item.team.name if item.team else "",
            "state_name": state.name if state else "",
            "state_group": group,
            "label": labels.get((team_id, state_id)) or (state.name if state else ""),
            "assignee_ids": assignees.get(str(item.issue_id), []),
            "rework_count": item.rework_count,
            "days_in_state": days,
            "stuck": group not in (BACKLOG, *FINISHED) and days >= STUCK_DAYS,
        }

    result = []
    for entry in features.values():
        feature = entry["feature"]
        cells = []
        for step in steps:
            mine = entry["by_step"].get(step.id, [])
            waits = [names[other.id] for other in step.after.all() if other.id in names]
            cells.append(
                {
                    "step_id": str(step.id),
                    "status": _step_status(mine) if mine else "none",
                    "waits_for": waits,
                    "items": [cell_item(item) for item in mine],
                }
            )
        current = [steps[index].name for index, cell in enumerate(cells) if cell["status"] == "now"]
        result.append(
            {
                "id": str(feature.id),
                "sequence_id": feature.sequence_id,
                "name": feature.name,
                "state_name": feature.state.name if feature.state_id else "",
                "state_group": feature.state.group if feature.state_id else BACKLOG,
                "target_date": feature.target_date.isoformat() if feature.target_date else None,
                "current_steps": current,
                "done": sum(1 for cell in cells if cell["status"] == "done"),
                "total": sum(1 for cell in cells if cell["status"] != "none"),
                "cells": cells,
            }
        )
    return {
        "enabled": project.workflow_view,
        "project_identifier": project.identifier,
        "stuck_days": STUCK_DAYS,
        "steps": [
            {
                "id": str(step.id),
                "name": step.name,
                "team_names": [t.name for t in step.teams.all() if t.deleted_at is None],
            }
            for step in steps
        ],
        "features": result,
    }
