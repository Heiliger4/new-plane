# Django imports
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

# Module imports
from .base import BaseModel
from .project import ProjectBaseModel
from .workspace import WorkspaceBaseModel

DEFAULT_BUG_LABEL_NAMES = ["bug", "regression", "defect"]


def get_default_bug_label_names():
    return list(DEFAULT_BUG_LABEL_NAMES)


class KPIMetricType(models.TextChoices):
    TASK_COUNT = "TASK_COUNT", "Task Count Volume Metric"
    TASK_TIME_EFFICIENCY = "TASK_TIME_EFFICIENCY", "Task Time Efficiency Metric"
    LOW_BUG_COUNT = "LOW_BUG_COUNT", "Minimal Issues Logged Quality Metric"


class KPIRewardType(models.TextChoices):
    SALARY_INCREASE = "SALARY_INCREASE", "Percentage Salary Increase"
    POINTS = "POINTS", "Points Allocation"
    EMPLOYEE_OF_THE_MONTH = "EMPLOYEE_OF_THE_MONTH", "Employee of the Month Spotlight"
    CUSTOM = "CUSTOM", "Custom Perk Description"


class PointTrigger(models.TextChoices):
    TASK_COMPLETED_EARLY = "TASK_COMPLETED_EARLY", "Task Completed Early"
    HIGH_PRIORITY_TASK_CLOSED = "HIGH_PRIORITY_TASK_CLOSED", "Urgent/High Priority Task Closed"
    ZERO_BUGS_IN_RELEASE = "ZERO_BUGS_IN_RELEASE", "Zero Bug Release Shipped"
    CODE_REVIEW_APPROVED = "CODE_REVIEW_APPROVED", "Code Review Approved"
    ON_TIME_DELIVERY_STREAK = "ON_TIME_DELIVERY_STREAK", "On-Time Delivery Streak"
    REGRESSION_BUG_LOGGED = "REGRESSION_BUG_LOGGED", "Regression Bug Logged Penalty"


class WorkspacePerformanceSetting(BaseModel):
    """Workspace level knobs for the performance module and the dashboard spotlight."""

    workspace = models.OneToOneField(
        "db.Workspace", on_delete=models.CASCADE, related_name="performance_setting"
    )
    is_spotlight_enabled = models.BooleanField(default=True)
    award_display_count = models.PositiveSmallIntegerField(
        default=5, validators=[MinValueValidator(3), MaxValueValidator(20)]
    )
    leaderboard_size = models.PositiveSmallIntegerField(default=5)
    # Work items carrying one of these labels (case-insensitive) count as bugs
    bug_label_names = models.JSONField(default=get_default_bug_label_names)

    class Meta:
        verbose_name = "Workspace Performance Setting"
        verbose_name_plural = "Workspace Performance Settings"
        db_table = "workspace_performance_settings"

    def __str__(self):
        return f"{self.workspace_id}"


class KPIDefinition(WorkspaceBaseModel):
    """
    An open-ended KPI. `target_value` reads per metric:
    TASK_COUNT -> completed work items per month,
    TASK_TIME_EFFICIENCY -> default target hours per work item,
    LOW_BUG_COUNT -> acceptable bugs per month.
    """

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    metric_type = models.CharField(max_length=50, choices=KPIMetricType.choices)
    target_value = models.DecimalField(max_digits=12, decimal_places=2, default=100)
    is_active = models.BooleanField(default=True)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "KPI Definition"
        verbose_name_plural = "KPI Definitions"
        db_table = "kpi_definitions"
        ordering = ("sort_order", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "code"],
                condition=Q(deleted_at__isnull=True),
                name="kpi_definition_unique_code_per_workspace",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.metric_type})"


class KPIPerformanceLevel(WorkspaceBaseModel):
    kpi = models.ForeignKey(KPIDefinition, on_delete=models.CASCADE, related_name="levels")
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    min_score = models.DecimalField(max_digits=8, decimal_places=2)
    # null means open-ended at the top, e.g. "> 125%"
    max_score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    color_hex = models.CharField(max_length=20, default="#3B82F6")
    # Reaching this level raises an underperformance flag for early intervention
    is_underperformance = models.BooleanField(default=False)

    class Meta:
        verbose_name = "KPI Performance Level"
        verbose_name_plural = "KPI Performance Levels"
        db_table = "kpi_performance_levels"
        ordering = ("min_score",)

    def __str__(self):
        return f"{self.name} [{self.min_score}, {self.max_score}]"

    def matches(self, score):
        if score < self.min_score:
            return False
        return self.max_score is None or score <= self.max_score


class KPIReward(WorkspaceBaseModel):
    performance_level = models.ForeignKey(KPIPerformanceLevel, on_delete=models.CASCADE, related_name="rewards")
    reward_type = models.CharField(max_length=50, choices=KPIRewardType.choices)
    # e.g. "5% Salary Increase", "200", "Extra day off"
    reward_value = models.CharField(max_length=255)

    class Meta:
        verbose_name = "KPI Reward"
        verbose_name_plural = "KPI Rewards"
        db_table = "kpi_rewards"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.reward_type}: {self.reward_value}"


class KPIEvaluation(WorkspaceBaseModel):
    """
    Snapshot of one developer's score on one KPI for a period. Rows are append-only: nothing in the
    module updates them, and `snapshot` freezes the KPI, level and reward configuration in effect.
    The latest row for (developer, kpi, period) is the current one.
    """

    developer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kpi_evaluations")
    kpi = models.ForeignKey(KPIDefinition, on_delete=models.SET_NULL, null=True, related_name="evaluations")
    metric_type = models.CharField(max_length=50, choices=KPIMetricType.choices)
    period_start = models.DateField()
    period_end = models.DateField()
    score = models.DecimalField(max_digits=10, decimal_places=2)
    raw_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    task_count = models.PositiveIntegerField(default=0)
    effective_time_seconds = models.BigIntegerField(default=0)
    performance_level = models.ForeignKey(
        KPIPerformanceLevel, on_delete=models.SET_NULL, null=True, blank=True, related_name="evaluations"
    )
    performance_level_name = models.CharField(max_length=100, blank=True, default="")
    rewards = models.JSONField(default=list)
    snapshot = models.JSONField(default=dict)
    trigger_issue = models.ForeignKey("db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    evaluated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "KPI Evaluation"
        verbose_name_plural = "KPI Evaluations"
        db_table = "kpi_evaluations"
        ordering = ("-evaluated_at",)
        indexes = [
            models.Index(fields=["workspace", "period_start", "developer"], name="kpi_eval_ws_period_dev_idx"),
        ]

    def __str__(self):
        return f"{self.developer_id} {self.metric_type} {self.score}"


class CodeReviewLog(ProjectBaseModel):
    class ApprovalStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        CHANGES_REQUESTED = "changes_requested", "Changes Requested"

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="code_reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_given")
    lead_or_director = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews_supervised",
    )
    pull_request_url = models.URLField(max_length=1024, blank=True, default="")
    comments_count = models.PositiveIntegerField(default=0)
    approval_status = models.CharField(max_length=32, choices=ApprovalStatus.choices, default=ApprovalStatus.PENDING)
    review_duration_seconds = models.BigIntegerField(default=0)
    quality_score = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    notes = models.TextField(blank=True, default="")
    reviewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Code Review Log"
        verbose_name_plural = "Code Review Logs"
        db_table = "code_review_logs"
        ordering = ("-reviewed_at",)

    def __str__(self):
        return f"{self.issue_id} by {self.reviewer_id}: {self.approval_status}"


class UnderperformanceFlag(WorkspaceBaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COACHING_IN_PROGRESS = "coaching_in_progress", "Coaching In Progress"
        RESOLVED = "resolved", "Resolved"

    developer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="underperformance_flags"
    )
    team_lead = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="flags_to_review"
    )
    director = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="director_flags"
    )
    kpi = models.ForeignKey(KPIDefinition, on_delete=models.SET_NULL, null=True, related_name="underperformance_flags")
    evaluation = models.ForeignKey(KPIEvaluation, on_delete=models.CASCADE, related_name="underperformance_snapshots")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.ACTIVE)
    action_plan_notes = models.TextField(blank=True, default="")
    improvement_target = models.TextField(blank=True, default="")
    follow_up_date = models.DateField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Underperformance Flag"
        verbose_name_plural = "Underperformance Flags"
        db_table = "underperformance_flags"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.developer_id} {self.status}"


class AwardImage(WorkspaceBaseModel):
    title = models.CharField(max_length=255)
    asset = models.ForeignKey("db.FileAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    # External image link, used when no uploaded asset is attached
    image_url = models.URLField(max_length=1024, blank=True, default="")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict)

    class Meta:
        verbose_name = "Award Image"
        verbose_name_plural = "Award Images"
        db_table = "award_images"
        ordering = ("display_order", "created_at")

    def __str__(self):
        return self.title


class DeveloperPointRule(WorkspaceBaseModel):
    name = models.CharField(max_length=255)
    trigger_event = models.CharField(max_length=64, choices=PointTrigger.choices)
    points_delta = models.IntegerField()  # Positive (+50) or negative (-20)
    multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=1)
    # Early completion: percent ahead of target. Delivery streak: streak length.
    threshold = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Developer Point Rule"
        verbose_name_plural = "Developer Point Rules"
        db_table = "developer_point_rules"
        ordering = ("created_at",)

    def __str__(self):
        return f"{self.name} ({self.trigger_event} {self.points_delta})"

    @property
    def awarded_points(self):
        return int(round(self.points_delta * float(self.multiplier)))


class DeveloperPointLedger(WorkspaceBaseModel):
    developer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="point_ledger")
    rule = models.ForeignKey(
        DeveloperPointRule, on_delete=models.SET_NULL, null=True, blank=True, related_name="ledger"
    )
    trigger_event = models.CharField(max_length=64, choices=PointTrigger.choices)
    points_awarded = models.IntegerField()
    reason = models.CharField(max_length=255)
    issue = models.ForeignKey("db.Issue", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    # Makes allocation idempotent: the same event never awards twice
    dedupe_key = models.CharField(max_length=255)

    class Meta:
        verbose_name = "Developer Point Ledger Entry"
        verbose_name_plural = "Developer Point Ledger"
        db_table = "developer_point_ledger"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=["workspace", "dedupe_key"], name="point_ledger_unique_dedupe_key"),
        ]

    def __str__(self):
        return f"{self.developer_id} {self.points_awarded}"
