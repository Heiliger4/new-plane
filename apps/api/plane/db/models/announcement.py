# Django imports
from django.db import models

# Module imports
from .base import BaseModel


class WorkspaceAnnouncement(BaseModel):
    """
    The banner on a workspace's home page, managed by its admins. Turning it off hides it but keeps what was written,
    so it can be switched on again as it was.
    """

    class Format(models.TextChoices):
        TEXT = "text", "Text"
        IMAGE = "image", "Image"

    class Kind(models.TextChoices):
        INFO = "info", "Information"
        SUCCESS = "success", "Success"
        CRITICAL = "critical", "Security"

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="announcement")
    is_enabled = models.BooleanField(default=False)
    format = models.CharField(max_length=10, choices=Format.choices, default=Format.TEXT)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.INFO)
    title = models.CharField(max_length=160, blank=True, default="")
    description = models.TextField(max_length=1000, blank=True, default="")
    image_asset = models.ForeignKey(
        "db.FileAsset", on_delete=models.SET_NULL, null=True, blank=True, related_name="workspace_announcements"
    )

    class Meta:
        verbose_name = "Workspace Announcement"
        verbose_name_plural = "Workspace Announcements"
        db_table = "workspace_announcements"

    def __str__(self):
        return f"{self.workspace_id} announcement ({'on' if self.is_enabled else 'off'})"


class WorkspaceAnnouncementRead(BaseModel):
    """
    A member marked the announcement as read: it stays hidden for them, on every device, until an admin changes it
    (its updated_at moves past the version they read).
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="announcement_reads")
    user = models.ForeignKey("db.User", on_delete=models.CASCADE, related_name="announcement_reads")
    # the announcement's updated_at when it was read
    announcement_updated_at = models.DateTimeField()
    read_at = models.DateTimeField()

    class Meta:
        verbose_name = "Workspace Announcement Read"
        verbose_name_plural = "Workspace Announcement Reads"
        db_table = "workspace_announcement_reads"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user"],
                condition=models.Q(deleted_at__isnull=True),
                name="workspace_announcement_read_unique_workspace_user_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.user_id} read {self.workspace_id} announcement at {self.read_at}"
