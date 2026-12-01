"""
The dashboard's Overview, in one request: the portfolio's health and the figures behind each of its widgets (the
headline, the four counters, portfolio health, the pipeline, remaining work, where to focus, the delivery race,
overdue aging, on hold, teamspaces, the workforce and allocation). Everything is counted over the projects the person
can see, with the same rules as the rest of the dashboard.

A project's health (`health` in executive_dashboard): not started (nothing done or under way), completed (no work
left) or active; an active project is off track with 3 or more overdue work items, at risk with 1 or 2, else on track.
"""

# Python imports
from collections import defaultdict

# Django imports
from django.db.models import Count
from django.utils import timezone

# Module imports
from plane.db.models import (
    IssueAssignee,
    Project,
    ProjectMember,
    ProjectTeam,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.db.models.state import StateGroup
from plane.utils.executive_dashboard import (
    DONE_GROUPS,
    MEMBER,
    empty_stats,
    grouped_stats,
    health,
    on_hold_overview,
    overdue_overview,
    visible_project_ids,
    work_items,
)

OFF_TRACK_FROM = 3


def project_group(stats):
    """not_started, completed, off_track, at_risk or on_track."""
    status = health(stats)
    if status != "in_progress":
        return status
    if stats["overdue"] >= OFF_TRACK_FROM:
        return "off_track"
    if stats["overdue"] > 0:
        return "at_risk"
    return "on_track"


def _projects(project_ids):
    stats = grouped_stats(work_items(project_id__in=project_ids), "project_id")
    people = dict(
        ProjectMember.objects.filter(project_id__in=project_ids, is_active=True, role__gte=MEMBER, member__is_bot=False)
        .values("project_id")
        .annotate(total=Count("member_id", distinct=True))
        .values_list("project_id", "total")
    )
    teamspaces = dict(
        ProjectTeam.objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(total=Count("id"))
        .values_list("project_id", "total")
    )
    rows = []
    for project in Project.objects.filter(id__in=project_ids).order_by("name"):
        project_stats = stats.get(project.id) or empty_stats()
        rows.append(
            {
                "id": str(project.id),
                "name": project.name,
                "identifier": project.identifier,
                "logo_props": project.logo_props,
                "group": project_group(project_stats),
                "total": project_stats["total"],
                "completed": project_stats["completed"],
                "in_progress": project_stats["in_progress"],
                "open": project_stats["remaining"],
                "overdue": project_stats["overdue"],
                "completion": project_stats["completion"],
                "people": people.get(project.id, 0),
                "teamspaces": teamspaces.get(project.id, 0),
            }
        )
    return rows


def _people(workspace, project_ids):
    """Who works here, who has work under way now, and the people per level."""
    from plane.utils.deadlines.metrics import organization_overview

    organization = organization_overview(workspace.id)
    levels = {level["key"]: level["count"] for level in organization["categories"]}
    members = set(organization["member_ids"])
    # contributing now: assigned to work that is under way (started, not done) in a visible project
    contributing = {
        str(user_id)
        for user_id in IssueAssignee.objects.filter(
            deleted_at__isnull=True,
            issue__deleted_at__isnull=True,
            issue__project_id__in=project_ids,
            issue__state__group=StateGroup.STARTED.value,
        ).values_list("assignee_id", flat=True)
    } & members
    return {
        "total": organization["total_employees"],
        "contributing": len(contributing),
        "developers": levels.get("developers", 0),
        "directors": levels.get("directors", 0),
        "ctos": levels.get("ctos", 0),
        "team_leads": levels.get("team_leads", 0),
    }


def _teamspaces(workspace):
    """Each teamspace's people and its leads (the leads of its project teamspaces), biggest first."""
    from plane.db.models import GlobalTeam, GlobalTeamMember

    members = defaultdict(set)
    for team_id, member_id in GlobalTeamMember.objects.filter(workspace=workspace).values_list("team_id", "member_id"):
        members[team_id].add(member_id)
    leads = defaultdict(set)
    for team_id, lead_id in ProjectTeam.objects.filter(
        workspace=workspace, global_team__isnull=False, leads__isnull=False
    ).values_list("global_team_id", "leads"):
        leads[team_id].add(lead_id)
    rows = [
        {"id": str(team.id), "name": team.name, "people": len(members[team.id]), "leads": len(leads[team.id])}
        for team in GlobalTeam.objects.filter(workspace=workspace)
    ]
    return sorted(rows, key=lambda row: (-row["people"], row["name"].lower()))


def _waiting(user, workspace):
    """What waits on the person: delay cases to decide, and (for admins) workspace invites not answered yet."""
    from plane.utils.deadlines import access

    approvals = access.waiting_on(workspace.id, user.id).count()
    is_admin = WorkspaceMember.objects.filter(workspace=workspace, member=user, role=20, is_active=True).exists()
    invites = (
        WorkspaceMemberInvite.objects.filter(workspace=workspace, accepted=False, responded_at__isnull=True).count()
        if is_admin
        else 0
    )
    return {"approvals": approvals, "invites": invites}


def portfolio_overview(user, workspace):
    project_ids = visible_project_ids(user, workspace)
    projects = _projects(project_ids)
    counts = defaultdict(int)
    for project in projects:
        counts[project["group"]] += 1
    active = counts["off_track"] + counts["at_risk"] + counts["on_track"]

    all_items = work_items(project_id__in=project_ids).exclude(state__group=StateGroup.CANCELLED.value)
    total = all_items.count()
    completed = all_items.filter(state__group=StateGroup.COMPLETED.value).count()
    in_progress = all_items.filter(state__group=StateGroup.STARTED.value).count()

    overdue = overdue_overview(user, workspace)
    on_hold = on_hold_overview(user, workspace)
    open_items = all_items.exclude(state__group__in=DONE_GROUPS).count()

    return {
        "updated_at": timezone.now(),
        "projects": projects,
        "counts": {
            "total": len(projects),
            "active": active,
            "off_track": counts["off_track"],
            "at_risk": counts["at_risk"],
            "on_track": counts["on_track"],
            "completed": counts["completed"],
            "not_started": counts["not_started"],
        },
        "work": {
            "total": total,
            "started": in_progress + completed,
            "in_progress": in_progress,
            "completed": completed,
            "open": open_items,
        },
        "overdue": {"total": overdue["total"], "buckets": overdue["buckets"]},
        "on_hold": {"total": on_hold["total"], "counts": on_hold["counts"]},
        "people": _people(workspace, project_ids),
        "teamspaces": _teamspaces(workspace),
        "waiting": _waiting(user, workspace),
    }
