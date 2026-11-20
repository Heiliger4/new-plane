# Python imports
from collections import defaultdict
from datetime import timedelta

# Django imports
from django.db.models import Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.issue.base import IssueViewSet
from plane.db.models import Cycle, CycleIssue, IssueAssignee, IssueRelation, ProjectTeamView, State

from .. import BaseAPIView
from .helpers import get_project_team, is_project_admin, team_issue_ids, team_issue_queryset, team_member_ids

STATE_GROUPS = ["backlog", "unstarted", "started", "on_hold", "completed", "cancelled"]
PRIORITIES = ["urgent", "high", "medium", "low", "none"]
CLOSED_STATE_GROUPS = {"completed", "cancelled"}
# The progress chart plots work that is planned or done; backlog and cancelled are reported beside it.
CHART_STATE_GROUPS = {"unstarted", "started", "completed"}
CHART_MAX_BARS = 7


def chart_bars(rows, field, today):
    """Pending vs completed team work items per date, for the dates closest to today."""
    bars = defaultdict(lambda: {"pending": 0, "completed": 0})
    for row in rows:
        if row[field] is None or row["state__group"] not in CHART_STATE_GROUPS:
            continue
        bars[row[field]]["completed" if row["state__group"] == "completed" else "pending"] += 1
    nearest = sorted(bars, key=lambda day: abs((day - today).days))[:CHART_MAX_BARS]
    return [{"key": day.isoformat(), **bars[day]} for day in sorted(nearest)]


def priority_bars(rows):
    bars = {priority: {"pending": 0, "completed": 0} for priority in PRIORITIES}
    for row in rows:
        if row["state__group"] not in CHART_STATE_GROUPS:
            continue
        bars[row["priority"] or "none"]["completed" if row["state__group"] == "completed" else "pending"] += 1
    return [{"key": priority, **bars[priority]} for priority in PRIORITIES]


class ProjectTeamWorkItemsEndpoint(IssueViewSet):
    """
    The project work items list (grouping, sub-grouping, ordering, rich filters and pagination)
    restricted to work items assigned to at least one teamspace member.
    """

    team = None

    def get_queryset(self):
        return super().get_queryset().filter(id__in=team_issue_ids(self.team))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def list(self, request, slug, project_id, team_id):
        self.team = get_project_team(slug, project_id, team_id)
        return super().list(request, slug=slug, project_id=project_id)


def date_bucket(target_date, today):
    if target_date is None:
        return "no_date"
    if target_date < today:
        return "overdue"
    if target_date == today:
        return "today"
    if target_date <= today + timedelta(days=7):
        return "this_week"
    return "later"


class ProjectTeamProgressEndpoint(BaseAPIView):
    """Overview widgets: summary counts, overdue banner, progress by due/start date and priority, treemap stats."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        today = timezone.localdate()

        rows = list(
            team_issue_queryset(team).values(
                "id", "name", "sequence_id", "priority", "state_id", "state__group", "start_date", "target_date"
            )
        )
        state_group_by_issue = {row["id"]: row["state__group"] for row in rows}

        def new_split():
            return {"total": 0, "completed": 0, "pending": 0}

        def add(split, row):
            split["total"] += 1
            split["completed" if row["state__group"] in CLOSED_STATE_GROUPS else "pending"] += 1

        by_due_date = defaultdict(new_split)
        by_start_date = defaultdict(new_split)
        by_priority = {priority: new_split() for priority in PRIORITIES}
        by_state_group = {group: 0 for group in STATE_GROUPS}
        by_state = defaultdict(int)
        overdue = []

        for row in rows:
            add(by_due_date[date_bucket(row["target_date"], today)], row)
            start = row["start_date"]
            add(by_start_date["no_date" if start is None else ("started" if start <= today else "upcoming")], row)
            add(by_priority.setdefault(row["priority"] or "none", new_split()), row)
            if row["state__group"] in by_state_group:
                by_state_group[row["state__group"]] += 1
            by_state[row["state_id"]] += 1
            if row["target_date"] and row["target_date"] < today and row["state__group"] not in CLOSED_STATE_GROUPS:
                overdue.append(row)

        overdue.sort(key=lambda row: row["target_date"])

        # Treemap by member: work items per teamspace member (an item with two team assignees counts for both).
        member_ids = set(team_member_ids(team))
        by_member = {str(member_id): {"total": 0, "completed": 0} for member_id in member_ids}
        for issue_id, assignee_id in IssueAssignee.objects.filter(
            issue_id__in=state_group_by_issue.keys(), assignee_id__in=member_ids
        ).values_list("issue_id", "assignee_id"):
            entry = by_member[str(assignee_id)]
            entry["total"] += 1
            if state_group_by_issue[issue_id] == "completed":
                entry["completed"] += 1

        states = {
            state["id"]: state
            for state in State.objects.filter(id__in=by_state.keys()).values("id", "name", "color", "group")
        }

        # counts for the info panel's "Linked entities" and "Entities in the teamspace"
        from .pages import page_queryset, visible_pages

        linked_cycles = (
            Cycle.objects.filter(project_id=project_id, archived_at__isnull=True)
            .filter(id__in=CycleIssue.objects.filter(issue_id__in=team_issue_ids(team)).values("cycle_id"))
            .count()
        )
        is_admin = is_project_admin(request.user, slug, project_id)

        return Response(
            {
                "total_work_items": len(rows),
                "completed_work_items": by_state_group["completed"],
                "cancelled_work_items": by_state_group["cancelled"],
                "pending_work_items": len(rows) - by_state_group["completed"] - by_state_group["cancelled"],
                "overdue_work_items": len(overdue),
                "overdue": [
                    {
                        "id": str(row["id"]),
                        "name": row["name"],
                        "sequence_id": row["sequence_id"],
                        "target_date": row["target_date"],
                        "priority": row["priority"],
                        "state_id": str(row["state_id"]) if row["state_id"] else None,
                    }
                    for row in overdue[:20]
                ],
                "chart": {
                    "due_date": chart_bars(rows, "target_date", today),
                    "start_date": chart_bars(rows, "start_date", today),
                    "priority": priority_bars(rows),
                },
                "no_due_date_work_items": sum(1 for row in rows if row["target_date"] is None),
                "no_start_date_work_items": sum(1 for row in rows if row["start_date"] is None),
                "linked": {
                    "cycles": linked_cycles,
                    "views": ProjectTeamView.objects.filter(team=team).count(),
                    "pages": visible_pages(page_queryset().filter(team=team), request.user, is_admin).count(),
                },
                "by_due_date": by_due_date,
                "by_start_date": by_start_date,
                "by_priority": by_priority,
                "by_state_group": by_state_group,
                "by_state": [
                    {
                        "state_id": str(state_id),
                        "name": states.get(state_id, {}).get("name"),
                        "color": states.get(state_id, {}).get("color"),
                        "group": states.get(state_id, {}).get("group"),
                        "count": count,
                    }
                    for state_id, count in by_state.items()
                ],
                "by_member": [{"member_id": member_id, **totals} for member_id, totals in by_member.items()],
            },
            status=status.HTTP_200_OK,
        )


class ProjectTeamRelationsEndpoint(BaseAPIView):
    """Blocking / blocked dependencies touching at least one teamspace work item, within the project."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        issue_ids = team_issue_ids(team)

        relations = (
            IssueRelation.objects.filter(
                project_id=project_id,
                relation_type="blocked_by",
                issue__deleted_at__isnull=True,
                related_issue__deleted_at__isnull=True,
                # never leak work items from other projects through cross-project relations
                related_issue__project_id=project_id,
            )
            .filter(Q(issue_id__in=issue_ids) | Q(related_issue_id__in=issue_ids))
            .values(
                "id",
                "issue_id",
                "issue__name",
                "issue__sequence_id",
                "issue__state__group",
                "issue__state_id",
                "issue__priority",
                "related_issue_id",
                "related_issue__name",
                "related_issue__sequence_id",
                "related_issue__state__group",
                "related_issue__state_id",
                "related_issue__priority",
            )
        )

        relations = list(relations)
        team_ids = {str(issue_id) for issue_id in team_issue_queryset(team).values_list("id", flat=True)}
        node_ids = {relation[key] for relation in relations for key in ("issue_id", "related_issue_id")}
        assignees = defaultdict(list)
        for issue_id, assignee_id in IssueAssignee.objects.filter(issue_id__in=node_ids).values_list(
            "issue_id", "assignee_id"
        ):
            assignees[str(issue_id)].append(str(assignee_id))

        def node(relation, prefix):
            issue_id = str(relation[f"{prefix}_id"])
            return {
                "id": issue_id,
                "name": relation[f"{prefix}__name"],
                "sequence_id": relation[f"{prefix}__sequence_id"],
                "state_group": relation[f"{prefix}__state__group"],
                "state_id": str(relation[f"{prefix}__state_id"]) if relation[f"{prefix}__state_id"] else None,
                "priority": relation[f"{prefix}__priority"],
                "assignee_ids": assignees.get(issue_id, []),
                "is_team_work_item": issue_id in team_ids,
            }

        nodes = {}
        edges = []
        for relation in relations:
            # `issue` is blocked by `related_issue`
            blocked, blocking = node(relation, "issue"), node(relation, "related_issue")
            nodes[blocked["id"]] = blocked
            nodes[blocking["id"]] = blocking
            edges.append({"id": str(relation["id"]), "blocking_id": blocking["id"], "blocked_id": blocked["id"]})

        return Response({"nodes": list(nodes.values()), "edges": edges}, status=status.HTTP_200_OK)
