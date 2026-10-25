# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel

BASE_ROLE_CHOICES = ((20, "Admin"), (15, "Member"), (5, "Guest"))


class WorkspaceRole(BaseModel):
    """
    A named workspace role. It inherits the app's built-in access from `base_role` (Admin, Member or
    Guest), so every existing permission check keeps working, and grants extra feature permissions
    from plane.utils.permissions.registry. Admin, Member, Guest and Director are built in.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="custom_roles")
    key = models.CharField(max_length=64)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default="")
    base_role = models.PositiveSmallIntegerField(choices=BASE_ROLE_CHOICES, default=15)
    # Feature permission keys this role grants on top of its base role
    permissions = models.JSONField(default=list)
    is_system = models.BooleanField(default=False)
    sort_order = models.FloatField(default=65535)

    class Meta:
        verbose_name = "Workspace Role"
        verbose_name_plural = "Workspace Roles"
        db_table = "workspace_roles"
        ordering = ("sort_order", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "key"],
                condition=Q(deleted_at__isnull=True),
                name="workspace_role_unique_key",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.base_role})"
