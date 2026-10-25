"""Monthly leaderboard and Employee of the Month."""

# Python imports
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

# Django imports
from django.db.models import Count, Sum

# Module imports
from plane.db.models import DeveloperPointLedger, IssueAssignee, KPIMetricType, User, WorkspaceMember
from plane.db.models.state import StateGroup

from .scoring import latest_evaluations, month_bounds, quantize

ROLE_NAMES = {20: "Admin", 15: "Member", 5: "Guest"}


def serialize_user(user, membership):
    return {
        "id": str(user.id),
        "display_name": user.display_name,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "avatar_url": user.avatar_url,
        "role": (membership.company_role if membership and membership.company_role else None)
        or ROLE_NAMES.get(membership.role if membership else None, "Member"),
    }


def build_leaderboard(workspace_id, day, limit=None):
    """Rank developers for the month containing `day` by average KPI score, then points."""
    start, end = month_bounds(day)

    evaluations_by_developer = defaultdict(list)
    for evaluation in latest_evaluations(workspace_id, start).select_related("kpi", "performance_level"):
        evaluations_by_developer[evaluation.developer_id].append(evaluation)

    points_by_developer = {
        row["developer_id"]: row["total"]
        for row in DeveloperPointLedger.objects.filter(
            workspace_id=workspace_id, created_at__date__gte=start, created_at__date__lte=end
        )
        .values("developer_id")
        .annotate(total=Sum("points_awarded"))
    }

    completed_by_developer = {
        row["assignee_id"]: row["total"]
        for row in IssueAssignee.objects.filter(
            workspace_id=workspace_id,
            issue__is_draft=False,
            issue__deleted_at__isnull=True,
            issue__state__group=StateGroup.COMPLETED.value,
            issue__completed_at__date__gte=start,
            issue__completed_at__date__lte=end,
        )
        .values("assignee_id")
        .annotate(total=Count("issue_id", distinct=True))
    }

    developer_ids = set(evaluations_by_developer) | set(points_by_developer)
    memberships = {
        membership.member_id: membership
        for membership in WorkspaceMember.objects.filter(
            workspace_id=workspace_id, member_id__in=developer_ids, is_active=True
        )
    }
    users = {user.id: user for user in User.objects.filter(id__in=memberships.keys(), is_bot=False)}

    rows = []
    for developer_id, user in users.items():
        evaluations = evaluations_by_developer.get(developer_id, [])
        scores = [evaluation.score for evaluation in evaluations]
        by_metric = {}
        for evaluation in evaluations:
            by_metric.setdefault(evaluation.metric_type, evaluation)

        rewards, seen = [], set()
        for evaluation in evaluations:
            for reward in evaluation.rewards or []:
                key = reward.get("id") or f"{reward.get('reward_type')}:{reward.get('reward_value')}"
                if key not in seen:
                    seen.add(key)
                    rewards.append(reward)

        efficiency = by_metric.get(KPIMetricType.TASK_TIME_EFFICIENCY)
        quality = by_metric.get(KPIMetricType.LOW_BUG_COUNT)
        rows.append(
            {
                "developer": serialize_user(user, memberships.get(developer_id)),
                "score": quantize(sum(scores) / len(scores)) if scores else Decimal("0.00"),
                "points": points_by_developer.get(developer_id, 0) or 0,
                "completed_count": completed_by_developer.get(developer_id, 0),
                "time_efficiency": efficiency.score if efficiency else None,
                "quality_score": quality.score if quality else None,
                "bug_count": int(quality.raw_value) if quality else None,
                "levels": [
                    {
                        "kpi_id": str(evaluation.kpi_id),
                        "kpi_name": (
                            evaluation.kpi.name if evaluation.kpi else evaluation.snapshot.get("kpi", {}).get("name")
                        ),
                        "metric_type": evaluation.metric_type,
                        "score": evaluation.score,
                        "level_name": evaluation.performance_level_name,
                        "color_hex": evaluation.performance_level.color_hex if evaluation.performance_level else None,
                    }
                    for evaluation in evaluations
                ],
                "rewards": rewards,
            }
        )

    rows.sort(key=lambda row: (-row["score"], -row["points"], row["developer"]["display_name"] or ""))
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return rows[:limit] if limit else rows


def employee_of_the_month(workspace_id, today):
    """
    Last month's winner. Until last month has any data, the current month's leader is shown as provisional.
    Returns (row or None, period_start, is_provisional).
    """
    previous_month_day = month_bounds(today)[0] - timedelta(days=1)
    previous = build_leaderboard(workspace_id, previous_month_day, limit=1)
    if previous:
        return previous[0], month_bounds(previous_month_day)[0], False
    current = build_leaderboard(workspace_id, today, limit=1)
    if current:
        return current[0], month_bounds(today)[0], True
    return None, month_bounds(today)[0], True
