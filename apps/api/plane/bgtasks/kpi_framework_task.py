# Python imports
import logging
from datetime import timedelta

# Third party imports
from celery import shared_task

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import KPICalculationRun, KPICalculationTrigger, ProjectTeam
from plane.utils.exception_logger import log_exception
from plane.utils.kpi_framework.runner import CalculationInProgress, execute_run, start_run
from plane.utils.workspace_timezone import workspace_zone

logger = logging.getLogger("plane.kpi")


@shared_task
def run_kpi_calculation(run_id, lock_payload):
    """Execute a calculation that was started (and locked) by a person."""
    run = KPICalculationRun.objects.filter(pk=run_id).first()
    if run is None:
        return
    execute_run(run, lock_payload)


@shared_task
def scheduled_kpi_calculation():
    """
    Midnight recalculation for every workspace that has teamspaces. Scores the month that just ended
    a day ago (so the 1st finalises the previous month) and, when different, the current month.
    """
    workspace_ids = set(
        ProjectTeam.objects.filter(project__teamspace_view=True, project__archived_at__isnull=True).values_list(
            "workspace_id", flat=True
        )
    )
    for workspace_id in workspace_ids:
        # each workspace's own "yesterday" and "today", in its timezone
        today = timezone.localdate(timezone=workspace_zone(workspace_id=workspace_id))
        days = sorted({today - timedelta(days=1), today}, key=lambda day: (day.year, day.month))
        period_days = list({(day.year, day.month): day for day in days}.values())
        for day in period_days:
            try:
                run, payload = start_run(workspace_id, KPICalculationTrigger.SCHEDULED, day)
            except CalculationInProgress:
                logger.warning("Manual KPI calculation in progress for %s, skipping cron run", workspace_id)
                continue
            except Exception as error:
                log_exception(error)
                continue
            execute_run(run, payload)
