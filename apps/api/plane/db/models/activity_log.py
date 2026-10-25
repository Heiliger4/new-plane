# Django imports
from django.conf import settings
from django.db import models
from django.utils import timezone


class WorkspaceActivityLog(models.Model):
    """
    One change someone made in a workspace (created, updated, deleted, or another action), recorded for the
    workspace's activity log. Kept for 30 days. Written by plane.middleware.activity_log for every successful
    write to the workspace's API, so nothing has to remember to log itself.
    """

    ACTION_CHOICES = (
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("action", "Action"),
    )

    id = models.BigAutoField(primary_key=True)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="activity_logs")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    # what was acted on, e.g. "issue", "project", "cycle", "comment", "member"
    resource_type = models.CharField(max_length=64)
    resource_id = models.CharField(max_length=64, blank=True, default="")
    resource_name = models.CharField(max_length=500, blank=True, default="")
    # what it belongs to, e.g. the work item a comment is on
    parent_type = models.CharField(max_length=64, blank=True, default="")
    parent_id = models.CharField(max_length=64, blank=True, default="")
    parent_name = models.CharField(max_length=500, blank=True, default="")
    # e.g. "archive", "restore", "join", "transfer" when the URL names a specific action
    verb = models.CharField(max_length=64, blank=True, default="")
    project_id = models.UUIDField(null=True, blank=True)
    project_name = models.CharField(max_length=255, blank=True, default="")
    # the fields sent with the change: [{"field": "state_id", "value": "..."}], secrets removed
    changes = models.JSONField(default=list)
    method = models.CharField(max_length=8)
    path = models.CharField(max_length=500)
    status_code = models.PositiveSmallIntegerField()
    via_api_token = models.BooleanField(default=False)
    ip_address = models.CharField(max_length=64, blank=True, default="")
    user_agent = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "Workspace Activity Log"
        verbose_name_plural = "Workspace Activity Logs"
        db_table = "workspace_activity_logs"
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["workspace", "-created_at"], name="ws_activity_ws_created_idx")]

    def __str__(self):
        return f"{self.actor_id} {self.action} {self.resource_type} {self.resource_name}"
