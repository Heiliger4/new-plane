"""
Work item post_save listener for the automatic timer and performance evaluation.
Everything here is guarded so a failure can never break saving a work item.
"""

# Django imports
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

# Module imports
from plane.db.models import Issue
from plane.db.models.state import StateGroup
from plane.utils.exception_logger import log_exception


def enqueue(task, *args):
    try:
        task.delay(*args)
    except Exception as e:
        log_exception(e)


def after_commit(issue_id, workspace_id, completed):
    from plane.bgtasks.kpi_evaluation_task import evaluate_issue_kpis, process_bug_logged
    from plane.utils.performance.points import has_active_regression_rule, is_bug

    try:
        if completed:
            enqueue(evaluate_issue_kpis, str(issue_id))
        if has_active_regression_rule(workspace_id):
            issue = Issue.objects.filter(pk=issue_id).first()
            if issue and is_bug(issue):
                enqueue(process_bug_logged, str(issue_id))
    except Exception as e:
        log_exception(e)


@receiver(post_save, sender=Issue, dispatch_uid="performance_issue_state_timer")
def handle_issue_state_timer(sender, instance, created, raw=False, **kwargs):
    if raw or instance.is_draft:
        return
    try:
        state_changed = created or "state_id" in getattr(instance, "_changes_on_save", [])
        completed = False
        if state_changed and instance.state_id:
            from plane.utils.performance.timer import apply_state_timer

            with transaction.atomic():
                apply_state_timer(instance)
            completed = instance.state.group == StateGroup.COMPLETED.value

        issue_id, workspace_id = instance.id, instance.workspace_id
        transaction.on_commit(lambda: after_commit(issue_id, workspace_id, completed))
    except Exception as e:
        log_exception(e)
