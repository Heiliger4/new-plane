# Third party imports
from celery import shared_task

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import Issue, IssueAssignee
from plane.utils.exception_logger import log_exception
from plane.utils.performance.points import (
    allocate_completion_points,
    allocate_regression_penalties,
    raise_underperformance_flags,
)
from plane.utils.performance.scoring import evaluate_developer


def evaluate_developers(workspace_id, developer_ids, day, trigger_issue_id=None):
    evaluations = []
    for developer_id in set(developer_ids):
        evaluations.extend(evaluate_developer(workspace_id, developer_id, day, trigger_issue_id=trigger_issue_id))
    raise_underperformance_flags(evaluations)
    return evaluations


@shared_task
def evaluate_issue_kpis(issue_id):
    """Re-score every assignee of a completed work item for the month it was completed in, then award points."""
    try:
        issue = Issue.objects.filter(pk=issue_id).select_related("state").first()
        if issue is None or issue.completed_at is None:
            return
        allocate_completion_points(issue)
        developer_ids = IssueAssignee.objects.filter(issue_id=issue.id).values_list("assignee_id", flat=True)
        evaluate_developers(issue.workspace_id, developer_ids, issue.completed_at.date(), trigger_issue_id=issue.id)
    except Exception as e:
        log_exception(e)


@shared_task
def process_bug_logged(issue_id):
    """Apply regression penalties for a bug work item and re-score the developers it counts against."""
    try:
        issue = Issue.objects.filter(pk=issue_id).first()
        if issue is None:
            return
        entries = allocate_regression_penalties(issue)
        developer_ids = {entry.developer_id for entry in entries}
        developer_ids |= set(IssueAssignee.objects.filter(issue_id=issue.id).values_list("assignee_id", flat=True))
        if issue.parent_id:
            developer_ids |= set(
                IssueAssignee.objects.filter(issue_id=issue.parent_id).values_list("assignee_id", flat=True)
            )
        evaluate_developers(issue.workspace_id, developer_ids, timezone.now().date(), trigger_issue_id=issue.id)
    except Exception as e:
        log_exception(e)
