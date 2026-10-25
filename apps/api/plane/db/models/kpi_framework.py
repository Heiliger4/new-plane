"""
Storage for the Engineering KPI framework. The templates and dimensions themselves are code
(see plane.utils.kpi_framework); these tables only hold what a workspace configured or produced.
"""

# Django imports
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

# Module imports
from .workspace import WorkspaceBaseModel


class KPIVersionStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ACTIVE = "active", "Active"
    HISTORICAL = "historical", "Historical"


class KPITemplateVersion(WorkspaceBaseModel):
    """
    One version of a registered KPI template's weights and schedule rules in a workspace.
    Active and historical versions are immutable: editing them branches a new draft.
    """

    template_key = models.CharField(max_length=64)
    version = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=KPIVersionStatus.choices, default=KPIVersionStatus.DRAFT)
    # Work items starting on or after this date are scored with this version
    enforced_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    # [{"key", "weight", "enabled", "last_enabled_weight"}] in template order
    dimensions = models.JSONField(default=list)
    # {"day_cost_rate", "bonus_active", "penalty_active"}
    schedule_rules = models.JSONField(default=dict)

    class Meta:
        verbose_name = "KPI Template Version"
        verbose_name_plural = "KPI Template Versions"
        db_table = "kpi_template_versions"
        ordering = ("template_key", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "template_key", "version"],
                condition=Q(deleted_at__isnull=True),
                name="kpi_template_version_unique_version",
            ),
            models.UniqueConstraint(
                fields=["workspace", "template_key"],
                condition=Q(deleted_at__isnull=True, status="active"),
                name="kpi_template_version_single_active",
            ),
        ]

    def __str__(self):
        return f"{self.template_key} {self.version} ({self.status})"


class KPICustomTemplate(WorkspaceBaseModel):
    """A KPI template a workspace created from the UI. It starts from a registered template's dimensions."""

    key = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    base_template_key = models.CharField(max_length=64)

    class Meta:
        verbose_name = "KPI Custom Template"
        verbose_name_plural = "KPI Custom Templates"
        db_table = "kpi_custom_templates"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "key"],
                condition=Q(deleted_at__isnull=True),
                name="kpi_custom_template_unique_key",
            )
        ]

    def __str__(self):
        return self.name


class KPIMemberRating(WorkspaceBaseModel):
    """
    A lead's (or director's) periodic rating of a teamspace member on a rating dimension.
    Rows are append-only; the latest row per (team, ratee, dimension) is the current rating.
    """

    team = models.ForeignKey("db.ProjectTeam", on_delete=models.CASCADE, related_name="kpi_ratings")
    ratee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kpi_ratings_received")
    rater = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="kpi_ratings_given"
    )
    dimension_key = models.CharField(max_length=64)
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    rated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "KPI Member Rating"
        verbose_name_plural = "KPI Member Ratings"
        db_table = "kpi_member_ratings"
        ordering = ("-rated_at",)
        indexes = [
            models.Index(fields=["team", "ratee", "dimension_key", "-rated_at"], name="kpi_rating_latest_idx"),
        ]

    def __str__(self):
        return f"{self.ratee_id} {self.dimension_key} {self.score}"


class KPICalculationTrigger(models.TextChoices):
    MANUAL = "manual", "Manual"
    SCHEDULED = "scheduled", "Scheduled"


class KPICalculationStatus(models.TextChoices):
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


class KPICalculationRun(WorkspaceBaseModel):
    trigger = models.CharField(max_length=16, choices=KPICalculationTrigger.choices)
    status = models.CharField(max_length=16, choices=KPICalculationStatus.choices, default=KPICalculationStatus.RUNNING)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    period_start = models.DateField()
    period_end = models.DateField()
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    record_count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True, default="")
    # Data source name -> "live" | "cached" | "mock" | "failed"
    source_status = models.JSONField(default=dict)

    class Meta:
        verbose_name = "KPI Calculation Run"
        verbose_name_plural = "KPI Calculation Runs"
        db_table = "kpi_calculation_runs"
        ordering = ("-started_at",)

    def __str__(self):
        return f"{self.workspace_id} {self.trigger} {self.status}"


class KPIScoreSnapshot(WorkspaceBaseModel):
    """One member's score in one teamspace for one calculation run, with its full breakdown."""

    run = models.ForeignKey(KPICalculationRun, on_delete=models.CASCADE, related_name="snapshots")
    team = models.ForeignKey("db.ProjectTeam", on_delete=models.SET_NULL, null=True, related_name="kpi_snapshots")
    # The workspace teamspace (global team) the score is grouped under: the project teamspace's own, or for people
    # in no project teamspace, their team (they are scored across all their projects, with no project teamspace)
    global_team = models.ForeignKey(
        "db.GlobalTeam", on_delete=models.SET_NULL, null=True, blank=True, related_name="kpi_snapshots"
    )
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="kpi_snapshots")
    template_key = models.CharField(max_length=64)
    version = models.CharField(max_length=32)
    period_start = models.DateField()
    overall_score = models.DecimalField(max_digits=8, decimal_places=2)
    # The member's best score across their teamspaces in this run; this row is the one that ranks
    is_best = models.BooleanField(default=False)
    is_lead = models.BooleanField(default=False)
    dimensions = models.JSONField(default=list)
    lifecycle = models.JSONField(default=dict)
    warnings = models.JSONField(default=list)

    class Meta:
        verbose_name = "KPI Score Snapshot"
        verbose_name_plural = "KPI Score Snapshots"
        db_table = "kpi_score_snapshots"
        ordering = ("-overall_score",)
        indexes = [models.Index(fields=["run", "member"], name="kpi_snapshot_run_member_idx")]

    def __str__(self):
        return f"{self.member_id} {self.overall_score}"
