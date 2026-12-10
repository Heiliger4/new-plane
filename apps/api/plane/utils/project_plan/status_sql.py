"""
Where a deliverable stands, worked out in one SQL query: its scope's work items (from modules and releases as they are
now, plus the work items picked one by one; work items picked from a module narrow that module to them), progress,
status, days overdue, slip against the baseline and the latest remark. The plan page runs it live for one plan; the
`project_plan_status` materialized view stores it for every plan, so the AI assistant and the portfolio read one ready
table.

Keep the column list in step with the migration that creates the view.
"""

# today in the company's time zone (the server runs on UTC)
TODAY = "(now() AT TIME ZONE 'Africa/Addis_Ababa')::date"

MATERIALIZED_VIEW = "project_plan_status"


def deliverable_status_sql(where=""):
    """
    The query, one row per deliverable. `where` is an extra condition on the deliverable `d` (with %s parameters),
    e.g. "d.plan_id = %s".
    """
    extra = f"AND {where}" if where else ""
    return f"""
WITH deliverables AS (
    SELECT d.*
    FROM plan_deliverables d
    JOIN project_plans pl ON pl.id = d.plan_id AND pl.deleted_at IS NULL
    JOIN plan_phases ph ON ph.id = d.phase_id AND ph.deleted_at IS NULL
    JOIN projects p ON p.id = d.project_id AND p.deleted_at IS NULL AND p.archived_at IS NULL
    WHERE d.deleted_at IS NULL {extra}
),
scope_items AS (
    SELECT s.deliverable_id, mi.issue_id
    FROM plan_deliverable_scopes s
    JOIN module_issues mi ON mi.module_id = s.module_id AND mi.deleted_at IS NULL
    JOIN modules m ON m.id = s.module_id AND m.deleted_at IS NULL
    WHERE s.deleted_at IS NULL AND s.deliverable_id IN (SELECT id FROM deliverables)
        -- work items picked from the module narrow it to them (they count below, one by one)
        AND NOT EXISTS (
            SELECT 1 FROM plan_deliverable_scopes p
            JOIN module_issues pm ON pm.issue_id = p.issue_id AND pm.module_id = s.module_id AND pm.deleted_at IS NULL
            WHERE p.deliverable_id = s.deliverable_id AND p.deleted_at IS NULL AND p.issue_id IS NOT NULL
        )
    UNION
    SELECT s.deliverable_id, s.issue_id
    FROM plan_deliverable_scopes s
    WHERE s.deleted_at IS NULL AND s.issue_id IS NOT NULL AND s.deliverable_id IN (SELECT id FROM deliverables)
    UNION
    SELECT s.deliverable_id, ri.issue_id
    FROM plan_deliverable_scopes s
    JOIN project_release_issues ri ON ri.release_id = s.release_id AND ri.deleted_at IS NULL
    JOIN project_releases r ON r.id = s.release_id AND r.deleted_at IS NULL
    WHERE s.deleted_at IS NULL AND s.deliverable_id IN (SELECT id FROM deliverables)
),
counts AS (
    SELECT si.deliverable_id,
        count(*) AS items_total,
        count(*) FILTER (WHERE st."group" IN ('completed', 'cancelled')) AS items_done,
        count(*) FILTER (WHERE st."group" IN ('started', 'on_hold')) AS items_started
    FROM scope_items si
    JOIN issues i ON i.id = si.issue_id AND i.deleted_at IS NULL AND i.archived_at IS NULL AND i.is_draft = false
    JOIN states st ON st.id = i.state_id AND st."group" <> 'triage'
    GROUP BY si.deliverable_id
),
scoped AS (
    SELECT d.*,
        COALESCE(c.items_total, 0) AS items_total,
        COALESCE(c.items_done, 0) AS items_done,
        COALESCE(c.items_started, 0) AS items_started,
        EXISTS (SELECT 1 FROM plan_deliverable_scopes s WHERE s.deliverable_id = d.id AND s.deleted_at IS NULL)
            AS has_scope,
        CASE
            WHEN COALESCE(c.items_total, 0) > 0 THEN (c.items_done * 100 / c.items_total)::int
            ELSE LEAST(GREATEST(COALESCE(d.manual_progress, 0), 0), 100)
        END AS progress
    FROM deliverables d
    LEFT JOIN counts c ON c.deliverable_id = d.id
),
judged AS (
    SELECT s.*,
        CASE
            WHEN s.progress >= 100 THEN 'completed'
            WHEN s.pending_reason <> '' THEN 'pending'
            WHEN s.progress = 0 AND s.items_started = 0 THEN 'not_started'
            ELSE 'in_progress'
        END AS status
    FROM scoped s
)
SELECT
    j.id AS deliverable_id,
    j.workspace_id,
    j.project_id,
    p.name AS project_name,
    p.identifier AS project_identifier,
    j.plan_id,
    j.phase_id,
    ph.name AS phase_name,
    ph.sort_order AS phase_order,
    j.name AS deliverable,
    j.sort_order,
    j.owner_id,
    COALESCE(NULLIF(u.display_name, ''), u.first_name) AS owner_name,
    j.start_date,
    j.due_date,
    j.baseline_due_date,
    CASE WHEN j.due_date IS NOT NULL AND j.baseline_due_date IS NOT NULL
        THEN j.due_date - j.baseline_due_date ELSE 0 END AS slip_days,
    j.added_after_baseline,
    j.items_total,
    j.items_done,
    j.items_started,
    NOT j.has_scope AS is_manual,
    j.progress,
    j.status,
    CASE WHEN j.status <> 'completed' AND j.due_date < {TODAY}
        THEN {TODAY} - j.due_date ELSE 0 END AS overdue_days,
    j.pending_reason,
    rm.text AS latest_remark,
    rm.created_at AS latest_remark_at
FROM judged j
JOIN projects p ON p.id = j.project_id
JOIN plan_phases ph ON ph.id = j.phase_id
LEFT JOIN users u ON u.id = j.owner_id
LEFT JOIN LATERAL (
    SELECT r.text, r.created_at FROM plan_remarks r
    WHERE r.deliverable_id = j.id AND r.deleted_at IS NULL
    ORDER BY r.created_at DESC LIMIT 1
) rm ON true
"""
