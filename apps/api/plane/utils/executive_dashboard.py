"""
Read-only aggregations for the Executive Dashboard. Every figure comes from the built-in work items,
sprints (cycles), modules and teamspaces, and is limited to what the viewer can already see in Eaglelion.

Counting rules, used everywhere:
- A work item counts when it is not a draft, not deleted and not in triage. Archived items still count
  (Eaglelion archives completed work automatically).
- Cancelled items are reported separately and are not part of "total" or the completion percentage.
- Completion % = completed / total × 100, or None when total is 0 (shown as "no data", never 0%).
- Overdue = has a due date before today and is not completed or cancelled.
- Blocked = has an unfinished "blocked by" relation.
- On hold = in one of the three built-in On Hold states (found by their system_key, never by name).
"""

# Python imports
from collections import defaultdict

# Django imports
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

# Module imports
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Cycle,
    CycleIssue,
    Issue,
    IssueAssignee,
    IssueRelation,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkspaceMember,
)
from plane.db.models.state import StateGroup

ADMIN, MEMBER, GUEST = 20, 15, 5
DONE_GROUPS = (StateGroup.COMPLETED.value, StateGroup.CANCELLED.value)
# the built-in On Hold states every project has, in the order the dashboard shows them
ON_HOLD_KEYS = ("internal_on_hold", "third_party_on_hold", "parked")


# ---------------------------------------------------------------- visibility


def visible_project_ids(user, workspace):
    """
    Projects whose work the viewer may see in aggregate: active, non-archived projects they are an active
    member of. Guests only count when the project lets guests see all features, as in Eaglelion itself.
    """
    memberships = ProjectMember.objects.filter(
        member=user,
        workspace=workspace,
        is_active=True,
        project__archived_at__isnull=True,
        project__deleted_at__isnull=True,
    ).values_list("project_id", "role", "project__guest_view_all_features")
    return [
        project_id
        for project_id, role, guests_see_all in memberships
        if role >= MEMBER or (role == GUEST and guests_see_all)
    ]


def visible_teamspaces(user, workspace):
    """Teamspaces in projects where the viewer is a non-guest member (the same rule as the teamspace pages)."""
    project_ids = ProjectMember.objects.filter(
        member=user,
        workspace=workspace,
        is_active=True,
        role__gte=MEMBER,
        project__archived_at__isnull=True,
        project__deleted_at__isnull=True,
        project__teamspace_view=True,
    ).values("project_id")
    return ProjectTeam.objects.filter(workspace=workspace, project_id__in=project_ids).select_related("project")


# ---------------------------------------------------------------- counting


def work_items(**filters):
    return Issue.objects.filter(is_draft=False, **filters).exclude(state__group=StateGroup.TRIAGE.value)


def blocked_condition(outer="pk"):
    return Exists(
        IssueRelation.objects.filter(
            issue_id=OuterRef(outer),
            relation_type="blocked_by",
            deleted_at__isnull=True,
            related_issue__deleted_at__isnull=True,
        ).exclude(related_issue__state__group__in=DONE_GROUPS)
    )


def stats_aggregates(prefix=""):
    """Counts over work items; `prefix` reaches the item from a link row (e.g. "issue__" from CycleIssue)."""
    today = timezone.localdate()
    item_id = f"{prefix}id"
    group = f"{prefix}state__group"
    open_item = ~Q(**{f"{group}__in": DONE_GROUPS})
    return {
        "all": Count(item_id, distinct=True),
        "cancelled": Count(item_id, distinct=True, filter=Q(**{group: StateGroup.CANCELLED.value})),
        "completed": Count(item_id, distinct=True, filter=Q(**{group: StateGroup.COMPLETED.value})),
        "in_progress": Count(item_id, distinct=True, filter=Q(**{group: StateGroup.STARTED.value})),
        "not_started": Count(
            item_id,
            distinct=True,
            filter=Q(**{f"{group}__in": (StateGroup.BACKLOG.value, StateGroup.UNSTARTED.value)}),
        ),
        "overdue": Count(item_id, distinct=True, filter=Q(**{f"{prefix}target_date__lt": today}) & open_item),
        "blocked": Count(item_id, distinct=True, filter=Q(is_blocked=True) & open_item),
    }


def percentage(completed, total):
    return None if not total else round(completed / total * 100, 1)


def finish_stats(raw):
    total = raw["all"] - raw["cancelled"]
    return {
        "total": total,
        "completed": raw["completed"],
        "in_progress": raw["in_progress"],
        "not_started": raw["not_started"],
        "remaining": total - raw["completed"],
        "cancelled": raw["cancelled"],
        "overdue": raw["overdue"],
        "blocked": raw["blocked"],
        "completion": percentage(raw["completed"], total),
    }


def empty_raw():
    return {"all": 0, "cancelled": 0, "completed": 0, "in_progress": 0, "not_started": 0, "overdue": 0, "blocked": 0}


def grouped_stats(queryset, group_field, prefix="", outer="pk"):
    """
    {group value: stats}. `queryset` is either work items (group by e.g. "project_id") or link rows such as
    CycleIssue / ModuleIssue / IssueAssignee with prefix="issue__" and outer="issue_id", so each item is
    counted once per group and never multiplied by joins.
    """
    rows = (
        queryset.annotate(is_blocked=blocked_condition(outer))
        .values(group_field)
        .annotate(**stats_aggregates(prefix))
        .order_by()
    )
    return {row[group_field]: finish_stats(row) for row in rows}


def single_stats(queryset):
    raw = queryset.annotate(is_blocked=blocked_condition()).aggregate(**stats_aggregates())
    return finish_stats({key: value or 0 for key, value in raw.items()})


def empty_stats():
    return finish_stats(empty_raw())


def unassigned_items(queryset):
    return queryset.filter(~Exists(IssueAssignee.objects.filter(issue_id=OuterRef("pk"), deleted_at__isnull=True)))


# ---------------------------------------------------------------- sprints & modules


def cycle_status(cycle, now=None):
    now = now or timezone.now()
    if not cycle.start_date or not cycle.end_date:
        return "draft"
    if cycle.end_date < now:
        return "completed"
    if cycle.start_date > now:
        return "upcoming"
    return "current"


def cycle_items(cycle_ids):
    return work_items(
        id__in=CycleIssue.objects.filter(cycle_id__in=cycle_ids, deleted_at__isnull=True).values("issue_id")
    )


def module_items(module_ids):
    return work_items(
        id__in=ModuleIssue.objects.filter(module_id__in=module_ids, deleted_at__isnull=True).values("issue_id")
    )


def cycle_stats_by_id(cycle_ids):
    links = CycleIssue.objects.filter(cycle_id__in=cycle_ids, deleted_at__isnull=True, issue__in=work_items())
    return grouped_stats(links, "cycle_id", prefix="issue__", outer="issue_id")


def module_stats_by_id(module_ids):
    links = ModuleIssue.objects.filter(module_id__in=module_ids, deleted_at__isnull=True, issue__in=work_items())
    return grouped_stats(links, "module_id", prefix="issue__", outer="issue_id")


def serialize_cycle(cycle, stats, now=None):
    return {
        "id": str(cycle.id),
        "name": cycle.name,
        "status": cycle_status(cycle, now),
        "start_date": cycle.start_date,
        "end_date": cycle.end_date,
        "stats": stats or empty_stats(),
    }


def serialize_module(module, stats):
    return {
        "id": str(module.id),
        "name": module.name,
        "status": module.status,
        "start_date": module.start_date,
        "target_date": module.target_date,
        "lead_id": str(module.lead_id) if module.lead_id else None,
        "stats": stats or empty_stats(),
    }


def project_cycles(project_ids):
    return Cycle.objects.filter(project_id__in=project_ids, archived_at__isnull=True).order_by("-start_date", "name")


def project_modules(project_ids):
    return Module.objects.filter(project_id__in=project_ids, archived_at__isnull=True).order_by("sort_order", "name")


def health(stats):
    """
    A project's status, derived from its work (Eaglelion projects have no status field): not_started (nothing
    done or under way yet), in_progress, or completed. Overdue and blocked work is reported alongside,
    not as a status.
    """
    if not stats["total"] or (stats["completed"] == 0 and stats["in_progress"] == 0):
        return "not_started"
    if stats["remaining"] == 0:
        return "completed"
    return "in_progress"


def sprint_summary(sprints):
    """Sprints delivered so far out of all dated sprints."""
    dated = [sprint for sprint in sprints if sprint["status"] != "draft"]
    return {
        "completed": sum(1 for sprint in dated if sprint["status"] == "completed"),
        "total": len(dated),
    }


# ---------------------------------------------------------------- overview


def project_overview(user, workspace):
    project_ids = visible_project_ids(user, workspace)
    projects = list(Project.objects.filter(id__in=project_ids).order_by("name"))
    stats = grouped_stats(work_items(project_id__in=project_ids), "project_id")
    now = timezone.now()

    cycles = list(project_cycles(project_ids))
    cycle_stats = cycle_stats_by_id([cycle.id for cycle in cycles])
    cycles_by_project = defaultdict(list)
    for cycle in cycles:
        cycles_by_project[cycle.project_id].append(serialize_cycle(cycle, cycle_stats.get(cycle.id), now))

    modules = list(project_modules(project_ids))
    module_stats = module_stats_by_id([module.id for module in modules])
    modules_by_project = defaultdict(list)
    for module in modules:
        modules_by_project[module.project_id].append(serialize_module(module, module_stats.get(module.id)))

    team_counts = dict(
        ProjectTeam.objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(total=Count("id"))
        .values_list("project_id", "total")
    )
    people_counts = dict(
        ProjectMember.objects.filter(project_id__in=project_ids, is_active=True, role__gte=MEMBER, member__is_bot=False)
        .values("project_id")
        .annotate(total=Count("member_id", distinct=True))
        .values_list("project_id", "total")
    )

    rows = []
    for project in projects:
        project_stats = stats.get(project.id) or empty_stats()
        project_cycles_list = cycles_by_project.get(project.id, [])
        current = [cycle for cycle in project_cycles_list if cycle["status"] == "current"]
        upcoming = sorted(
            (cycle for cycle in project_cycles_list if cycle["status"] == "upcoming"),
            key=lambda cycle: cycle["start_date"],
        )
        rows.append(
            {
                "id": str(project.id),
                "name": project.name,
                "identifier": project.identifier,
                "logo_props": project.logo_props,
                "project_lead_id": str(project.project_lead_id) if project.project_lead_id else None,
                "project_lead_ids": ids_of(project.project_leads.all()),
                "cycles_enabled": project.cycle_view,
                "modules_enabled": project.module_view,
                "status": health(project_stats),
                "stats": project_stats,
                "current_sprint": current[0] if current else None,
                "next_sprint": upcoming[0] if upcoming else None,
                "sprint_count": len(project_cycles_list),
                "sprints_delivered": sprint_summary(project_cycles_list),
                "delivery": delivery_metrics(project_cycles_list),
                "recent_sprints": recent_sprints(project_cycles_list),
                "people_count": people_counts.get(project.id, 0),
                "teamspace_count": team_counts.get(project.id, 0),
                "modules": modules_by_project.get(project.id, []),
            }
        )
    return rows


def recent_sprints(sprints, limit=6):
    """The last finished sprints, oldest first, for a delivery trend."""
    finished = sorted(
        (sprint for sprint in sprints if sprint["status"] == "completed"), key=lambda sprint: sprint["end_date"]
    )
    return finished[-limit:]


def delivery_metrics(sprints):
    """
    How a project delivers sprint by sprint, for comparing projects: work items completed per finished
    sprint (velocity) and the average completion of finished sprints. None when no sprint has finished.
    """
    finished = [sprint for sprint in sprints if sprint["status"] == "completed"]
    if not finished:
        return {"velocity": None, "average_sprint_completion": None, "finished_sprints": 0}
    completions = [sprint["stats"]["completion"] for sprint in finished if sprint["stats"]["completion"] is not None]
    return {
        "velocity": round(sum(sprint["stats"]["completed"] for sprint in finished) / len(finished), 1),
        "average_sprint_completion": round(sum(completions) / len(completions), 1) if completions else None,
        "finished_sprints": len(finished),
    }


def project_detail(project):
    now = timezone.now()
    cycles = list(project_cycles([project.id]))
    cycle_stats = cycle_stats_by_id([cycle.id for cycle in cycles])
    modules = list(project_modules([project.id]))
    module_stats = module_stats_by_id([module.id for module in modules])
    items = work_items(project_id=project.id)
    project_stats = single_stats(items)
    sprints = [serialize_cycle(cycle, cycle_stats.get(cycle.id), now) for cycle in cycles]
    return {
        "id": str(project.id),
        "name": project.name,
        "identifier": project.identifier,
        "logo_props": project.logo_props,
        "status": health(project_stats),
        "stats": project_stats,
        # counted like "total": cancelled items are left out
        "unassigned": unassigned_items(items).exclude(state__group=StateGroup.CANCELLED.value).count(),
        "cycles_enabled": project.cycle_view,
        "modules_enabled": project.module_view,
        "sprints": sprints,
        "sprints_delivered": sprint_summary(sprints),
        "modules": [serialize_module(module, module_stats.get(module.id)) for module in modules],
        "leads": project_leads(project),
        # the top of the team structure: always there, empty when nobody holds the role
        "cto_ids": ids_of(project.ctos.all()),
        "project_manager_ids": ids_of(project.project_managers.all()),
    }


def ids_of(people):
    """User ids as strings, sorted, from a queryset or list of users."""
    return sorted(str(person.pk) for person in people)


def lead_ids_by_team(team_ids):
    """{team id: its leads' ids (as strings)}, in one query."""
    leads = defaultdict(set)
    for team_id, user_id in ProjectTeam.leads.through.objects.filter(projectteam_id__in=list(team_ids)).values_list(
        "projectteam_id", "user_id"
    ):
        leads[team_id].add(str(user_id))
    return leads


def project_leads(project):
    """
    The project leads, the CTOs and Project Managers when the project has them, then the leads of each of the
    project's teamspaces that appear on the dashboard. Every role can hold several people.
    """
    leads = [{"key": "project", "title": "Project lead", "member_ids": ids_of(project.project_leads.all())}]
    ctos = ids_of(project.ctos.all())
    if ctos:
        leads.append({"key": "cto", "title": "CTO", "member_ids": ctos})
    managers = ids_of(project.project_managers.all())
    if managers:
        leads.append({"key": "project_manager", "title": "Project Manager", "member_ids": managers})
    teams = list(
        ProjectTeam.objects.filter(project=project, global_team__appear_on_dashboard=True)
        .select_related("global_team")
        .order_by("global_team__sort_order", "name")
    )
    team_leads = lead_ids_by_team(team.id for team in teams)
    for team in teams:
        leads.append({"key": str(team.id), "title": f"{team.name} lead", "member_ids": sorted(team_leads[team.id])})
    # a role with nobody in it is listed with no members
    return leads


def serialize_work_item(item):
    """A work item as a dashboard row; needs `state` and `project` selected."""
    return {
        "id": str(item.id),
        "name": item.name,
        "identifier": f"{item.project.identifier}-{item.sequence_id}",
        "project_id": str(item.project_id),
        "state_name": item.state.name if item.state else None,
        "state_group": item.state.group if item.state else None,
        "target_date": item.target_date,
    }


PROJECT_ITEM_KINDS = ("completed", "in_progress", "not_started", "overdue", "blocked", "unassigned")


def project_items(project, kind, limit=50):
    """
    The project's work items behind one of its stat cards (`kind` is one of PROJECT_ITEM_KINDS), counted by the same
    rules as the card, with each item's assignees.
    """
    items = work_items(project_id=project.id)
    open_items = items.exclude(state__group__in=DONE_GROUPS)
    matching = {
        "completed": lambda: items.filter(state__group=StateGroup.COMPLETED.value),
        "in_progress": lambda: items.filter(state__group=StateGroup.STARTED.value),
        "not_started": lambda: items.filter(state__group__in=(StateGroup.BACKLOG.value, StateGroup.UNSTARTED.value)),
        "overdue": lambda: open_items.filter(target_date__lt=timezone.localdate()),
        "blocked": lambda: open_items.annotate(is_blocked=blocked_condition()).filter(is_blocked=True),
        "unassigned": lambda: unassigned_items(items).exclude(state__group=StateGroup.CANCELLED.value),
    }[kind]()
    page = list(matching.select_related("state", "project").order_by("sequence_id")[:limit])
    assignees = defaultdict(list)
    for issue_id, assignee_id in IssueAssignee.objects.filter(
        issue_id__in=[item.id for item in page], deleted_at__isnull=True
    ).values_list("issue_id", "assignee_id"):
        assignees[issue_id].append(str(assignee_id))
    return {
        "kind": kind,
        "total": matching.count(),
        "items": [{**serialize_work_item(item), "assignee_ids": assignees[item.id]} for item in page],
    }


def item_breakdown(queryset, limit=25):
    """Per-assignee stats plus the overdue and blocked items, for a single sprint or module."""
    today = timezone.localdate()
    by_assignee = grouped_stats(
        IssueAssignee.objects.filter(issue__in=queryset, deleted_at__isnull=True),
        "assignee_id",
        prefix="issue__",
        outer="issue_id",
    )
    unassigned = single_stats(unassigned_items(queryset))
    open_items = queryset.exclude(state__group__in=DONE_GROUPS).select_related("state", "project")

    def serialize_items(items):
        return [serialize_work_item(item) for item in items[:limit]]

    return {
        "stats": single_stats(queryset),
        "assignees": sorted(
            ({"member_id": str(member_id), "stats": stats} for member_id, stats in by_assignee.items() if member_id),
            key=lambda row: -row["stats"]["total"],
        ),
        "unassigned": unassigned,
        "overdue_items": serialize_items(open_items.filter(target_date__lt=today).order_by("target_date")),
        "blocked_items": serialize_items(
            open_items.annotate(is_blocked=blocked_condition()).filter(is_blocked=True).order_by("sequence_id")
        ),
    }


def _raw_counts(item, today):
    """One work item's share of `finish_stats`' raw counts (the rules of `stats_aggregates`)."""
    group = item.state.group if item.state else None
    is_open = group not in DONE_GROUPS
    return {
        "all": 1,
        "cancelled": int(group == StateGroup.CANCELLED.value),
        "completed": int(group == StateGroup.COMPLETED.value),
        "in_progress": int(group == StateGroup.STARTED.value),
        "not_started": int(group in (StateGroup.BACKLOG.value, StateGroup.UNSTARTED.value)),
        "overdue": int(is_open and item.target_date is not None and item.target_date < today),
        "blocked": int(is_open and item.is_blocked),
    }


def teamspace_breakdown(project, queryset, limit=25):
    """
    A sprint's or module's progress per teamspace of its project, each with its leads and its overdue work items.

    A work item belongs to the teamspaces its assignees are members of (to each once, so a team's numbers are its
    own); a work item nobody is assigned to belongs to its creator's. One whose people are in no teamspace is under
    the last row, `id` None ("No teamspace"), listed only when it has work items.
    """
    today = timezone.localdate()
    items = list(queryset.annotate(is_blocked=blocked_condition()).select_related("state", "project"))
    assignees = defaultdict(list)
    for issue_id, assignee_id in IssueAssignee.objects.filter(
        issue_id__in=[item.id for item in items], deleted_at__isnull=True
    ).values_list("issue_id", "assignee_id"):
        assignees[issue_id].append(assignee_id)
    teams_of = defaultdict(set)
    for member_id, team_id in ProjectTeamMember.objects.filter(team__project=project).values_list(
        "member_id", "team_id"
    ):
        teams_of[member_id].add(team_id)
    teams = list(ProjectTeam.objects.filter(project=project).order_by("name"))
    team_leads = lead_ids_by_team(team.id for team in teams)

    raw = defaultdict(empty_raw)
    overdue = defaultdict(list)
    team_names = {team.id: team.name for team in teams}
    item_teams = {}
    for item in items:
        owners = assignees[item.id] or ([item.created_by_id] if item.created_by_id else [])
        team_ids = set().union(*(teams_of[owner] for owner in owners)) if owners else set()
        item_teams[item.id] = sorted((team_names[team_id] for team_id in team_ids), key=str.lower)
        counts = _raw_counts(item, today)
        for team_id in team_ids or {None}:
            for key, value in counts.items():
                raw[team_id][key] += value
            if counts["overdue"]:
                overdue[team_id].append(item)

    def row(team_id, name, lead_ids):
        late = sorted(overdue[team_id], key=lambda item: (item.target_date, item.sequence_id))
        return {
            "id": str(team_id) if team_id else None,
            "name": name,
            "lead_ids": sorted(lead_ids),
            "stats": finish_stats(raw[team_id]),
            "overdue_items": [
                {
                    **serialize_work_item(item),
                    "assignee_ids": [str(assignee_id) for assignee_id in assignees[item.id]],
                    "created_by_id": str(item.created_by_id) if item.created_by_id else None,
                    # every teamspace it counts for (one shared by two teams is listed under both)
                    "teamspace_names": item_teams[item.id],
                }
                for item in late[:limit]
            ],
        }

    rows = [row(team.id, team.name, team_leads[team.id]) for team in teams if team.id in raw]
    # the teams with the most late work first, then the busiest
    rows.sort(key=lambda r: (-r["stats"]["overdue"], -r["stats"]["total"], r["name"].lower()))
    if None in raw:
        rows.append(row(None, "No teamspace", []))
    return rows


# ---------------------------------------------------------------- overdue & on hold


def teamspace_count(workspace):
    """The workspace's teamspaces (departments such as Frontend or Backend), as listed in Settings."""
    return GlobalTeam.objects.filter(workspace=workspace).count()


def detailed_items(items):
    """Work items as dashboard rows with their state colour, assignees and modules; needs `state` and `project`."""
    item_ids = [item.id for item in items]
    assignees = defaultdict(list)
    for issue_id, assignee_id in IssueAssignee.objects.filter(
        issue_id__in=item_ids, deleted_at__isnull=True
    ).values_list("issue_id", "assignee_id"):
        assignees[issue_id].append(str(assignee_id))
    modules = defaultdict(list)
    for issue_id, module_id, module_name in (
        ModuleIssue.objects.filter(issue_id__in=item_ids, deleted_at__isnull=True, module__deleted_at__isnull=True)
        .order_by("module__name")
        .values_list("issue_id", "module_id", "module__name")
    ):
        modules[issue_id].append({"id": str(module_id), "name": module_name})
    # the team leads of the assignees' teamspaces in the work item's project (not the assignees themselves)
    project_of = {item.id: item.project_id for item in items}
    everyone = {assignee for ids in assignees.values() for assignee in ids}
    teams_of = defaultdict(set)
    for member_id, team_id, project_id in ProjectTeamMember.objects.filter(
        member_id__in=everyone, team__project_id__in=set(project_of.values()), team__deleted_at__isnull=True
    ).values_list("member_id", "team_id", "team__project_id"):
        teams_of[(str(member_id), project_id)].add(team_id)
    leads_of_team = lead_ids_by_team({team for teams in teams_of.values() for team in teams})

    def team_leads(item_id):
        ids = assignees[item_id]
        leads = {
            lead
            for assignee in ids
            for team in teams_of[(assignee, project_of[item_id])]
            for lead in leads_of_team[team]
        }
        return sorted(leads - set(ids))

    return [
        {
            **serialize_work_item(item),
            "state_color": item.state.color if item.state else None,
            "assignee_ids": assignees[item.id],
            "team_lead_ids": team_leads(item.id),
            "modules": modules[item.id],
        }
        for item in items
    ]


def project_row(project):
    return {
        "id": str(project.id),
        "name": project.name,
        "identifier": project.identifier,
        "logo_props": project.logo_props,
    }


def overdue_overview(user, workspace):
    """
    Every overdue work item in the visible projects, grouped by project (most overdue items first), each with how
    many days late it is, plus the count of items under a week, 1 to 4 weeks and over a month late.
    """
    today = timezone.localdate()
    items = list(
        work_items(project_id__in=visible_project_ids(user, workspace), target_date__lt=today)
        .exclude(state__group__in=DONE_GROUPS)
        .select_related("state", "project")
    )
    buckets = {"under_week": 0, "weeks": 0, "over_month": 0}
    by_project = defaultdict(list)
    projects = {}
    from plane.utils.deadlines.handoff import sent_back_counts

    sent_back = sent_back_counts([item.id for item in items])
    # the teamspaces whose state each item is late in (e.g. QA), to find what is late in a teamspace
    state_teams = defaultdict(list)
    for state_id, team_name in (
        State.teams.through.objects.filter(
            state_id__in={item.state_id for item in items}, projectteam__deleted_at__isnull=True
        )
        .order_by("projectteam__name")
        .values_list("state_id", "projectteam__name")
    ):
        state_teams[state_id].append(team_name)
    for row, item in zip(detailed_items(items), items):
        days = (today - item.target_date).days
        buckets["under_week" if days < 7 else "weeks" if days <= 30 else "over_month"] += 1
        by_project[item.project_id].append(
            {
                **row,
                "days_overdue": days,
                "sent_back": sent_back.get(str(item.id), 0),
                "state_teams": state_teams[item.state_id],
            }
        )
        projects[item.project_id] = item.project
    rows = [
        {
            **project_row(projects[project_id]),
            "total": len(project_items_list),
            "items": sorted(project_items_list, key=lambda row: (-row["days_overdue"], row["identifier"])),
        }
        for project_id, project_items_list in by_project.items()
    ]
    rows.sort(key=lambda row: (-row["total"], row["name"]))
    return {"total": len(items), "buckets": buckets, "projects": rows}


def on_hold_overview(user, workspace):
    """
    The work items in the three built-in On Hold states (Internal On Hold, 3rd Party On Hold, Parked) in the visible
    projects. Each project lists the three states in that order, with its items in each; states a project admin
    added to the On Hold group are not part of it.
    """
    project_ids = visible_project_ids(user, workspace)
    items = list(
        work_items(project_id__in=project_ids, state__system_key__in=ON_HOLD_KEYS)
        .select_related("state", "project")
        .order_by("sequence_id")
    )
    counts = dict.fromkeys(ON_HOLD_KEYS, 0)
    by_state = defaultdict(list)
    projects = {}
    for row, item in zip(detailed_items(items), items):
        counts[item.state.system_key] += 1
        by_state[item.state_id].append(row)
        projects[item.project_id] = item.project
    states = defaultdict(dict)
    for state in State.objects.filter(project_id__in=list(projects), system_key__in=ON_HOLD_KEYS):
        states[state.project_id][state.system_key] = state
    rows = []
    for project_id, project in projects.items():
        sections = [
            {
                "key": key,
                "state_id": str(state.id),
                "name": state.name,
                "color": state.color,
                "items": by_state.get(state.id, []),
            }
            for key in ON_HOLD_KEYS
            if (state := states[project_id].get(key)) is not None
        ]
        rows.append(
            {**project_row(project), "total": sum(len(section["items"]) for section in sections), "sections": sections}
        )
    rows.sort(key=lambda row: (-row["total"], row["name"]))
    return {"total": len(items), "counts": counts, "projects": rows}


# ---------------------------------------------------------------- teamspaces & workload


def assigned_to(member_ids):
    return IssueAssignee.objects.filter(assignee_id__in=member_ids, deleted_at__isnull=True).values("issue_id")


def team_member_ids(team):
    return list(ProjectTeamMember.objects.filter(team=team).values_list("member_id", flat=True))


def member_roles(workspace, member_ids):
    """Job title (company role) when set, else the workspace role name, per member."""
    from plane.utils.permissions.access import effective_role, ensure_roles

    roles_by_key = {role.key: role for role in ensure_roles(workspace.id)}
    result = {}
    for member in WorkspaceMember.objects.filter(
        workspace=workspace, member_id__in=member_ids, is_active=True
    ).select_related("custom_role"):
        role = effective_role(member, roles_by_key)
        result[member.member_id] = (member.company_role or "").strip() or (role.name if role else "")
    return result


def workspace_role_names(workspace, member_ids):
    """The workspace role each member holds (e.g. Admin, Director, C-Suite), and Super Admin for instance admins."""
    from plane.utils.permissions.access import effective_role, ensure_roles, super_admin_ids

    roles_by_key = {role.key: role for role in ensure_roles(workspace.id)}
    super_admins = {str(user_id) for user_id in super_admin_ids()}
    result = {}
    for member in WorkspaceMember.objects.filter(
        workspace=workspace, member_id__in=member_ids, is_active=True
    ).select_related("custom_role"):
        role = effective_role(member, roles_by_key)
        result[member.member_id] = (
            "Super Admin" if str(member.member_id) in super_admins else (role.name if role else "")
        )
    return result


def teamspace_summary(team, member_ids=None):
    """A teamspace with its lead, members and each person's work in the teamspace's project."""
    member_ids = team_member_ids(team) if member_ids is None else member_ids
    items = work_items(project_id=team.project_id, id__in=assigned_to(member_ids))
    per_member = grouped_stats(
        IssueAssignee.objects.filter(
            assignee_id__in=member_ids,
            deleted_at__isnull=True,
            issue__in=work_items(project_id=team.project_id),
        ),
        "assignee_id",
        prefix="issue__",
        outer="issue_id",
    )
    titles = member_roles(team.workspace, member_ids)
    leads = lead_ids_by_team([team.id])[team.id]
    members = [
        {
            "member_id": str(member_id),
            "is_lead": str(member_id) in leads,
            "role": titles.get(member_id, ""),
            "stats": per_member.get(member_id) or empty_stats(),
        }
        for member_id in member_ids
    ]
    members.sort(key=lambda member: (not member["is_lead"], -member["stats"]["total"]))
    return {
        "id": str(team.id),
        "name": team.name,
        "logo_props": team.logo_props,
        "project_id": str(team.project_id),
        "project_name": team.project.name,
        "lead_id": str(team.lead_id) if team.lead_id else None,
        "lead_ids": sorted(leads),
        "member_ids": [str(member_id) for member_id in member_ids],
        "members": members,
        "stats": single_stats(items) if member_ids else empty_stats(),
    }


def workspace_role_member_ids(workspace):
    """Active people whose workspace role is the built-in Member role."""
    from plane.utils.permissions.access import effective_role, ensure_roles

    roles_by_key = {role.key: role for role in ensure_roles(workspace.id)}
    return [
        member.member_id
        for member in WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, member__is_bot=False
        ).select_related("custom_role")
        if (role := effective_role(member, roles_by_key)) is not None and role.key == "member"
    ]


def management_member_ids(workspace):
    """Active people above the Member role: admins, the C-Suite, directors and other named roles (not guests)."""
    from plane.utils.permissions.access import effective_role, ensure_roles

    roles_by_key = {role.key: role for role in ensure_roles(workspace.id)}
    return [
        member.member_id
        for member in WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, member__is_bot=False, role__gt=5
        ).select_related("custom_role")
        if (role := effective_role(member, roles_by_key)) is None or role.key != "member"
    ]


def people_overview(user, workspace, member_ids=None):
    """
    Everyone's work across all the projects the viewer can see: totals per person and per project,
    plus their teamspaces. A developer on several projects shows their whole load in one place.

    Everyone whose workspace role is Member is listed (not admins, the C-Suite, directors, guests or other
    custom roles), including people with no assigned work (idle) and people in no visible project or teamspace,
    so those gaps can be found too. A project a person belongs to but has no work in is listed with empty stats.
    `member_ids` asks for those people instead, whatever their role.
    """
    if member_ids is None:
        member_ids = workspace_role_member_ids(workspace)
    project_ids = visible_project_ids(user, workspace)
    links = IssueAssignee.objects.filter(
        deleted_at__isnull=True,
        assignee__is_bot=False,
        issue__in=work_items(project_id__in=project_ids),
    )
    workspace_members = WorkspaceMember.objects.filter(workspace=workspace, is_active=True, member__is_bot=False)
    memberships = ProjectMember.objects.filter(
        project_id__in=project_ids, is_active=True, member__is_bot=False, deleted_at__isnull=True
    )
    if member_ids is not None:
        links = links.filter(assignee_id__in=member_ids)
        workspace_members = workspace_members.filter(member_id__in=member_ids)
        memberships = memberships.filter(member_id__in=member_ids)
    totals = grouped_stats(links, "assignee_id", prefix="issue__", outer="issue_id")
    per_project = (
        links.annotate(is_blocked=blocked_condition("issue_id"))
        .values("assignee_id", "issue__project_id", "issue__project__name")
        .annotate(**stats_aggregates("issue__"))
        .order_by()
    )
    projects_by_member = defaultdict(dict)
    for row in per_project:
        projects_by_member[row["assignee_id"]][str(row["issue__project_id"])] = {
            "project_id": str(row["issue__project_id"]),
            "project_name": row["issue__project__name"],
            "stats": finish_stats(row),
        }
    for member_id, project_id, project_name in memberships.values_list("member_id", "project_id", "project__name"):
        projects_by_member[member_id].setdefault(
            str(project_id), {"project_id": str(project_id), "project_name": project_name, "stats": empty_stats()}
        )
    teams_by_member = defaultdict(list)
    team_rows = list(
        ProjectTeamMember.objects.filter(team__in=visible_teamspaces(user, workspace)).values_list(
            "member_id", "team_id", "team__name", "team__project_id"
        )
    )
    team_leads = lead_ids_by_team({team_id for _, team_id, _, _ in team_rows})
    for member_id, team_id, team_name, team_project_id in team_rows:
        teams_by_member[member_id].append(
            {
                "id": str(team_id),
                "name": team_name,
                "is_lead": str(member_id) in team_leads[team_id],
                "project_id": str(team_project_id),
            }
        )
    # the workspace-wide teamspace each person belongs to (Frontend, Backend...), as in Settings
    global_team_of = {
        member_id: {"id": str(team_id), "name": name}
        for member_id, team_id, name in GlobalTeamMember.objects.filter(workspace=workspace).values_list(
            "member_id", "team_id", "team__name"
        )
    }
    everyone = set(workspace_members.values_list("member_id", flat=True)) | {pid for pid in totals if pid}
    # times work came back to each person for rework (in the visible projects)
    from plane.db.models import WorkStretch, WorkStretchKind

    sent_back = defaultdict(int)
    for assignee_ids in WorkStretch.objects.filter(
        project_id__in=project_ids, kind=WorkStretchKind.SEND_BACK
    ).values_list("assignee_ids", flat=True):
        for assignee_id in set(assignee_ids or []):
            sent_back[str(assignee_id)] += 1
    titles = member_roles(workspace, list(everyone))
    role_names = workspace_role_names(workspace, list(everyone))
    # names come with the rows, so people who joined after the page loaded its member list still show by name
    users = {user.id: user for user in User.objects.filter(id__in=everyone).select_related("avatar_asset")}
    people = [
        {
            "member_id": str(member_id),
            "display_name": users[member_id].display_name if member_id in users else "",
            "avatar_url": users[member_id].avatar_url if member_id in users else None,
            "role": titles.get(member_id, ""),
            # their workspace role (Admin, Director, C-Suite, Super Admin...), shown for the management
            "workspace_role": role_names.get(member_id, ""),
            "stats": totals.get(member_id) or empty_stats(),
            "projects": sorted(
                projects_by_member[member_id].values(),
                key=lambda item: (-item["stats"]["total"], item["project_name"]),
            ),
            "teamspaces": teams_by_member.get(member_id, []),
            "global_team": global_team_of.get(member_id),
            "sent_back": sent_back.get(str(member_id), 0),
        }
        for member_id in everyone
    ]
    people.sort(key=lambda person: (-person["stats"]["remaining"], -person["stats"]["total"], person["member_id"]))
    return people


def person_items(user, workspace, member_id):
    """
    The work items assigned to one person in the projects the viewer can see (cancelled left out, as in their
    counts): open work first, overdue and soonest due first, then done work.
    """
    today = timezone.localdate()
    items = list(
        work_items(project_id__in=visible_project_ids(user, workspace), id__in=assigned_to([member_id]))
        .exclude(state__group=StateGroup.CANCELLED.value)
        .select_related("state", "project")
    )
    rows = []
    for row, item in zip(detailed_items(items), items):
        done = item.state is not None and item.state.group in DONE_GROUPS
        rows.append(
            {
                **row,
                "project_name": item.project.name,
                "is_done": done,
                "is_overdue": bool(item.target_date and item.target_date < today and not done),
            }
        )
    rows.sort(
        key=lambda row: (row["is_done"], row["target_date"] is None, row["target_date"] or today, row["identifier"])
    )
    return rows


def all_projects_summary(person):
    """A person's open work across every visible project, for spotting people stretched over projects."""
    if person is None:
        return {"open": 0, "total": 0, "completed": 0, "project_count": 0}
    return {
        "open": person["stats"]["remaining"],
        "total": person["stats"]["total"],
        "completed": person["stats"]["completed"],
        # projects they have work in, not every project they belong to
        "project_count": sum(1 for project in person["projects"] if project["stats"]["total"]),
    }


def member_sprint_items(team, cycle, member_id):
    """
    The items in a sprint assigned to one teamspace member, the same set their workload row counts
    (cancelled excluded): open work first, soonest due first.
    """
    in_sprint = cycle_items([cycle.id]).filter(project_id=team.project_id)
    items = (
        in_sprint.exclude(state__group=StateGroup.CANCELLED.value)
        .filter(id__in=assigned_to([member_id]))
        .select_related("state", "project")
        .annotate(is_blocked=blocked_condition())
    )
    today = timezone.localdate()
    rows = []
    for item in items:
        done = item.state is not None and item.state.group in DONE_GROUPS
        rows.append(
            {
                **serialize_work_item(item),
                "priority": item.priority,
                "is_overdue": bool(item.target_date and item.target_date < today and not done),
                "is_blocked": bool(item.is_blocked and not done),
            }
        )
    rows.sort(
        key=lambda row: (
            row["state_group"] in DONE_GROUPS,
            row["target_date"] is None,
            row["target_date"] or today,
            row["identifier"],
        )
    )
    return rows


def sprint_workload(team, cycle, viewer=None):
    """
    Each teamspace member's work in one sprint: items in the sprint assigned to them, and how many are
    completed. An item with several assignees counts once for each of them, and once in the team total.
    """
    member_ids = team_member_ids(team)
    in_sprint = cycle_items([cycle.id]).filter(project_id=team.project_id)
    rows = (
        IssueAssignee.objects.filter(
            issue__in=in_sprint.exclude(state__group=StateGroup.CANCELLED.value),
            assignee_id__in=member_ids,
            deleted_at__isnull=True,
        )
        .values("assignee_id")
        .annotate(
            assigned=Count("issue_id", distinct=True),
            completed=Count("issue_id", distinct=True, filter=Q(issue__state__group=StateGroup.COMPLETED.value)),
            in_progress=Count("issue_id", distinct=True, filter=Q(issue__state__group=StateGroup.STARTED.value)),
            overdue=Count(
                "issue_id",
                distinct=True,
                filter=Q(issue__target_date__lt=timezone.localdate()) & ~Q(issue__state__group__in=DONE_GROUPS),
            ),
        )
        .order_by()
    )
    by_member = {row["assignee_id"]: row for row in rows}
    titles = member_roles(team.workspace, member_ids)
    across = (
        {person["member_id"]: person for person in people_overview(viewer, team.workspace, member_ids)}
        if viewer is not None
        else {}
    )
    people = []
    leads = lead_ids_by_team([team.id])[team.id]
    for member_id in member_ids:
        row = by_member.get(member_id) or {}
        assigned = row.get("assigned", 0)
        completed = row.get("completed", 0)
        people.append(
            {
                "member_id": str(member_id),
                "is_lead": str(member_id) in leads,
                "role": titles.get(member_id, ""),
                "assigned": assigned,
                "completed": completed,
                "in_progress": row.get("in_progress", 0),
                "overdue": row.get("overdue", 0),
                "completion": percentage(completed, assigned),
                "all_projects": all_projects_summary(across.get(str(member_id))),
            }
        )
    people.sort(key=lambda person: (not person["is_lead"], -person["assigned"]))
    team_items = in_sprint.filter(id__in=assigned_to(member_ids))
    return {
        "team": {
            "id": str(team.id),
            "name": team.name,
            "lead_id": str(team.lead_id) if team.lead_id else None,
            "lead_ids": sorted(leads),
        },
        "sprint": serialize_cycle(cycle, None),
        "members": people,
        "team_stats": single_stats(team_items),
    }
