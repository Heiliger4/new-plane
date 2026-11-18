# Python imports
from collections import defaultdict
from datetime import timedelta

import pytz

# Django imports
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.estimate_scale import current_points, level_points
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Cycle, CycleIssue, IssueAssignee, IssueLabel, State
from plane.utils.timezone_converter import user_timezone_converter

from .. import BaseAPIView
from .helpers import get_project_team, team_issue_ids, team_member_ids

STATE_GROUPS = ["backlog", "unstarted", "started", "on_hold", "completed", "cancelled"]
CYCLE_FIELDS = [
    "id",
    "name",
    "description",
    "start_date",
    "end_date",
    "owned_by_id",
    "logo_props",
    "project_id",
    "workspace_id",
    "sort_order",
]


def cycle_status(cycle, now):
    start_date, end_date = cycle["start_date"], cycle["end_date"]
    if start_date is None and end_date is None:
        return "DRAFT"
    if start_date and end_date and start_date <= now <= end_date:
        return "CURRENT"
    if start_date and start_date > now:
        return "UPCOMING"
    if end_date and end_date < now:
        return "COMPLETED"
    return "DRAFT"


def active_cycle_issues(cycle_ids):
    """Cycle membership rows for active (non archived, non draft, non deleted) work items."""
    return CycleIssue.objects.filter(
        cycle_id__in=cycle_ids,
        issue__deleted_at__isnull=True,
        issue__archived_at__isnull=True,
        issue__is_draft=False,
    ).exclude(issue__state__group="triage")


def empty_metrics():
    return {
        "total_issues": 0,
        "project_total_issues": 0,
        **{f"{group}_issues": 0 for group in STATE_GROUPS},
        "total_estimate_points": 0.0,
        "completed_estimate_points": 0.0,
        "progress": 0,
        "burndown": [],
        "ideal_pending_today": None,
        "trailing_by": None,
    }


def compute_team_cycle_metrics(team, cycle_ids):
    """
    Metrics per cycle computed ONLY from work items assigned to teamspace members.
    `project_total_issues` is kept alongside so the UI can show "14 of 34" context, but no
    team metric (totals, state groups, estimates, progress) ever includes non-team work items.
    """
    metrics = {cycle_id: empty_metrics() for cycle_id in cycle_ids}
    completions = defaultdict(list)
    if not cycle_ids:
        return metrics, completions

    for cycle_id, _issue_id in active_cycle_issues(cycle_ids).values_list("cycle_id", "issue_id"):
        metrics[cycle_id]["project_total_issues"] += 1

    rows = (
        active_cycle_issues(cycle_ids)
        .filter(issue_id__in=team_issue_ids(team))
        .values_list(
            "cycle_id",
            "issue__state__group",
            "issue__estimate_point__key",
            "issue__completed_at",
        )
    )
    # Estimates add up as the workspace's KPI points (plane.utils.estimate_scale)
    level_values = current_points(team.workspace_id)
    for cycle_id, state_group, estimate_key, completed_at in rows:
        cycle_metrics = metrics[cycle_id]
        if state_group == "completed" and completed_at:
            completions[cycle_id].append(completed_at)
        cycle_metrics["total_issues"] += 1
        if state_group in STATE_GROUPS:
            cycle_metrics[f"{state_group}_issues"] += 1
        if estimate_key is not None:
            points = level_points(level_values, estimate_key)
            cycle_metrics["total_estimate_points"] += points
            if state_group == "completed":
                cycle_metrics["completed_estimate_points"] += points

    for cycle_metrics in metrics.values():
        # Cancelled work items do not count against progress, matching the project cycle progress.
        countable = cycle_metrics["total_issues"] - cycle_metrics["cancelled_issues"]
        cycle_metrics["progress"] = round(cycle_metrics["completed_issues"] * 100 / countable) if countable > 0 else 0
    return metrics, completions


def team_burndown(cycle, cycle_metrics, completed_at_list, project_tz):
    """
    Burn-down of the team's (non-cancelled) cycle scope: pending per day from the cycle start until today,
    next to the ideal straight line to zero at the cycle end.
    Uses the scope as it is now; scope changes during the cycle are not replayed.
    """
    if not cycle["start_date"] or not cycle["end_date"]:
        return [], None, None
    start = cycle["start_date"].astimezone(project_tz).date()
    end = cycle["end_date"].astimezone(project_tz).date()
    if end < start:
        return [], None, None
    today = timezone.now().astimezone(project_tz).date()
    scope = cycle_metrics["total_issues"] - cycle_metrics["cancelled_issues"]
    completed_days = sorted(value.astimezone(project_tz).date() for value in completed_at_list)
    total_days = (end - start).days
    points = []
    ideal_today = None
    for offset in range(total_days + 1):
        day = start + timedelta(days=offset)
        ideal = round(scope * (1 - offset / total_days), 2) if total_days else 0
        pending = None
        if day <= today:
            pending = scope - sum(1 for completed_day in completed_days if completed_day <= day)
        if day == today:
            ideal_today = ideal
        points.append({"date": day.isoformat(), "pending": pending, "ideal": ideal})
    trailing_by = None
    if ideal_today is not None:
        pending_today = scope - cycle_metrics["completed_issues"]
        trailing_by = round(pending_today - ideal_today)
    return points, ideal_today, trailing_by


def serialize_cycles(team, cycles):
    cycles = list(cycles.values(*CYCLE_FIELDS))
    metrics, completions = compute_team_cycle_metrics(team, [cycle["id"] for cycle in cycles])
    now = timezone.now()
    project_tz = pytz.timezone(team.project.timezone)
    for cycle in cycles:
        cycle["status"] = cycle_status(cycle, now)
        cycle.update(metrics[cycle["id"]])
        cycle["burndown"], cycle["ideal_pending_today"], cycle["trailing_by"] = team_burndown(
            cycle, metrics[cycle["id"]], completions[cycle["id"]], project_tz
        )
    return user_timezone_converter(cycles, ["start_date", "end_date"], team.project.timezone)


class ProjectTeamCycleEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id, cycle_id=None):
        team = get_project_team(slug, project_id, team_id)
        cycles = Cycle.objects.filter(project_id=project_id, workspace__slug=slug, archived_at__isnull=True)

        if cycle_id is None:
            cycles = cycles.order_by("-start_date", "name")
            return Response(serialize_cycles(team, cycles), status=status.HTTP_200_OK)

        get_object_or_404(cycles, pk=cycle_id)
        data = serialize_cycles(team, cycles.filter(pk=cycle_id))[0]
        data["distribution"] = self.get_distribution(team, cycle_id)
        return Response(data, status=status.HTTP_200_OK)

    def get_distribution(self, team, cycle_id):
        team_issue_rows = list(
            active_cycle_issues([cycle_id])
            .filter(issue_id__in=team_issue_ids(team))
            .values(
                "issue_id",
                "issue__name",
                "issue__sequence_id",
                "issue__priority",
                "issue__state_id",
                "issue__state__group",
                "issue__target_date",
                "issue__start_date",
                "issue__estimate_point__value",
            )
        )
        issue_ids = [row["issue_id"] for row in team_issue_rows]
        state_group_by_issue = {row["issue_id"]: row["issue__state__group"] for row in team_issue_rows}

        # states
        state_counts = defaultdict(int)
        for row in team_issue_rows:
            state_counts[row["issue__state_id"]] += 1
        states = [
            {**state, "id": str(state["id"]), "count": state_counts[state["id"]]}
            for state in State.objects.filter(id__in=state_counts.keys()).values(
                "id", "name", "color", "group", "sequence"
            )
        ]
        states.sort(
            key=lambda state: (
                STATE_GROUPS.index(state["group"]) if state["group"] in STATE_GROUPS else 99,
                state["sequence"],
            )
        )

        # assignees: only teamspace members, so other assignees on shared work items are not reported
        member_ids = set(team_member_ids(team))
        assignee_totals = defaultdict(lambda: {"total": 0, "completed": 0})
        assignee_ids_by_issue = defaultdict(list)
        for issue_id, assignee_id in IssueAssignee.objects.filter(issue_id__in=issue_ids).values_list(
            "issue_id", "assignee_id"
        ):
            assignee_ids_by_issue[issue_id].append(str(assignee_id))
            if assignee_id in member_ids:
                assignee_totals[assignee_id]["total"] += 1
                if state_group_by_issue.get(issue_id) == "completed":
                    assignee_totals[assignee_id]["completed"] += 1

        # labels
        label_totals = {}
        for issue_id, label_id, name, color in IssueLabel.objects.filter(issue_id__in=issue_ids).values_list(
            "issue_id", "label_id", "label__name", "label__color"
        ):
            entry = label_totals.setdefault(
                label_id, {"label_id": str(label_id), "name": name, "color": color, "total": 0, "completed": 0}
            )
            entry["total"] += 1
            if state_group_by_issue.get(issue_id) == "completed":
                entry["completed"] += 1

        return {
            "state_groups": {
                group: sum(1 for row in team_issue_rows if row["issue__state__group"] == group)
                for group in STATE_GROUPS
            },
            "states": states,
            "assignees": [
                {"assignee_id": str(assignee_id), **totals} for assignee_id, totals in assignee_totals.items()
            ],
            "labels": sorted(label_totals.values(), key=lambda label: -label["total"]),
            "work_items": [
                {
                    "id": str(row["issue_id"]),
                    "name": row["issue__name"],
                    "sequence_id": row["issue__sequence_id"],
                    "priority": row["issue__priority"],
                    "state_id": str(row["issue__state_id"]) if row["issue__state_id"] else None,
                    "state_group": row["issue__state__group"],
                    "start_date": row["issue__start_date"],
                    "target_date": row["issue__target_date"],
                    "estimate_point": row["issue__estimate_point__value"],
                    "assignee_ids": assignee_ids_by_issue.get(row["issue_id"], []),
                }
                for row in team_issue_rows
            ],
        }
