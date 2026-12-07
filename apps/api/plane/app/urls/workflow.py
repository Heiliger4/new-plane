from django.urls import path

from plane.app.views.workflow import (
    IssueWorkflowEndpoint,
    IssueWorkflowSendBackEndpoint,
    IssueWorkflowStepsEndpoint,
    WorkflowBoardEndpoint,
    WorkflowSettingsEndpoint,
)

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>"
ISSUE = f"{PROJECT}/issues/<uuid:issue_id>/workflow"

urlpatterns = [
    path(f"{PROJECT}/workflow/", WorkflowSettingsEndpoint.as_view(), name="project-workflow"),
    path(f"{PROJECT}/workflow/board/", WorkflowBoardEndpoint.as_view(), name="project-workflow-board"),
    path(f"{ISSUE}/", IssueWorkflowEndpoint.as_view(), name="issue-workflow"),
    path(f"{ISSUE}/steps/", IssueWorkflowStepsEndpoint.as_view(), name="issue-workflow-steps"),
    path(f"{ISSUE}/send-back/", IssueWorkflowSendBackEndpoint.as_view(), name="issue-workflow-send-back"),
]
