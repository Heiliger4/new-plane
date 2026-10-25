"""
The workspace "pulse" on the analytics page: how much work is done, when it gets done (a daily activity
calendar), streaks, open work by priority and who finished the most lately. Scoped to the projects the viewer
can see, like the rest of analytics.
"""

# Python imports
from datetime import timedelta

# Django imports
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

# Module imports
from plane.db.models import IssueAssignee
from plane.db.models.state import StateGroup
from plane.utils.executive_dashboard import DONE_GROUPS, work_items

PRIORITIES = ["urgent", "high", "medium", "low", "none"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def workspace_pulse(project_ids, days=365, today=None):
    today = today or timezone.localdate()
    start = today - timedelta(days=days - 1)
    items = work_items(project_id__in=project_ids).exclude(state__group=StateGroup.CANCELLED.value)

    totals = items.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(state__group=StateGroup.COMPLETED.value)),
        in_progress=Count("id", filter=Q(state__group=StateGroup.STARTED.value)),
        overdue=Count("id", filter=Q(target_date__lt=today) & ~Q(state__group__in=DONE_GROUPS)),
    )
    totals["not_started"] = totals["total"] - totals["completed"] - totals["in_progress"]

    # the activity calendar: work finished and work created per day
    completed_by_day = dict(
        items.filter(state__group=StateGroup.COMPLETED.value, completed_at__date__gte=start)
        .annotate(day=TruncDate("completed_at"))
        .values("day")
        .annotate(n=Count("id"))
        .values_list("day", "n")
    )
    created_by_day = dict(
        items.filter(created_at__date__gte=start)
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(n=Count("id"))
        .values_list("day", "n")
    )
    daily = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        daily.append(
            {"date": day.isoformat(), "completed": completed_by_day.get(day, 0), "created": created_by_day.get(day, 0)}
        )

    # consecutive days up to today (or yesterday, if nothing is done yet today) with finished work
    streak = 0
    cursor = today if completed_by_day.get(today) else today - timedelta(days=1)
    while completed_by_day.get(cursor):
        streak += 1
        cursor -= timedelta(days=1)

    by_weekday = [0] * 7
    for day, count in completed_by_day.items():
        by_weekday[day.weekday()] += count
    busiest = max(range(7), key=lambda index: by_weekday[index]) if any(by_weekday) else None

    open_items = items.exclude(state__group__in=DONE_GROUPS)
    priorities = dict(open_items.values("priority").annotate(n=Count("id")).values_list("priority", "n"))

    last_30 = today - timedelta(days=29)
    finishers = (
        IssueAssignee.objects.filter(
            deleted_at__isnull=True,
            assignee__is_bot=False,
            issue__in=items.filter(state__group=StateGroup.COMPLETED.value, completed_at__date__gte=last_30),
        )
        .values("assignee_id")
        .annotate(completed=Count("issue_id", distinct=True))
        .order_by("-completed", "assignee_id")[:5]
    )

    last_week = sum(entry["completed"] for entry in daily[-7:])
    week_before = sum(entry["completed"] for entry in daily[-14:-7])

    return {
        "totals": totals,
        "daily": daily,
        "streak": streak,
        "busiest_weekday": WEEKDAYS[busiest] if busiest is not None else None,
        "by_weekday": [{"day": WEEKDAYS[index], "completed": by_weekday[index]} for index in range(7)],
        "open_by_priority": [{"priority": key, "count": priorities.get(key, 0)} for key in PRIORITIES],
        "top_finishers": [{"member_id": str(row["assignee_id"]), "completed": row["completed"]} for row in finishers],
        "completed_last_7_days": last_week,
        "completed_previous_7_days": week_before,
    }
