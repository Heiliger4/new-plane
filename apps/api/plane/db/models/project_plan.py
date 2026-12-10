"""
A project's plan: phases of deliverables, each with a scope of real work (modules, work items, a release) its progress
comes from, a checklist of actions and a log of remarks; and the weekly status updates the plan is reported with.
"""

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel

# the phases a new plan starts with (the project edits them freely)
DEFAULT_PHASES = (
    "Product & design",
    "UI implementation",
    "API development",
    "Integration",
    "Infrastructure",
    "Quality assurance",
    "Change requests",
)


class PlanHealth(models.TextChoices):
    ON_TRACK = "on_track", "On track"
    AT_RISK = "at_risk", "At risk"
    OFF_TRACK = "off_track", "Off track"


class ProjectPlan(ProjectBaseModel):
    """One per project. Its baseline freezes the deliverables' dates, so later moves show as slips."""

    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="managed_plans"
    )
    baseline_at = models.DateTimeField(null=True, blank=True)
    baseline_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project"], condition=Q(deleted_at__isnull=True), name="project_plan_unique_when_not_deleted"
            )
        ]
        db_table = "project_plans"
        ordering = ("-created_at",)

    def __str__(self):
        return f"Plan <{self.project_id}>"


class PlanPhase(ProjectBaseModel):
    plan = models.ForeignKey(ProjectPlan, on_delete=models.CASCADE, related_name="phases")
    name = models.CharField(max_length=255)
    sort_order = models.FloatField(default=65535)

    class Meta:
        db_table = "plan_phases"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.name


class PlanDeliverable(ProjectBaseModel):
    """
    What will be delivered, by whom, by when. Its progress comes from its scope (see PlanDeliverableScope); with
    nothing in scope, the owner sets it by hand.
    """

    plan = models.ForeignKey(ProjectPlan, on_delete=models.CASCADE, related_name="deliverables")
    phase = models.ForeignKey(PlanPhase, on_delete=models.CASCADE, related_name="deliverables")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="plan_deliverables"
    )
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    # the dates when the baseline was set (empty for one added after it)
    baseline_start_date = models.DateField(null=True, blank=True)
    baseline_due_date = models.DateField(null=True, blank=True)
    added_after_baseline = models.BooleanField(default=False)
    # waiting on someone outside the team: who and why (the deliverable shows as Pending while set)
    pending_reason = models.CharField(max_length=500, blank=True, default="")
    # 0-100, used only while nothing is in scope
    manual_progress = models.PositiveSmallIntegerField(null=True, blank=True)
    sort_order = models.FloatField(default=65535)

    class Meta:
        db_table = "plan_deliverables"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.name


class PlanDeliverableScope(ProjectBaseModel):
    """One thing a deliverable's progress counts: a module (live: its work items as they change), a work item or a
    release (live too). Exactly one of the three is set."""

    deliverable = models.ForeignKey(PlanDeliverable, on_delete=models.CASCADE, related_name="scope")
    module = models.ForeignKey("db.Module", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    release = models.ForeignKey("db.ProjectRelease", on_delete=models.CASCADE, null=True, blank=True, related_name="+")

    class Meta:
        db_table = "plan_deliverable_scopes"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(module__isnull=False, issue__isnull=True, release__isnull=True)
                    | Q(module__isnull=True, issue__isnull=False, release__isnull=True)
                    | Q(module__isnull=True, issue__isnull=True, release__isnull=False)
                ),
                name="plan_deliverable_scope_one_target",
            ),
            models.UniqueConstraint(
                fields=["deliverable", "module"],
                condition=Q(deleted_at__isnull=True, module__isnull=False),
                name="plan_scope_unique_module",
            ),
            models.UniqueConstraint(
                fields=["deliverable", "issue"],
                condition=Q(deleted_at__isnull=True, issue__isnull=False),
                name="plan_scope_unique_issue",
            ),
            models.UniqueConstraint(
                fields=["deliverable", "release"],
                condition=Q(deleted_at__isnull=True, release__isnull=False),
                name="plan_scope_unique_release",
            ),
        ]


class PlanAction(ProjectBaseModel):
    """A short to-do under a deliverable, with a person and a deadline."""

    deliverable = models.ForeignKey(PlanDeliverable, on_delete=models.CASCADE, related_name="actions")
    title = models.CharField(max_length=500)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="plan_actions"
    )
    due_date = models.DateField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.FloatField(default=65535)

    class Meta:
        db_table = "plan_actions"
        ordering = ("sort_order", "created_at")


class PlanRemark(ProjectBaseModel):
    """A dated note on a deliverable; the latest one shows in the plan and the status update."""

    deliverable = models.ForeignKey(PlanDeliverable, on_delete=models.CASCADE, related_name="remarks")
    text = models.TextField()

    class Meta:
        db_table = "plan_remarks"
        ordering = ("-created_at",)


class PlanStatusUpdate(ProjectBaseModel):
    """
    The plan reported for one week: drafted by the system, given a health and risks by the PM, then published and
    frozen. `data` holds the plan as it stood (rows, totals, what changed since the last update).
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    plan = models.ForeignKey(ProjectPlan, on_delete=models.CASCADE, related_name="status_updates")
    week_start = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    health = models.CharField(max_length=16, choices=PlanHealth.choices, blank=True, default="")
    suggested_health = models.CharField(max_length=16, choices=PlanHealth.choices, blank=True, default="")
    risks = models.TextField(blank=True, default="")
    data = models.JSONField(default=dict)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # saved as it was because nobody published it by the end of the week
    auto_published = models.BooleanField(default=False)

    class Meta:
        db_table = "plan_status_updates"
        ordering = ("-week_start",)
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "week_start"],
                condition=Q(deleted_at__isnull=True),
                name="plan_status_update_one_per_week",
            )
        ]
