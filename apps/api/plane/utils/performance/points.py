"""Event-driven point allocation and underperformance flagging."""

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Q

# Module imports
from plane.db.models import (
    DeveloperPointLedger,
    DeveloperPointRule,
    Issue,
    IssueAssignee,
    IssueRelation,
    IssueTimeTracking,
    KPIDefinition,
    KPIMetricType,
    PointTrigger,
    ProjectTeam,
    UnderperformanceFlag,
)
from plane.db.models.state import StateGroup

from .scoring import bug_labelled_issue_ids, get_bug_label_names

DEFAULT_EARLY_PERCENT = 20
DEFAULT_STREAK_LENGTH = 5
STREAK_LOOKBACK = 200


def active_rules(workspace_id, trigger):
    return list(DeveloperPointRule.objects.filter(workspace_id=workspace_id, trigger_event=trigger, is_active=True))


def award(rule, developer_id, reason, dedupe_key, issue_id=None):
    """Write one ledger entry; the same event (dedupe key) never awards twice."""
    try:
        with transaction.atomic():
            return DeveloperPointLedger.objects.create(
                workspace_id=rule.workspace_id,
                developer_id=developer_id,
                rule=rule,
                trigger_event=rule.trigger_event,
                points_awarded=rule.awarded_points,
                reason=reason[:255],
                issue_id=issue_id,
                dedupe_key=f"{rule.id}:{dedupe_key}"[:255],
            )
    except IntegrityError:
        return None


def assignee_ids(issue_id):
    return list(IssueAssignee.objects.filter(issue_id=issue_id).values_list("assignee_id", flat=True))


def default_target_seconds(workspace_id):
    kpi = (
        KPIDefinition.objects.filter(
            workspace_id=workspace_id, metric_type=KPIMetricType.TASK_TIME_EFFICIENCY, is_active=True
        )
        .order_by("sort_order", "created_at")
        .first()
    )
    return int(kpi.target_value * 3600) if kpi and kpi.target_value else None


def is_on_time(issue):
    return bool(issue.target_date and issue.completed_at and issue.completed_at.date() <= issue.target_date)


def on_time_streak(workspace_id, developer_id):
    """Consecutive on-time completions, most recent first, among work items that had a due date."""
    issues = (
        Issue.objects.filter(
            workspace_id=workspace_id,
            is_draft=False,
            state__group=StateGroup.COMPLETED.value,
            completed_at__isnull=False,
            target_date__isnull=False,
            issue_assignee__assignee_id=developer_id,
            issue_assignee__deleted_at__isnull=True,
        )
        .distinct()
        .order_by("-completed_at")
        .only("id", "target_date", "completed_at")[:STREAK_LOOKBACK]
    )
    streak = 0
    for issue in issues:
        if not is_on_time(issue):
            break
        streak += 1
    return streak


def allocate_completion_points(issue):
    """Points for a work item entering a completed state."""
    workspace_id = issue.workspace_id
    developers = assignee_ids(issue.id)
    if not developers:
        return []
    entries = []

    if issue.priority in ("urgent", "high"):
        for rule in active_rules(workspace_id, PointTrigger.HIGH_PRIORITY_TASK_CLOSED):
            for developer_id in developers:
                entries.append(
                    award(
                        rule,
                        developer_id,
                        f"Closed {issue.priority} priority work item",
                        f"{issue.id}:{developer_id}",
                        issue.id,
                    )
                )

    early_rules = active_rules(workspace_id, PointTrigger.TASK_COMPLETED_EARLY)
    if early_rules:
        tracking = IssueTimeTracking.objects.filter(issue_id=issue.id).first()
        effective = tracking.effective_duration_seconds if tracking else 0
        target = (tracking.target_duration_seconds if tracking else None) or default_target_seconds(workspace_id)
        if effective > 0 and target:
            for rule in early_rules:
                percent = rule.threshold if rule.threshold is not None else DEFAULT_EARLY_PERCENT
                if effective <= target * (100 - percent) / 100:
                    for developer_id in developers:
                        entries.append(
                            award(
                                rule,
                                developer_id,
                                f"Completed at least {percent}% ahead of target",
                                f"{issue.id}:{developer_id}",
                                issue.id,
                            )
                        )

    streak_rules = active_rules(workspace_id, PointTrigger.ON_TIME_DELIVERY_STREAK)
    if streak_rules and is_on_time(issue):
        for developer_id in developers:
            streak = on_time_streak(workspace_id, developer_id)
            for rule in streak_rules:
                length = rule.threshold or DEFAULT_STREAK_LENGTH
                if streak > 0 and streak % length == 0:
                    entries.append(
                        award(
                            rule,
                            developer_id,
                            f"{streak} consecutive on-time deliveries",
                            f"{issue.id}:{developer_id}",
                            issue.id,
                        )
                    )

    return [entry for entry in entries if entry is not None]


def allocate_code_review_points(review):
    if review.approval_status != review.ApprovalStatus.APPROVED:
        return []
    entries = [
        award(rule, review.reviewer_id, "Code review approved", f"review:{review.id}", review.issue_id)
        for rule in active_rules(review.workspace_id, PointTrigger.CODE_REVIEW_APPROVED)
    ]
    return [entry for entry in entries if entry is not None]


def regression_targets(issue):
    """Completed work items this bug was logged against: its parent and any related work item."""
    related_ids = set(
        IssueRelation.objects.filter(issue_id=issue.id).values_list("related_issue_id", flat=True)
    ) | set(IssueRelation.objects.filter(related_issue_id=issue.id).values_list("issue_id", flat=True))
    if issue.parent_id:
        related_ids.add(issue.parent_id)
    related_ids.discard(issue.id)
    if not related_ids:
        return []
    return list(
        Issue.objects.filter(id__in=related_ids, state__group=StateGroup.COMPLETED.value).values_list("id", flat=True)
    )


def is_bug(issue):
    names = get_bug_label_names(issue.workspace_id)
    return bool(names) and Issue.objects.filter(id=issue.id, id__in=bug_labelled_issue_ids(names)).exists()


def allocate_regression_penalties(issue):
    """Deduct points from whoever delivered the completed work a regression bug was logged against."""
    rules = active_rules(issue.workspace_id, PointTrigger.REGRESSION_BUG_LOGGED)
    if not rules or not is_bug(issue):
        return []
    entries = []
    for target_id in regression_targets(issue):
        for developer_id in assignee_ids(target_id):
            for rule in rules:
                entries.append(
                    award(
                        rule,
                        developer_id,
                        "Regression bug logged against completed work",
                        f"bug:{issue.id}:{target_id}:{developer_id}",
                        issue.id,
                    )
                )
    return [entry for entry in entries if entry is not None]


def has_active_regression_rule(workspace_id):
    return DeveloperPointRule.objects.filter(
        workspace_id=workspace_id, trigger_event=PointTrigger.REGRESSION_BUG_LOGGED, is_active=True
    ).exists()


def raise_underperformance_flags(evaluations):
    """Open one flag per (developer, KPI) when an evaluation lands in an underperformance level."""
    flags = []
    for evaluation in evaluations:
        level = evaluation.performance_level
        if not level or not level.is_underperformance:
            continue
        already_open = UnderperformanceFlag.objects.filter(
            ~Q(status=UnderperformanceFlag.Status.RESOLVED),
            workspace_id=evaluation.workspace_id,
            developer_id=evaluation.developer_id,
            kpi_id=evaluation.kpi_id,
        ).exists()
        if already_open:
            continue
        # one of the leads of a teamspace the developer is in (not the developer)
        team_lead_id = (
            ProjectTeam.leads.through.objects.filter(
                projectteam__workspace_id=evaluation.workspace_id,
                projectteam__team_members__member_id=evaluation.developer_id,
                projectteam__team_members__deleted_at__isnull=True,
            )
            .exclude(user_id=evaluation.developer_id)
            .values_list("user_id", flat=True)
            .first()
        )
        flags.append(
            UnderperformanceFlag.objects.create(
                workspace_id=evaluation.workspace_id,
                developer_id=evaluation.developer_id,
                team_lead_id=team_lead_id,
                kpi_id=evaluation.kpi_id,
                evaluation=evaluation,
            )
        )
    return flags


def allocate_release_points(workspace_id, release_key, issue_ids, reason="Release shipped with zero bugs"):
    """
    ZERO_BUGS_IN_RELEASE: reward everyone assigned to a shipped release's work items when no bug was logged
    against them. Call this from the release flow once releases exist; `release_key` identifies the release.
    """
    rules = active_rules(workspace_id, PointTrigger.ZERO_BUGS_IN_RELEASE)
    issue_ids = list(issue_ids)
    if not rules or not issue_ids:
        return []
    names = get_bug_label_names(workspace_id)
    if names:
        bugs = Issue.objects.filter(id__in=bug_labelled_issue_ids(names)).filter(
            Q(parent_id__in=issue_ids)
            | Q(issue_relation__related_issue_id__in=issue_ids)
            | Q(issue_related__issue_id__in=issue_ids)
        )
        if bugs.exists():
            return []
    developers = set(
        IssueAssignee.objects.filter(issue_id__in=issue_ids).values_list("assignee_id", flat=True)
    )
    entries = [
        award(rule, developer_id, reason, f"release:{release_key}:{developer_id}")
        for rule in rules
        for developer_id in developers
    ]
    return [entry for entry in entries if entry is not None]
