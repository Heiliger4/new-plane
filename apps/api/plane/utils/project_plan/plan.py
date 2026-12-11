"""
The plan's logic: a project's plan (made on first use, with the default phases), where each deliverable stands, the
plan's totals and suggested health, the baseline, and the weekly status update's draft.
"""

# Python imports
import logging
from datetime import timedelta
from zoneinfo import ZoneInfo

# Django imports
from django.db import connection, transaction
from django.utils import timezone

# Module imports
from plane.db.models import (
    DEFAULT_PHASES,
    PlanDeliverable,
    PlanHealth,
    PlanPhase,
    PlanStatusUpdate,
    ProjectPlan,
)

from .status_sql import MATERIALIZED_VIEW, deliverable_status_sql

logger = logging.getLogger("plane.worker")

ADDIS_ABABA = ZoneInfo("Africa/Addis_Ababa")
# overdue for longer than this, or this many overdue deliverables, and the plan is off track
OFF_TRACK_DAYS = 14
OFF_TRACK_COUNT = 3


def today():
    return timezone.localtime(timezone=ADDIS_ABABA).date()


def week_start(day=None):
    """The Monday of the week `day` falls in."""
    day = day or today()
    return day - timedelta(days=day.weekday())


def plan_for(project, create=False):
    """The project's plan; with `create`, made with the default phases the first time."""
    plan = ProjectPlan.objects.filter(project=project).first()
    if plan is None and create:
        with transaction.atomic():
            plan = ProjectPlan.objects.create(project=project)
            PlanPhase.objects.bulk_create(
                [
                    PlanPhase(
                        plan=plan,
                        name=name,
                        sort_order=(index + 1) * 1000,
                        project=project,
                        workspace_id=project.workspace_id,
                    )
                    for index, name in enumerate(DEFAULT_PHASES)
                ]
            )
    return plan


def _rows(sql, params):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        columns = [column.name for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def deliverable_rows(plan_id=None, deliverable_ids=None):
    """Where each deliverable stands, worked out now (one dict per deliverable, the view's columns)."""
    if deliverable_ids is not None:
        if not deliverable_ids:
            return []
        return _rows(deliverable_status_sql("d.id = ANY(%s::uuid[])"), [[str(i) for i in deliverable_ids]])
    return _rows(deliverable_status_sql("d.plan_id = %s"), [str(plan_id)])


def shared_issue_ids(plan_id):
    """Work items counted by more than one of the plan's deliverables."""
    sql = """
    WITH items AS (
        SELECT s.deliverable_id, mi.issue_id FROM plan_deliverable_scopes s
        JOIN module_issues mi ON mi.module_id = s.module_id AND mi.deleted_at IS NULL
        JOIN plan_deliverables d ON d.id = s.deliverable_id AND d.deleted_at IS NULL
        WHERE s.deleted_at IS NULL AND d.plan_id = %s
            AND NOT EXISTS (
                SELECT 1 FROM plan_deliverable_scopes p
                JOIN module_issues pm ON pm.issue_id = p.issue_id AND pm.module_id = s.module_id
                    AND pm.deleted_at IS NULL
                WHERE p.deliverable_id = s.deliverable_id AND p.deleted_at IS NULL AND p.issue_id IS NOT NULL
            )
        UNION
        SELECT s.deliverable_id, s.issue_id FROM plan_deliverable_scopes s
        JOIN plan_deliverables d ON d.id = s.deliverable_id AND d.deleted_at IS NULL
        WHERE s.deleted_at IS NULL AND s.issue_id IS NOT NULL AND d.plan_id = %s
        UNION
        SELECT s.deliverable_id, ri.issue_id FROM plan_deliverable_scopes s
        JOIN project_release_issues ri ON ri.release_id = s.release_id AND ri.deleted_at IS NULL
        JOIN plan_deliverables d ON d.id = s.deliverable_id AND d.deleted_at IS NULL
        WHERE s.deleted_at IS NULL AND d.plan_id = %s
    )
    SELECT issue_id FROM items GROUP BY issue_id HAVING count(DISTINCT deliverable_id) > 1
    """
    return {str(row["issue_id"]) for row in _rows(sql, [str(plan_id)] * 3)}


def suggest_health(rows):
    """Off track: one deliverable over two weeks late, or three or more late. At risk: any late or slipped."""
    late = [row for row in rows if row["overdue_days"] > 0]
    if len(late) >= OFF_TRACK_COUNT or any(row["overdue_days"] > OFF_TRACK_DAYS for row in late):
        return PlanHealth.OFF_TRACK.value
    if late or any(row["slip_days"] > 0 and row["status"] != "completed" for row in rows):
        return PlanHealth.AT_RISK.value
    return PlanHealth.ON_TRACK.value


def summarize(rows):
    """The plan's totals: overall progress (each deliverable counts the same) and counts by status."""
    total = len(rows)
    late = [row["overdue_days"] for row in rows if row["overdue_days"] > 0]
    return {
        "deliverables": total,
        "progress": round(sum(row["progress"] for row in rows) / total) if total else 0,
        "completed": sum(1 for row in rows if row["status"] == "completed"),
        "in_progress": sum(1 for row in rows if row["status"] == "in_progress"),
        "not_started": sum(1 for row in rows if row["status"] == "not_started"),
        "pending": sum(1 for row in rows if row["status"] == "pending"),
        "overdue": len(late),
        "longest_overdue_days": max(late, default=0),
        "new_requirements": sum(1 for row in rows if row["added_after_baseline"]),
        "suggested_health": suggest_health(rows),
    }


def set_baseline(plan, user):
    """Freeze every deliverable's current dates as the baseline; from now on, added deliverables are new scope."""
    with transaction.atomic():
        for deliverable in PlanDeliverable.objects.filter(plan=plan).only("id", "start_date", "due_date"):
            PlanDeliverable.objects.filter(pk=deliverable.pk).update(
                baseline_start_date=deliverable.start_date,
                baseline_due_date=deliverable.due_date,
                added_after_baseline=False,
            )
        plan.baseline_at = timezone.now()
        plan.baseline_by = user
        plan.save(update_fields=["baseline_at", "baseline_by", "updated_at"])


# ---- the weekly status update ----

FROZEN_COLUMNS = (
    "deliverable_id",
    "phase_id",
    "phase_name",
    "phase_order",
    "deliverable",
    "sort_order",
    "owner_id",
    "owner_name",
    "due_date",
    "baseline_due_date",
    "slip_days",
    "added_after_baseline",
    "items_total",
    "items_done",
    "is_manual",
    "progress",
    "status",
    "overdue_days",
    "pending_reason",
    "latest_remark",
)


def _frozen(row):
    return {
        key: (
            str(row[key])
            if key in ("deliverable_id", "phase_id", "owner_id", "due_date", "baseline_due_date")
            and row[key] is not None
            else row[key]
        )
        for key in FROZEN_COLUMNS
    }


def build_update_data(plan, previous=None):
    """The plan as it stands now, and what changed since `previous` (the last published update)."""
    rows = [_frozen(row) for row in deliverable_rows(plan.id)]
    summary = summarize(rows)
    before = {row["deliverable_id"]: row for row in (previous.data.get("rows", []) if previous else [])}
    completed, slipped, newly = [], [], []
    for row in rows:
        old = before.get(row["deliverable_id"])
        if old is None:
            if previous:
                newly.append(row["deliverable"])
            continue
        if row["status"] == "completed" and old["status"] != "completed":
            completed.append(row["deliverable"])
        moved = row["due_date"] and old["due_date"] and row["due_date"] > old["due_date"]
        if moved or (row["overdue_days"] > 0 and old["overdue_days"] == 0):
            slipped.append(row["deliverable"])
    return {
        "rows": rows,
        "summary": summary,
        "previous": {
            "id": str(previous.id),
            "week_start": str(previous.week_start),
            "progress": previous.data.get("summary", {}).get("progress", 0),
            "completed": previous.data.get("summary", {}).get("completed", 0),
            "overdue": previous.data.get("summary", {}).get("overdue", 0),
        }
        if previous
        else None,
        "changes": {
            "completed": completed,
            "slipped": slipped,
            "added": newly,
            "pending": [row["deliverable"] for row in rows if row["status"] == "pending"],
        },
    }


def last_published(plan, before_week=None):
    updates = PlanStatusUpdate.objects.filter(plan=plan, status=PlanStatusUpdate.Status.PUBLISHED)
    if before_week:
        updates = updates.filter(week_start__lt=before_week)
    return updates.order_by("-week_start").first()


def draft_for_week(plan, week=None):
    """This week's update: the draft (refreshed from the plan as it stands), or the published one as it was."""
    week = week or week_start()
    update = PlanStatusUpdate.objects.filter(plan=plan, week_start=week).first()
    if update and update.status == PlanStatusUpdate.Status.PUBLISHED:
        return update
    data = build_update_data(plan, last_published(plan, before_week=week))
    if update is None:
        update = PlanStatusUpdate(
            plan=plan, week_start=week, project_id=plan.project_id, workspace_id=plan.workspace_id
        )
    elif update.data.get("reminded"):
        data["reminded"] = True
    update.data = data
    update.suggested_health = data["summary"]["suggested_health"]
    update.save()
    return update


def publish(update, user=None, auto=False):
    """Freeze the update as it stands (the plan read once more)."""
    with transaction.atomic():
        update.data = build_update_data(update.plan, last_published(update.plan, before_week=update.week_start))
        update.suggested_health = update.data["summary"]["suggested_health"]
        update.health = update.health or update.suggested_health
        update.status = PlanStatusUpdate.Status.PUBLISHED
        update.published_at = timezone.now()
        update.published_by = user
        update.auto_published = auto
        update.save()
    return update


# ---- the materialized view ----


def refresh_status_view():
    """Recompute the stored table the AI assistant and the portfolio read."""
    with connection.cursor() as cursor:
        cursor.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {MATERIALIZED_VIEW}")


def refresh_soon():
    """After this transaction commits, refresh the stored table in the background."""

    def queue():
        try:
            from plane.bgtasks.project_plan_task import refresh_plan_status

            refresh_plan_status.delay()
        except Exception as error:  # the hourly refresh catches up
            logger.warning("Plan status refresh not queued: %s", error)

    transaction.on_commit(queue)
