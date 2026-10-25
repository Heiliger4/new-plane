# Django imports
from django.conf import settings
from django.db import models
from django.utils import timezone

# Module imports
from .project import ProjectBaseModel


class IssueTimeTracking(ProjectBaseModel):
    """
    Automatic and manual time spent on a work item.
    A lead's manual entry never overwrites the automatic duration; the effective time prefers the manual value.
    """

    issue = models.OneToOneField("db.Issue", on_delete=models.CASCADE, related_name="time_tracking")
    auto_start_time = models.DateTimeField(null=True, blank=True)
    auto_stop_time = models.DateTimeField(null=True, blank=True)
    automatic_duration_seconds = models.BigIntegerField(default=0)
    is_timer_running = models.BooleanField(default=False)

    # Optional per work item target, used by the efficiency KPI and the early completion rule
    target_duration_seconds = models.BigIntegerField(null=True, blank=True)

    # Manual Lead/Admin override
    manual_duration_seconds = models.BigIntegerField(null=True, blank=True)
    manual_set_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="manual_time_overrides",
    )
    manual_set_at = models.DateTimeField(null=True, blank=True)
    manual_reason = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name = "Issue Time Tracking"
        verbose_name_plural = "Issue Time Tracking"
        db_table = "issue_time_tracking"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.issue_id} {self.effective_duration_seconds}s"

    @property
    def effective_duration_seconds(self):
        if self.manual_duration_seconds is not None:
            return self.manual_duration_seconds
        return self.automatic_duration_seconds

    @property
    def is_manually_overridden(self):
        return self.manual_duration_seconds is not None

    def running_duration_seconds(self, now=None):
        """Automatic time including the currently running segment, for display."""
        if not self.is_timer_running or not self.auto_start_time:
            return self.automatic_duration_seconds
        now = now or timezone.now()
        return self.automatic_duration_seconds + max(0, int((now - self.auto_start_time).total_seconds()))


class IssueTimeTrackingLog(ProjectBaseModel):
    """Append-only audit trail of timer starts/stops and manual overrides."""

    class Event(models.TextChoices):
        TIMER_STARTED = "TIMER_STARTED", "Timer Started"
        TIMER_STOPPED = "TIMER_STOPPED", "Timer Stopped"
        MANUAL_SET = "MANUAL_SET", "Manual Time Set"
        MANUAL_CLEARED = "MANUAL_CLEARED", "Manual Time Cleared"
        TARGET_SET = "TARGET_SET", "Target Duration Set"

    tracking = models.ForeignKey(IssueTimeTracking, on_delete=models.CASCADE, related_name="logs")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="time_tracking_logs")
    event = models.CharField(max_length=32, choices=Event.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="time_tracking_logs",
    )
    state = models.ForeignKey("db.State", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    old_value = models.BigIntegerField(null=True, blank=True)
    new_value = models.BigIntegerField(null=True, blank=True)
    reason = models.TextField(blank=True, null=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Issue Time Tracking Log"
        verbose_name_plural = "Issue Time Tracking Logs"
        db_table = "issue_time_tracking_logs"
        ordering = ("-occurred_at",)

    def __str__(self):
        return f"{self.issue_id} {self.event}"
