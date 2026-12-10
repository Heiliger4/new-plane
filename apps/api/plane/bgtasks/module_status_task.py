"""Module status in the background: catches work items changed in bulk, which skip the save that keeps it current."""

# Third party imports
from celery import shared_task


@shared_task
def sync_module_statuses():
    """Every module's status in line with its work items: Completed once all are finished, In progress if reopened."""
    from plane.db.models import Module
    from plane.utils.module_status import sync_module_status

    module_ids = list(Module.objects.filter(archived_at__isnull=True).values_list("id", flat=True))
    changed = 0
    for start in range(0, len(module_ids), 500):
        changed += sync_module_status(module_ids[start : start + 500])
    return changed
