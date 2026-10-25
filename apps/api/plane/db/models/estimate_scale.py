"""
The workspace's estimate scale: one six-level scale every project follows, and the KPI points each level is
worth (dated, so a change only applies to work that starts on or after its date). The logic lives in
plane.utils.estimate_scale.
"""

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .estimate import EstimateType
from .workspace import WorkspaceBaseModel


class WorkspaceEstimateScale(WorkspaceBaseModel):
    type = models.CharField(max_length=32, choices=EstimateType.choices, default=EstimateType.CATEGORIES)
    template = models.CharField(max_length=32, default="t_shirt_sizes")
    # [{"key": 1-6, "name", "description"}] from the easiest level to the hardest
    levels = models.JSONField(default=list)

    class Meta:
        verbose_name = "Workspace Estimate Scale"
        verbose_name_plural = "Workspace Estimate Scales"
        db_table = "workspace_estimate_scales"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"],
                condition=Q(deleted_at__isnull=True),
                name="workspace_estimate_scale_unique_workspace",
            )
        ]

    def __str__(self):
        return f"{self.workspace_id} {self.template}"


class EstimateScalePoints(WorkspaceBaseModel):
    """The KPI points of each level for work items starting on or after `effective_from`."""

    effective_from = models.DateField()
    # Six increasing numbers, level 1 first
    points = models.JSONField(default=list)

    class Meta:
        verbose_name = "Estimate Scale Points"
        verbose_name_plural = "Estimate Scale Points"
        db_table = "estimate_scale_points"
        ordering = ("effective_from",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "effective_from"],
                condition=Q(deleted_at__isnull=True),
                name="estimate_scale_points_unique_date",
            )
        ]

    def __str__(self):
        return f"{self.workspace_id} {self.effective_from} {self.points}"
