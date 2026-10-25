# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

from .project import ProjectBaseModel


class ProjectRelease(ProjectBaseModel):
    """
    A versioned deliverable scoped to exactly one project. Its scope can only hold
    work items from the same project.
    """

    class Status(models.TextChoices):
        UNRELEASED = "unreleased", "Unreleased"
        RELEASED = "released", "Released"
        CANCELLED = "cancelled", "Cancelled"

    name = models.CharField(max_length=255, verbose_name="Release Name")
    description_html = models.TextField(blank=True, default="<p></p>")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.UNRELEASED)
    tag = models.CharField(max_length=64, blank=True, default="")
    target_date = models.DateField(null=True, blank=True)
    actual_date = models.DateField(null=True, blank=True)
    lead = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lead_releases",
    )
    changelog_html = models.TextField(blank=True, default="<p></p>")
    sort_order = models.FloatField(default=65535)

    class Meta:
        unique_together = ["name", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "project"],
                condition=Q(deleted_at__isnull=True),
                name="project_release_unique_name_project_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Release"
        verbose_name_plural = "Project Releases"
        db_table = "project_releases"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.name} <{self.project_id}>"


class ProjectReleaseIssue(ProjectBaseModel):
    release = models.ForeignKey(ProjectRelease, on_delete=models.CASCADE, related_name="release_issues")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="issue_releases")

    class Meta:
        unique_together = ["release", "issue", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["release", "issue"],
                condition=Q(deleted_at__isnull=True),
                name="project_release_issue_unique_release_issue_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Release Work Item"
        verbose_name_plural = "Project Release Work Items"
        db_table = "project_release_issues"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.release_id} {self.issue_id}"


class ProjectReleaseLabel(ProjectBaseModel):
    """Project labels used to categorise a release (e.g. Mobile, UI/UX, Critical)."""

    release = models.ForeignKey(ProjectRelease, on_delete=models.CASCADE, related_name="release_labels")
    label = models.ForeignKey("db.Label", on_delete=models.CASCADE, related_name="label_releases")

    class Meta:
        unique_together = ["release", "label", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["release", "label"],
                condition=Q(deleted_at__isnull=True),
                name="project_release_label_unique_release_label_when_deleted_at_null",
            )
        ]
        verbose_name = "Project Release Label"
        verbose_name_plural = "Project Release Labels"
        db_table = "project_release_labels"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.release_id} {self.label_id}"
