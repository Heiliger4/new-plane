"""Work item post_save listener for the workflow: a step done starts the next steps. Never breaks a save."""

# Django imports
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

# Module imports
from plane.db.models import Issue
from plane.utils.exception_logger import log_exception


@receiver(post_save, sender=Issue, dispatch_uid="workflow_step_state_changed")
def handle_workflow_step(sender, instance, created, raw=False, **kwargs):
    if raw or created or instance.is_draft:
        return
    if "state_id" not in getattr(instance, "_changes_on_save", []):
        return
    try:
        from plane.utils.workflow.engine import on_state_changed

        # a savepoint, so a failure here rolls back only the workflow's own moves
        with transaction.atomic():
            on_state_changed(instance)
    except Exception as e:
        log_exception(e)
