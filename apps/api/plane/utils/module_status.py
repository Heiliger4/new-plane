"""
A module's status follows its work items: once every one of them is done (or cancelled) the module is Completed, and
a completed module whose work is reopened or added to goes back to In progress. A module someone cancelled, or one
with no work items yet, keeps the status people gave it.
"""

# Django imports
from django.db.models import Count, Q

# Module imports
from plane.db.models import Issue, Module

FINISHED = ("completed", "cancelled")
# statuses a module leaves on its own once its work is finished
OPEN_STATUSES = ("backlog", "planned", "in-progress", "paused")


def sync_module_status(module_ids):
    """Bring the given modules' status in line with their work items. Returns how many changed."""
    module_ids = [module_id for module_id in module_ids if module_id]
    if not module_ids:
        return 0
    counts = (
        Issue.issue_objects.filter(
            issue_module__module_id__in=module_ids,
            issue_module__deleted_at__isnull=True,
        )
        .values("issue_module__module_id")
        .annotate(
            total=Count("id", distinct=True), finished=Count("id", distinct=True, filter=Q(state__group__in=FINISHED))
        )
    )
    by_module = {row["issue_module__module_id"]: row for row in counts}
    done, reopened = [], []
    for module in Module.objects.filter(pk__in=module_ids, archived_at__isnull=True).only("id", "status"):
        row = by_module.get(module.id)
        if not row or not row["total"]:
            continue
        all_finished = row["finished"] == row["total"]
        if all_finished and module.status in OPEN_STATUSES:
            done.append(module.id)
        elif not all_finished and module.status == "completed":
            reopened.append(module.id)
    changed = 0
    if done:
        changed += Module.objects.filter(pk__in=done).update(status="completed")
    if reopened:
        changed += Module.objects.filter(pk__in=reopened).update(status="in-progress")
    return changed


def modules_of_issues(issue_ids):
    """The modules the given work items are in."""
    from plane.db.models import ModuleIssue

    return list(
        ModuleIssue.objects.filter(issue_id__in=issue_ids, deleted_at__isnull=True)
        .values_list("module_id", flat=True)
        .distinct()
    )


def sync_project_modules(project_ids):
    """Every module of the given projects (the daily check, which catches bulk changes made without a save)."""
    return sync_module_status(
        list(Module.objects.filter(project_id__in=project_ids, archived_at__isnull=True).values_list("id", flat=True))
    )
