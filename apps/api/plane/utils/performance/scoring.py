"""KPI scoring: Task Count, Task Time Efficiency and Low Bug Count."""

# Python imports
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

# Django imports
from django.db.models import Q

# Module imports
from plane.db.models import (
    Issue,
    IssueLabel,
    IssueTimeTracking,
    KPIDefinition,
    KPIEvaluation,
    KPIMetricType,
    WorkspacePerformanceSetting,
)
from plane.db.models.kpi import DEFAULT_BUG_LABEL_NAMES
from plane.db.models.state import StateGroup

TWO_PLACES = Decimal("0.01")
# A developer with no bugs should not outscore everyone else on quality alone
MAX_QUALITY_SCORE = Decimal("150")


def quantize(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def month_bounds(day):
    start = date(day.year, day.month, 1)
    end = date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
    return start, end


def get_bug_label_names(workspace_id):
    names = (
        WorkspacePerformanceSetting.objects.filter(workspace_id=workspace_id)
        .values_list("bug_label_names", flat=True)
        .first()
    )
    if not names:
        names = DEFAULT_BUG_LABEL_NAMES
    return [str(name).strip().lower() for name in names if str(name).strip()]


def bug_labelled_issue_ids(names):
    """Subquery of work item ids carrying one of the bug labels (case-insensitive)."""
    condition = Q()
    for name in names:
        condition |= Q(label__name__iexact=name)
    return IssueLabel.objects.filter(condition, label__deleted_at__isnull=True).values("issue_id")


def completed_issues(workspace_id, developer_id, start, end):
    return Issue.objects.filter(
        workspace_id=workspace_id,
        is_draft=False,
        state__group=StateGroup.COMPLETED.value,
        completed_at__date__gte=start,
        completed_at__date__lte=end,
        issue_assignee__assignee_id=developer_id,
        issue_assignee__deleted_at__isnull=True,
    ).distinct()


def bug_issues(workspace_id, developer_id, start, end, label_names=None):
    """Bug-labelled work items logged in the period against the developer: assigned to them or to their parent."""
    label_names = label_names if label_names is not None else get_bug_label_names(workspace_id)
    if not label_names:
        return Issue.objects.none()
    against_developer = Q(issue_assignee__assignee_id=developer_id, issue_assignee__deleted_at__isnull=True) | Q(
        parent__issue_assignee__assignee_id=developer_id, parent__issue_assignee__deleted_at__isnull=True
    )
    return Issue.objects.filter(
        against_developer,
        id__in=bug_labelled_issue_ids(label_names),
        workspace_id=workspace_id,
        is_draft=False,
        created_at__date__gte=start,
        created_at__date__lte=end,
    ).distinct()


def compute_metric(kpi, developer_id, start, end):
    """
    Score one KPI for one developer. Returns None when there is nothing to score
    (e.g. no tracked work items for efficiency), so an empty month never reads as underperformance.
    """
    target = Decimal(kpi.target_value or 0)
    workspace_id = kpi.workspace_id

    if kpi.metric_type == KPIMetricType.TASK_COUNT:
        count = completed_issues(workspace_id, developer_id, start, end).count()
        if count == 0:
            return None
        score = Decimal(count) / target * 100 if target > 0 else Decimal(0)
        return {
            "raw_value": quantize(count),
            "score": quantize(score),
            "task_count": count,
            "effective_time_seconds": 0,
            "inputs": {"completed_count": count, "target_count": str(target)},
        }

    if kpi.metric_type == KPIMetricType.TASK_TIME_EFFICIENCY:
        default_target_seconds = int(target * 3600)
        issue_ids = completed_issues(workspace_id, developer_id, start, end).values("id")
        ratios = []
        total_effective = 0
        for tracking in IssueTimeTracking.objects.filter(issue_id__in=issue_ids):
            effective = tracking.effective_duration_seconds
            target_seconds = tracking.target_duration_seconds or default_target_seconds
            if effective <= 0 or target_seconds <= 0:
                continue
            ratios.append(Decimal(target_seconds) / Decimal(effective) * 100)
            total_effective += effective
        if not ratios:
            return None
        average = sum(ratios) / len(ratios)
        return {
            "raw_value": quantize(average),
            "score": quantize(average),
            "task_count": len(ratios),
            "effective_time_seconds": total_effective,
            "inputs": {"tracked_count": len(ratios), "default_target_hours": str(target)},
        }

    if kpi.metric_type == KPIMetricType.LOW_BUG_COUNT:
        label_names = get_bug_label_names(workspace_id)
        bugs = bug_issues(workspace_id, developer_id, start, end, label_names).count()
        # (target + 1) / (bugs + 1): at the acceptable count the score is 100%, zero bugs scores above it
        score = min(MAX_QUALITY_SCORE, (target + 1) / Decimal(bugs + 1) * 100)
        return {
            "raw_value": quantize(bugs),
            "score": quantize(score),
            "task_count": completed_issues(workspace_id, developer_id, start, end).count(),
            "effective_time_seconds": 0,
            "inputs": {"bug_count": bugs, "acceptable_bugs": str(target), "bug_labels": label_names},
        }

    return None


def match_level(levels, score):
    """The matching level with the highest lower bound, so overlapping ranges resolve upward."""
    matched = None
    for level in levels:
        if level.matches(score) and (matched is None or level.min_score >= matched.min_score):
            matched = level
    return matched


def serialize_reward(reward):
    return {"id": str(reward.id), "reward_type": reward.reward_type, "reward_value": reward.reward_value}


def build_snapshot(kpi, levels, level, inputs):
    return {
        "kpi": {
            "id": str(kpi.id),
            "name": kpi.name,
            "code": kpi.code,
            "metric_type": kpi.metric_type,
            "target_value": str(kpi.target_value),
        },
        "levels": [
            {
                "id": str(item.id),
                "name": item.name,
                "min_score": str(item.min_score),
                "max_score": None if item.max_score is None else str(item.max_score),
                "color_hex": item.color_hex,
                "is_underperformance": item.is_underperformance,
            }
            for item in levels
        ],
        "level_id": str(level.id) if level else None,
        "inputs": inputs,
    }


def evaluate_developer(workspace_id, developer_id, day, trigger_issue_id=None):
    """Append a fresh evaluation for every active KPI that has data. Returns the created evaluations."""
    start, end = month_bounds(day)
    evaluations = []
    kpis = KPIDefinition.objects.filter(workspace_id=workspace_id, is_active=True).prefetch_related(
        "levels", "levels__rewards"
    )
    for kpi in kpis:
        result = compute_metric(kpi, developer_id, start, end)
        if result is None:
            continue
        levels = sorted(kpi.levels.all(), key=lambda item: item.min_score)
        level = match_level(levels, result["score"])
        rewards = [serialize_reward(reward) for reward in level.rewards.all()] if level else []
        evaluations.append(
            KPIEvaluation.objects.create(
                workspace_id=workspace_id,
                developer_id=developer_id,
                kpi=kpi,
                metric_type=kpi.metric_type,
                period_start=start,
                period_end=end,
                score=result["score"],
                raw_value=result["raw_value"],
                task_count=result["task_count"],
                effective_time_seconds=result["effective_time_seconds"],
                performance_level=level,
                performance_level_name=level.name if level else "",
                rewards=rewards,
                snapshot=build_snapshot(kpi, levels, level, result["inputs"]),
                trigger_issue_id=trigger_issue_id,
            )
        )
    return evaluations


def latest_evaluations(workspace_id, period_start, developer_ids=None):
    """The current (latest) evaluation per (developer, kpi) for the period."""
    queryset = KPIEvaluation.objects.filter(
        workspace_id=workspace_id, period_start=period_start, kpi__isnull=False, kpi__is_active=True
    )
    if developer_ids is not None:
        queryset = queryset.filter(developer_id__in=developer_ids)
    return queryset.order_by("developer_id", "kpi_id", "-evaluated_at", "-created_at").distinct(
        "developer_id", "kpi_id"
    )
