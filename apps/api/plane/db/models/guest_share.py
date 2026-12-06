# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel


class WorkItemGuestShare(ProjectBaseModel):
    """
    A work item shared with one of the project's guests. Guests see the work items they created and the ones shared
    with them (unless the project lets guests see everything).
    """

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="guest_shares")
    guest = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shared_work_items")

    class Meta:
        verbose_name = "Work Item Guest Share"
        verbose_name_plural = "Work Item Guest Shares"
        db_table = "work_item_guest_shares"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "guest"],
                condition=Q(deleted_at__isnull=True),
                name="work_item_guest_share_unique_issue_guest_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.issue_id} {self.guest_id}"
