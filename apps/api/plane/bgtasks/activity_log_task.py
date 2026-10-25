# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import WorkspaceActivityLog
from plane.utils.activity_log import retention_cutoff


@shared_task
def trim_activity_logs():
    """The activity log keeps six months; older entries are removed every night."""
    deleted, _ = WorkspaceActivityLog.objects.filter(created_at__lt=retention_cutoff()).delete()
    return deleted
