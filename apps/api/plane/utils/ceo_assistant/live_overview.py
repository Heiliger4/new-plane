"""
Griffin's live overview: the numbers most questions need (projects, overdue work and who holds it, current sprints,
blocked work, workload, KPI leaders), read from the database the moment a question is asked and handed to the model
with the question. Nothing is stored or cached, so it is never older than the question; it only saves the model the
six to eight lookups (about three seconds each) it would otherwise make one after another.

Every query goes through run_readonly_query, so it is read-only and sees this workspace's rows only.
"""

# Python imports
import logging
import time
from zoneinfo import ZoneInfo

# Django imports
from django.utils import timezone

# Module imports
from .readonly import run_readonly_query

logger = logging.getLogger("plane.ceo_assistant")

# the company's clock: the server runs on UTC, three hours behind
ADDIS_ABABA = ZoneInfo("Africa/Addis_Ababa")

# a work item that counts: not deleted, archived or a draft, in a live project
LIVE_ITEMS = """
    FROM issues i
    JOIN states s ON s.id = i.state_id
    JOIN projects p ON p.id = i.project_id
    WHERE i.deleted_at IS NULL AND i.archived_at IS NULL AND i.is_draft = false
      AND p.deleted_at IS NULL AND p.archived_at IS NULL
"""
OPEN = """s."group" NOT IN ('completed', 'cancelled')"""
PERSON = "COALESCE(NULLIF(u.display_name, ''), u.first_name)"


def projects_query(today, month_start, last_month_start):
    # every live project, also those with no work items yet (an idle project is worth knowing about)
    return f"""
    SELECT p.name AS project, p.identifier,
      count(i.id) FILTER (WHERE {OPEN}) AS open,
      count(i.id) FILTER (WHERE s."group" = 'started') AS in_progress,
      count(i.id) FILTER (WHERE s."group" IN ('backlog', 'unstarted')) AS not_started,
      count(i.id) FILTER (WHERE s."group" = 'on_hold') AS on_hold,
      count(i.id) FILTER (WHERE {OPEN} AND i.target_date < '{today}') AS overdue,
      count(i.id) FILTER (WHERE s."group" = 'completed' AND i.completed_at >= '{month_start}') AS done_this_month,
      count(i.id) FILTER (WHERE s."group" = 'completed' AND i.completed_at >= '{last_month_start}'
                          AND i.completed_at < '{month_start}') AS done_last_month,
      count(i.id) FILTER (WHERE i.created_at >= '{month_start}') AS created_this_month,
      count(i.id) FILTER (WHERE s."group" = 'completed') AS done_all_time,
      max(i.updated_at)::date AS last_activity
    FROM projects p
    LEFT JOIN issues i ON i.project_id = p.id AND i.deleted_at IS NULL AND i.archived_at IS NULL
      AND i.is_draft = false
    LEFT JOIN states s ON s.id = i.state_id
    WHERE p.deleted_at IS NULL AND p.archived_at IS NULL
    GROUP BY p.name, p.identifier
    ORDER BY open DESC, p.name
    """


def workload_query(today):
    return f"""
    SELECT {PERSON} AS person,
      count(*) AS open,
      count(*) FILTER (WHERE s."group" = 'started') AS in_progress,
      count(*) FILTER (WHERE i.target_date < '{today}') AS overdue,
      max('{today}'::date - i.target_date) FILTER (WHERE i.target_date < '{today}') AS most_days_late
    FROM issues i
    JOIN states s ON s.id = i.state_id
    JOIN projects p ON p.id = i.project_id
    JOIN issue_assignees a ON a.issue_id = i.id AND a.deleted_at IS NULL
    JOIN users u ON u.id = a.assignee_id
    WHERE i.deleted_at IS NULL AND i.archived_at IS NULL AND i.is_draft = false
      AND p.deleted_at IS NULL AND p.archived_at IS NULL AND {OPEN}
    GROUP BY 1
    ORDER BY overdue DESC, open DESC, person
    LIMIT 25
    """


def overdue_items_query(today):
    return f"""
    SELECT p.identifier || '-' || i.sequence_id AS item, i.name, p.name AS project, s.name AS state,
      '{today}'::date - i.target_date AS days_late,
      (SELECT string_agg({PERSON}, ', ' ORDER BY {PERSON})
         FROM issue_assignees a JOIN users u ON u.id = a.assignee_id
        WHERE a.issue_id = i.id AND a.deleted_at IS NULL) AS assignees
    {LIVE_ITEMS} AND {OPEN} AND i.target_date < '{today}'
    ORDER BY days_late DESC, item
    LIMIT 20
    """


def unassigned_query():
    return f"""
    SELECT count(*) AS unassigned_open
    {LIVE_ITEMS} AND {OPEN}
    AND NOT EXISTS (SELECT 1 FROM issue_assignees a WHERE a.issue_id = i.id AND a.deleted_at IS NULL)
    """


def sprints_query(today):
    return f"""
    SELECT c.name AS sprint, p.name AS project, c.start_date::date AS starts, c.end_date::date AS ends,
      count(i.id) AS items,
      count(i.id) FILTER (WHERE s."group" = 'completed') AS done,
      count(i.id) FILTER (WHERE s."group" = 'started') AS in_progress
    FROM cycles c
    JOIN projects p ON p.id = c.project_id AND p.deleted_at IS NULL AND p.archived_at IS NULL
    LEFT JOIN cycle_issues ci ON ci.cycle_id = c.id AND ci.deleted_at IS NULL
    LEFT JOIN issues i ON i.id = ci.issue_id AND i.deleted_at IS NULL AND i.archived_at IS NULL
    LEFT JOIN states s ON s.id = i.state_id
    WHERE c.deleted_at IS NULL AND c.archived_at IS NULL
      AND c.start_date::date <= '{today}' AND c.end_date::date >= '{today}'
    GROUP BY c.name, p.name, c.start_date, c.end_date
    ORDER BY c.end_date, p.name
    LIMIT 15
    """


def blocked_query(today):
    return f"""
    SELECT p.identifier || '-' || i.sequence_id AS item, i.name,
      bp.identifier || '-' || b.sequence_id AS waiting_on, b.name AS waiting_on_name,
      (SELECT string_agg({PERSON}, ', ')
         FROM issue_assignees a JOIN users u ON u.id = a.assignee_id
        WHERE a.issue_id = b.id AND a.deleted_at IS NULL) AS waiting_on_assignees,
      ('{today}'::date - r.created_at::date) AS days_blocked
    FROM issue_relations r
    JOIN issues i ON i.id = r.issue_id AND i.deleted_at IS NULL AND i.archived_at IS NULL
    JOIN states s ON s.id = i.state_id
    JOIN projects p ON p.id = i.project_id AND p.deleted_at IS NULL AND p.archived_at IS NULL
    JOIN issues b ON b.id = r.related_issue_id AND b.deleted_at IS NULL
    JOIN states bs ON bs.id = b.state_id
    JOIN projects bp ON bp.id = b.project_id
    WHERE r.deleted_at IS NULL AND r.relation_type = 'blocked_by'
      AND {OPEN} AND bs."group" NOT IN ('completed', 'cancelled')
    ORDER BY days_blocked DESC
    LIMIT 15
    """


def kpi_query():
    return f"""
    WITH latest AS (SELECT max(period_start) AS period FROM kpi_score_snapshots
                    WHERE deleted_at IS NULL AND member_id IS NOT NULL),
    scores AS (
      SELECT k.member_id, k.global_team_id, k.overall_score,
        row_number() OVER (PARTITION BY k.member_id, k.global_team_id ORDER BY k.created_at DESC) AS newest
      FROM kpi_score_snapshots k CROSS JOIN latest
      WHERE k.deleted_at IS NULL AND k.member_id IS NOT NULL AND k.period_start = latest.period
    ),
    ranked AS (
      SELECT COALESCE(g.name, 'No teamspace') AS teamspace, {PERSON} AS person, sc.overall_score,
        row_number() OVER (PARTITION BY sc.global_team_id ORDER BY sc.overall_score DESC) AS place
      FROM scores sc
      JOIN users u ON u.id = sc.member_id
      LEFT JOIN global_teams g ON g.id = sc.global_team_id AND g.deleted_at IS NULL
      WHERE sc.newest = 1
    )
    SELECT (SELECT period FROM latest) AS period, teamspace, person, round(overall_score::numeric, 1) AS score, place
    FROM ranked WHERE place <= 3
    ORDER BY teamspace, place
    """


def month_starts(today):
    month_start = today.replace(day=1)
    last_month_start = (month_start - timezone.timedelta(days=1)).replace(day=1)
    return month_start, last_month_start


def rows(result):
    return [dict(zip(result["columns"], row)) for row in result["rows"]]


def section(title, lines):
    return f"{title}\n" + "\n".join(f"- {line}" for line in lines) if lines else ""


def describe_projects(found):
    return [
        f"{r['project']} ({r['identifier']}): {r['open']} open ({r['in_progress']} in progress, "
        f"{r['not_started']} not started, {r['on_hold']} on hold), {r['overdue']} overdue; done this month "
        f"{r['done_this_month']} (last month {r['done_last_month']}), created this month {r['created_this_month']}, "
        f"done all time {r['done_all_time']}, last activity {r['last_activity'] or 'never'}"
        for r in found
    ]


def describe_workload(found):
    return [
        f"{r['person']}: {r['open']} open, {r['in_progress']} in progress, {r['overdue']} overdue"
        + (f" (the oldest {r['most_days_late']} days late)" if r["overdue"] else "")
        for r in found
    ]


def describe_overdue(found):
    return [
        f"{r['item']} {r['name']} ({r['project']}, {r['state']}): {r['days_late']} days late, "
        f"{r['assignees'] or 'unassigned'}"
        for r in found
    ]


def describe_sprints(found):
    return [
        f"{r['sprint']} ({r['project']}, {r['starts']} to {r['ends']}): {r['done']} of {r['items']} done, "
        f"{r['in_progress']} in progress"
        for r in found
    ]


def describe_blocked(found):
    return [
        f"{r['item']} {r['name']} is waiting on {r['waiting_on']} {r['waiting_on_name']} "
        f"({r['waiting_on_assignees'] or 'unassigned'}) for {r['days_blocked']} days"
        for r in found
    ]


def describe_kpis(found):
    return [f"{r['teamspace']}: #{r['place']} {r['person']} {r['score']}" for r in found]


def live_overview(workspace_id):
    """
    The overview as text for the model, read now. A part whose query fails is left out (and logged); the model can
    still look it up. Returns "" when nothing could be read.
    """
    now = timezone.localtime(timezone=ADDIS_ABABA)
    today = now.date()
    month_start, last_month_start = month_starts(today)
    parts = [
        (
            "Projects (open work items by state, overdue = open and past its target date)",
            projects_query(today, month_start, last_month_start),
            describe_projects,
        ),
        ("Workload: open work per person, most overdue first", workload_query(today), describe_workload),
        ("Most overdue work items", overdue_items_query(today), describe_overdue),
        ("Current sprints", sprints_query(today), describe_sprints),
        ("Blocked work (open items waiting on another open item)", blocked_query(today), describe_blocked),
        ("KPI leaders, latest month scored, top 3 per teamspace", kpi_query(), describe_kpis),
    ]
    started = time.monotonic()
    sections = []
    for title, sql, describe in parts:
        try:
            found = rows(run_readonly_query(sql, workspace_id))
        except Exception as error:  # a broken part is skipped, never the answer
            logger.warning("Griffin's live overview skipped %r: %s", title, str(error).splitlines()[0][:200])
            continue
        sections.append(section(title, describe(found)) or f"{title}\n- none")
    try:
        unassigned = run_readonly_query(unassigned_query(), workspace_id)["rows"][0][0]
        sections.append(f"Open work items with nobody assigned: {unassigned}")
    except Exception as error:
        logger.warning("Griffin's live overview skipped unassigned work: %s", str(error).splitlines()[0][:200])
    logger.info("Griffin's live overview read in %.2fs", time.monotonic() - started)
    if not sections:
        return ""
    return (
        f"Live overview, read from the database at {now:%H:%M} Addis Ababa time on {today.isoformat()} for this "
        "question (it is "
        "current, not a stored copy):\n\n" + "\n\n".join(sections)
    )
