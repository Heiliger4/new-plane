"""Starting KPI calculations under the mutex, manually or from the midnight schedule."""

# Python imports
import logging
import uuid

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import KPICalculationRun, KPICalculationStatus
from plane.utils.workspace_timezone import in_workspace_timezone

from .engine import calculate_workspace, month_bounds
from .lock import acquire_lock, release_lock

logger = logging.getLogger("plane.kpi")


class CalculationInProgress(Exception):
    pass


def start_run(workspace_id, trigger, period_day, user=None):
    """
    Take the workspace lock and record a running calculation. Raises CalculationInProgress when
    another calculation holds the lock. Returns (run, lock_payload); the caller must release the lock.
    """
    run_id = uuid.uuid4()
    payload = acquire_lock(workspace_id, trigger, run_id)
    if payload is None:
        raise CalculationInProgress()
    period_start, period_end = month_bounds(period_day)
    try:
        run = KPICalculationRun.objects.create(
            id=run_id,
            workspace_id=workspace_id,
            trigger=trigger,
            triggered_by=user,
            period_start=period_start,
            period_end=period_end,
        )
    except Exception:
        release_lock(workspace_id, payload)
        raise
    return run, payload


def execute_run(run, payload):
    """Run the calculation, record failures on the run, and always release the lock."""
    try:
        # the month's days, and the day each piece of work was completed, on the workspace's calendar
        with in_workspace_timezone(workspace_id=run.workspace_id):
            calculate_workspace(run)
    except Exception as error:
        logger.exception("KPI calculation %s failed", run.id)
        run.status = KPICalculationStatus.FAILED
        run.finished_at = timezone.now()
        run.error = str(error)[:2000]
        run.save(update_fields=["status", "finished_at", "error", "updated_at"])
    finally:
        release_lock(run.workspace_id, payload)
    return run
