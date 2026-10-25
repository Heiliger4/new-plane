# Django imports
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q

# Module imports
from .project import ProjectBaseModel


class StateTimerConfig(ProjectBaseModel):
    """
    Marks the workflow state that starts and the one that stops the automatic work item timer.
    At most one state per project may start the timer and at most one may stop it.
    """

    state = models.OneToOneField("db.State", on_delete=models.CASCADE, related_name="timer_config")
    is_timer_start = models.BooleanField(default=False)
    is_timer_stop = models.BooleanField(default=False)

    class Meta:
        verbose_name = "State Timer Config"
        verbose_name_plural = "State Timer Configs"
        db_table = "state_timer_configs"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(is_timer_start=True, deleted_at__isnull=True),
                name="state_timer_single_start_per_project",
            ),
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(is_timer_stop=True, deleted_at__isnull=True),
                name="state_timer_single_stop_per_project",
            ),
        ]

    def __str__(self):
        return f"{self.state_id} start={self.is_timer_start} stop={self.is_timer_stop}"

    def save(self, *args, **kwargs):
        if self.is_timer_start and self.is_timer_stop:
            raise ValidationError("A state cannot both start and stop the timer.")
        if self.state_id and not self.project_id:
            self.project_id = self.state.project_id

        with transaction.atomic():
            # Single-state rule: claiming a flag releases it from every other state in the project
            others = StateTimerConfig.objects.filter(project_id=self.project_id).exclude(pk=self.pk)
            if self.is_timer_start:
                others.filter(is_timer_start=True).update(is_timer_start=False)
            if self.is_timer_stop:
                others.filter(is_timer_stop=True).update(is_timer_stop=False)
            super().save(*args, **kwargs)
