"""The plan as the web app reads it."""

# Python imports
from collections import defaultdict

# Module imports
from plane.db.models import Issue, PlanAction, PlanDeliverableScope, PlanRemark

from .plan import deliverable_rows, shared_issue_ids, summarize


def _str(value):
    return str(value) if value is not None else None


def row_data(row, deliverable=None):
    """One deliverable's numbers (a row of the status query), with its editable fields when given."""
    data = {
        "id": str(row["deliverable_id"]),
        "phase_id": str(row["phase_id"]),
        "name": row["deliverable"],
        "sort_order": row["sort_order"],
        "owner_id": _str(row["owner_id"]),
        "start_date": row["start_date"],
        "due_date": row["due_date"],
        "baseline_due_date": row["baseline_due_date"],
        "slip_days": row["slip_days"],
        "added_after_baseline": row["added_after_baseline"],
        "items_total": row["items_total"],
        "items_done": row["items_done"],
        "is_manual": row["is_manual"],
        "progress": row["progress"],
        "status": row["status"],
        "overdue_days": row["overdue_days"],
        "pending_reason": row["pending_reason"],
        "latest_remark": row["latest_remark"],
        "latest_remark_at": row["latest_remark_at"],
    }
    if deliverable is not None:
        data.update(
            description=deliverable.description,
            manual_progress=deliverable.manual_progress,
            baseline_start_date=deliverable.baseline_start_date,
        )
    return data


def scope_summaries(deliverable_ids):
    """{deliverable id: [short labels of its scope]} for the plan's table ("Module ERP Admin", "3 work items")."""
    labels = defaultdict(list)
    issues = defaultdict(int)
    for entry in PlanDeliverableScope.objects.filter(deliverable_id__in=deliverable_ids).select_related(
        "module", "release"
    ):
        if entry.module_id:
            labels[entry.deliverable_id].append({"kind": "module", "name": entry.module.name})
        elif entry.release_id:
            labels[entry.deliverable_id].append({"kind": "release", "name": entry.release.name})
        else:
            issues[entry.deliverable_id] += 1
    for deliverable_id, count in issues.items():
        labels[deliverable_id].append({"kind": "issues", "name": f"{count} work item{'s' if count != 1 else ''}"})
    return labels


def plan_data(plan, can_edit):
    rows = deliverable_rows(plan.id)
    scopes = scope_summaries([row["deliverable_id"] for row in rows])
    deliverables = []
    for row in rows:
        item = row_data(row)
        item["scope"] = scopes.get(row["deliverable_id"], [])
        deliverables.append(item)
    phases = [
        {"id": str(phase.id), "name": phase.name, "sort_order": phase.sort_order}
        for phase in plan.phases.all().order_by("sort_order", "created_at")
    ]
    return {
        "id": str(plan.id),
        "project_id": str(plan.project_id),
        # the project's Project Managers
        "manager_ids": [str(user_id) for user_id in plan.project.project_managers.values_list("id", flat=True)],
        "baseline_at": plan.baseline_at,
        "phases": phases,
        "deliverables": deliverables,
        "summary": summarize(rows),
        "can_edit": can_edit,
    }


def deliverable_detail(deliverable, permissions):
    rows = deliverable_rows(deliverable_ids=[deliverable.id])
    data = row_data(rows[0], deliverable) if rows else {"id": str(deliverable.id)}
    shared = shared_issue_ids(deliverable.plan_id)

    scope = []
    for entry in PlanDeliverableScope.objects.filter(deliverable=deliverable).select_related("module", "release"):
        if entry.module_id:
            scope.append(
                {"id": str(entry.id), "kind": "module", "target_id": str(entry.module_id), "name": entry.module.name}
            )
        elif entry.release_id:
            scope.append(
                {"id": str(entry.id), "kind": "release", "target_id": str(entry.release_id), "name": entry.release.name}
            )
        else:
            scope.append({"id": str(entry.id), "kind": "issue", "target_id": str(entry.issue_id), "name": ""})

    # every work item counted, and where it comes from
    via = defaultdict(list)
    for entry in scope:
        if entry["kind"] == "issue":
            via[entry["target_id"]].append(entry["id"])
    module_ids = [entry["target_id"] for entry in scope if entry["kind"] == "module"]
    release_ids = [entry["target_id"] for entry in scope if entry["kind"] == "release"]
    from plane.db.models import ModuleIssue, ProjectReleaseIssue

    module_rows = list(ModuleIssue.objects.filter(module_id__in=module_ids).values_list("module_id", "issue_id"))
    # work items picked from a module narrow it to them: it counts those, not all of its work items
    picked = {entry["target_id"] for entry in scope if entry["kind"] == "issue"}
    narrowed = {str(module_id) for module_id, issue_id in module_rows if str(issue_id) in picked}
    for module_id, issue_id in module_rows:
        if str(module_id) in narrowed and str(issue_id) not in picked:
            continue
        entry = next(e for e in scope if e["kind"] == "module" and e["target_id"] == str(module_id))
        via[str(issue_id)].append(entry["id"])
    for release_id, issue_id in ProjectReleaseIssue.objects.filter(release_id__in=release_ids).values_list(
        "release_id", "issue_id"
    ):
        entry = next(e for e in scope if e["kind"] == "release" and e["target_id"] == str(release_id))
        via[str(issue_id)].append(entry["id"])
    # each work item's own sub-work items: finished (done or cancelled) of all
    subs = defaultdict(lambda: [0, 0])
    children = Issue.issue_objects.filter(parent_id__in=list(via)).values_list("parent_id", "state__group")
    for parent_id, group in children:
        subs[str(parent_id)][1] += 1
        if group in ("completed", "cancelled"):
            subs[str(parent_id)][0] += 1
    items = []
    for issue in (
        Issue.issue_objects.filter(pk__in=list(via))
        .exclude(state__group="triage")
        .select_related("state", "project")
        .order_by("sequence_id")
    ):
        items.append(
            {
                "id": str(issue.id),
                "name": issue.name,
                "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
                "project_identifier": issue.project.identifier,
                "project_id": str(issue.project_id),
                "sequence_id": issue.sequence_id,
                "state_id": str(issue.state_id) if issue.state_id else None,
                "state_group": issue.state.group if issue.state else None,
                "state_name": issue.state.name if issue.state else "",
                "scope_ids": sorted(set(via[str(issue.id)])),
                "shared": str(issue.id) in shared,
                "sub_done": subs[str(issue.id)][0],
                "sub_total": subs[str(issue.id)][1],
            }
        )
    for entry in scope:
        if entry["kind"] == "issue":
            item = next((i for i in items if i["id"] == entry["target_id"]), None)
            entry["name"] = f"{item['identifier']} · {item['name']}" if item else "A removed work item"

    data.update(
        plan_id=str(deliverable.plan_id),
        scope=scope,
        items=items,
        actions=[
            {
                "id": str(action.id),
                "title": action.title,
                "assignee_id": _str(action.assignee_id),
                "due_date": action.due_date,
                "done_at": action.done_at,
            }
            for action in PlanAction.objects.filter(deliverable=deliverable).order_by("sort_order", "created_at")
        ],
        remarks=[
            {
                "id": str(remark.id),
                "text": remark.text,
                "created_by": _str(remark.created_by_id),
                "created_at": remark.created_at,
            }
            for remark in PlanRemark.objects.filter(deliverable=deliverable).order_by("-created_at")[:50]
        ],
        **permissions,
    )
    return data


def update_data(update, can_edit):
    live = {}
    if update.status == "published":
        # a published update is a snapshot; where each deliverable stands now shows what moved since
        live = {
            str(row["deliverable_id"]): {"status": row["status"], "progress": row["progress"]}
            for row in deliverable_rows(update.plan_id)
        }
    return {
        "live": live,
        "id": str(update.id),
        "week_start": update.week_start,
        "status": update.status,
        "health": update.health,
        "suggested_health": update.suggested_health,
        "risks": update.risks,
        "data": {key: value for key, value in update.data.items() if key != "reminded"},
        "published_at": update.published_at,
        "published_by": _str(update.published_by_id),
        "auto_published": update.auto_published,
        "can_edit": can_edit and update.status == "draft",
    }


def update_list_item(update):
    summary = update.data.get("summary", {})
    return {
        "id": str(update.id),
        "week_start": update.week_start,
        "status": update.status,
        "health": update.health or update.suggested_health,
        "progress": summary.get("progress", 0),
        "published_at": update.published_at,
    }
