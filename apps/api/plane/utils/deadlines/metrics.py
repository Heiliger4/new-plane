"""
Deadline metrics for the dashboard: on-time delivery against approved deadlines, overdue work, delay cases by step and
outcome, and how long approvers take, per person, teamspace and project. Live queries: always up to date.
"""

# Python imports
from collections import defaultdict
from datetime import timedelta

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import (
    DelayCase,
    DelayDecision,
    DelayDecisionKind,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    OPEN_CASE_STATUSES,
    Project,
    ProjectTeam,
    ProjectTeamMember,
    WorkItemDeadline,
    WorkStretch,
    WorkStretchKind,
    DeadlineChangeStatus,
)

from . import roles
from .settings import today

WINDOW_DAYS = 90
CLOSED_GROUPS = ("completed", "cancelled")


def _approved_deadlines(issue_ids):
    """{issue id: approved deadline} for work items with a recorded due date history (the rest use their due date)."""
    rows = (
        WorkItemDeadline.objects.filter(issue_id__in=issue_ids)
        .order_by("issue_id", "-created_at")
        .values("issue_id", "status", "target_date", "previous_date")
    )
    by_issue = defaultdict(list)
    for row in rows:
        by_issue[row["issue_id"]].append(row)
    result = {}
    for issue_id, changes in by_issue.items():
        approved = next((c for c in changes if c["status"] == DeadlineChangeStatus.APPROVED), None)
        result[issue_id] = approved["target_date"] if approved else changes[-1]["previous_date"]
    return result


def _rate(on_time, total):
    return round(100 * on_time / total) if total else None


def deadline_metrics(workspace_id, project_ids=None):
    """The metrics for the dashboard, for the projects the viewer oversees (all when project_ids is None)."""
    now = timezone.now()
    on_day = today()
    since = now - timedelta(days=WINDOW_DAYS)
    items = Issue.issue_objects.filter(workspace_id=workspace_id)
    cases = DelayCase.objects.filter(workspace_id=workspace_id)
    if project_ids is not None:
        items = items.filter(project_id__in=project_ids)
        cases = cases.filter(project_id__in=project_ids)

    # delivered in the last 90 days, against their approved deadline
    delivered = list(
        items.filter(state__group="completed", completed_at__gte=since)
        .exclude(target_date__isnull=True, deadline_changes__isnull=True)
        .values("id", "project_id", "target_date", "completed_at")
        .distinct()
    )
    deadlines = _approved_deadlines([row["id"] for row in delivered])
    assignees = defaultdict(set)
    for issue_id, user_id in IssueAssignee.objects.filter(
        issue_id__in=[row["id"] for row in delivered], deleted_at__isnull=True
    ).values_list("issue_id", "assignee_id"):
        assignees[issue_id].add(str(user_id))

    team_of = defaultdict(set)  # (project id, user id) -> teamspace names
    for project_id, member_id, name in ProjectTeamMember.objects.filter(
        workspace_id=workspace_id, deleted_at__isnull=True, team__deleted_at__isnull=True
    ).values_list("project_id", "member_id", "team__name"):
        team_of[(project_id, str(member_id))].add(name)

    def bucket():
        return {
            "delivered": 0,
            "on_time": 0,
            "late": 0,
            "open_cases": 0,
            "justified": 0,
            "unjustified": 0,
            "days_late": 0,
            "sent_back": 0,
        }

    totals = bucket()
    per_person = defaultdict(bucket)
    per_team = defaultdict(bucket)
    per_project = defaultdict(bucket)
    for row in delivered:
        deadline = deadlines.get(row["id"], row["target_date"])
        if deadline is None:
            continue
        on_time = timezone.localtime(row["completed_at"]).date() <= deadline
        targets = [totals, per_project[row["project_id"]]]
        for user_id in assignees[row["id"]]:
            targets.append(per_person[user_id])
            for team in team_of[(row["project_id"], user_id)]:
                targets.append(per_team[team])
        for target in targets:
            target["delivered"] += 1
            target["on_time" if on_time else "late"] += 1

    # each stretch handed on (to QA, back for rework) counts for the people who had it, like a delivery; a
    # send-back counts for the people it goes back to
    stretch_rows = WorkStretch.objects.filter(workspace_id=workspace_id, created_at__gte=since)
    if project_ids is not None:
        stretch_rows = stretch_rows.filter(project_id__in=project_ids)

    def person_targets(project_id, user_id):
        return [per_person[user_id], *(per_team[team] for team in team_of[(project_id, user_id)])]

    for row in stretch_rows.values("project_id", "kind", "previous_assignee_ids", "assignee_ids", "previous_on_time"):
        if row["previous_on_time"] is not None:
            for user_id in {str(user_id) for user_id in row["previous_assignee_ids"] or []}:
                for target in person_targets(row["project_id"], user_id):
                    target["delivered"] += 1
                    target["on_time" if row["previous_on_time"] else "late"] += 1
        if row["kind"] == WorkStretchKind.SEND_BACK:
            totals["sent_back"] += 1
            per_project[row["project_id"]]["sent_back"] += 1
            for user_id in {str(user_id) for user_id in row["assignee_ids"] or []}:
                for target in person_targets(row["project_id"], user_id):
                    target["sent_back"] += 1

    case_rows = list(cases.filter(created_at__gte=since).values("developer_id", "project_id", "status", "days_late"))
    for row in case_rows:
        developer = str(row["developer_id"]) if row["developer_id"] else None
        targets = [totals, per_project[row["project_id"]]]
        if developer:
            targets.append(per_person[developer])
            for team in team_of[(row["project_id"], developer)]:
                targets.append(per_team[team])
        for target in targets:
            if row["status"] in OPEN_CASE_STATUSES:
                target["open_cases"] += 1
            elif row["status"] == "approved":
                target["justified"] += 1
            elif row["status"] == "rejected":
                target["unjustified"] += 1
            target["days_late"] += row["days_late"]

    overdue = items.exclude(state__group__in=CLOSED_GROUPS).filter(target_date__lt=on_day).count()
    by_step = defaultdict(int)
    for status in cases.filter(status__in=OPEN_CASE_STATUSES).values_list("status", flat=True):
        by_step[status] += 1

    # approver turnaround: hours from a step starting (the previous row) to the decision
    decisions = list(
        DelayDecision.objects.filter(case__in=cases, created_at__gte=since)
        .order_by("case_id", "created_at")
        .values("case_id", "decision", "actor_id", "actor_name", "created_at")
    )
    turnaround = defaultdict(list)
    previous = {}
    for row in decisions:
        before = previous.get(row["case_id"])
        if (
            before
            and row["actor_id"]
            and row["decision"]
            in (
                DelayDecisionKind.APPROVED,
                DelayDecisionKind.RETURNED,
                DelayDecisionKind.REJECTED,
            )
        ):
            hours = (row["created_at"] - before).total_seconds() / 3600
            turnaround[(str(row["actor_id"]), row["actor_name"])].append(hours)
        previous[row["case_id"]] = row["created_at"]

    names = {str(user.id): roles.display_name(user) for user in _users(per_person.keys())}
    projects = dict(Project.objects.filter(id__in=per_project.keys()).values_list("id", "name"))

    def finish(stats):
        decided = stats["justified"] + stats["unjustified"]
        return {
            **stats,
            "on_time_rate": _rate(stats["on_time"], stats["delivered"]),
            "average_days_late": round(stats["days_late"] / (decided + stats["open_cases"]), 1)
            if decided + stats["open_cases"]
            else 0,
        }

    return {
        "window_days": WINDOW_DAYS,
        "totals": {**finish(totals), "overdue_now": overdue},
        "cases_by_step": dict(by_step),
        "by_person": sorted(
            [{"id": key, "name": names.get(key, ""), **finish(value)} for key, value in per_person.items()],
            key=lambda row: (row["on_time_rate"] if row["on_time_rate"] is not None else 101, row["name"]),
        ),
        "by_teamspace": sorted(
            [{"name": key, **finish(value)} for key, value in per_team.items()], key=lambda row: row["name"]
        ),
        "by_project": sorted(
            [{"id": str(key), "name": projects.get(key, ""), **finish(value)} for key, value in per_project.items()],
            key=lambda row: row["name"],
        ),
        "approver_turnaround": sorted(
            [
                {
                    "id": key[0],
                    "name": key[1],
                    "decisions": len(hours),
                    "average_hours": round(sum(hours) / len(hours), 1),
                }
                for key, hours in turnaround.items()
            ],
            key=lambda row: -row["average_hours"],
        ),
    }


def _users(ids):
    from plane.db.models import User

    return User.objects.filter(id__in=list(ids))


def organization_overview(workspace_id):
    """
    The organisation cards: everyone, and the people per level (Directors, CTOs, Team Leads, Developers), each with
    their ids so a card opens its list.
    """
    from plane.db.models import WorkspaceMember
    from plane.utils.directors import director_ids

    rows = list(
        WorkspaceMember.objects.filter(
            workspace_id=workspace_id, is_active=True, member__is_bot=False, role__gte=15
        ).values_list("member_id", "role")
    )
    members = {str(member_id) for member_id, _ in rows}
    # developers come from the people whose workspace role is Member (admins and named roles are management)
    plain_members = {str(member_id) for member_id, role in rows if role == 15}
    teamspace_directors = {
        str(user_id)
        for user_id in ProjectTeam.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True).values_list(
            "directors", flat=True
        )
        if user_id
    }
    directors = (set(director_ids(workspace_id)) | teamspace_directors) & members
    ctos = {
        str(user_id)
        for user_id in Project.objects.filter(workspace_id=workspace_id, archived_at__isnull=True).values_list(
            "ctos", flat=True
        )
        if user_id
    } & members
    leads = {
        str(user_id)
        for user_id in ProjectTeam.objects.filter(workspace_id=workspace_id, deleted_at__isnull=True).values_list(
            "leads", flat=True
        )
        if user_id
    } & members
    developers = plain_members - directors - ctos - leads
    # what the lists show next to people instead of "Developer" and "Team Lead": the teamspaces they are in, and the
    # teamspaces they lead ("Backend Team Lead")
    teamspaces = defaultdict(set)
    for member_id, name in GlobalTeamMember.objects.filter(
        workspace_id=workspace_id, team__deleted_at__isnull=True
    ).values_list("member_id", "team__name"):
        teamspaces[str(member_id)].add(name)
    led = defaultdict(set)
    for lead_id, name, global_name in ProjectTeam.objects.filter(
        workspace_id=workspace_id, deleted_at__isnull=True, leads__isnull=False
    ).values_list("leads", "name", "global_team__name"):
        led[str(lead_id)].add(global_name or name)
    levels = [
        {"key": "directors", "label": "Directors", "member_ids": sorted(directors)},
        {"key": "ctos", "label": "Chiefs / CTOs", "member_ids": sorted(ctos)},
        {"key": "team_leads", "label": "Team Leads", "member_ids": sorted(leads)},
        {"key": "developers", "label": "Developers", "member_ids": sorted(developers)},
    ]
    return {
        "total_employees": len(members),
        "member_ids": sorted(members),
        "levels": len(levels),
        "categories": [{**level, "count": len(level["member_ids"])} for level in levels],
        "teamspaces": {member_id: sorted(names, key=str.lower) for member_id, names in teamspaces.items()},
        "led_teamspaces": {member_id: sorted(names, key=str.lower) for member_id, names in led.items()},
    }
