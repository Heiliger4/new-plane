from django.urls import path

from plane.app.views.project_plan import (
    IssuePlanDeliverablesEndpoint,
    PlanActionEndpoint,
    PlanDeliverableEndpoint,
    PlanDeliverableScopeEndpoint,
    PlanPhaseEndpoint,
    PlanPortfolioEndpoint,
    PlanRemarkEndpoint,
    PlanStatusUpdateEndpoint,
    ProjectPlanBaselineEndpoint,
    ProjectPlanEndpoint,
)

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>"
PLAN = f"{PROJECT}/plan"
DELIVERABLE = f"{PLAN}/deliverables/<uuid:deliverable_id>"

urlpatterns = [
    path(f"{PLAN}/", ProjectPlanEndpoint.as_view(), name="project-plan"),
    path(f"{PLAN}/baseline/", ProjectPlanBaselineEndpoint.as_view(), name="project-plan-baseline"),
    path(f"{PLAN}/phases/", PlanPhaseEndpoint.as_view(), name="project-plan-phases"),
    path(f"{PLAN}/phases/<uuid:phase_id>/", PlanPhaseEndpoint.as_view(), name="project-plan-phase"),
    path(f"{PLAN}/deliverables/", PlanDeliverableEndpoint.as_view(), name="project-plan-deliverables"),
    path(f"{DELIVERABLE}/", PlanDeliverableEndpoint.as_view(), name="project-plan-deliverable"),
    path(f"{DELIVERABLE}/scope/", PlanDeliverableScopeEndpoint.as_view(), name="project-plan-deliverable-scope"),
    path(
        f"{DELIVERABLE}/scope/<uuid:scope_id>/",
        PlanDeliverableScopeEndpoint.as_view(),
        name="project-plan-deliverable-scope-entry",
    ),
    path(f"{DELIVERABLE}/actions/", PlanActionEndpoint.as_view(), name="project-plan-actions"),
    path(f"{DELIVERABLE}/actions/<uuid:action_id>/", PlanActionEndpoint.as_view(), name="project-plan-action"),
    path(f"{DELIVERABLE}/remarks/", PlanRemarkEndpoint.as_view(), name="project-plan-remarks"),
    path(f"{DELIVERABLE}/remarks/<uuid:remark_id>/", PlanRemarkEndpoint.as_view(), name="project-plan-remark"),
    path(f"{PLAN}/updates/", PlanStatusUpdateEndpoint.as_view(), name="project-plan-updates"),
    path(
        f"{PLAN}/updates/current/",
        PlanStatusUpdateEndpoint.as_view(),
        {"update_id": "current"},
        name="project-plan-update-current",
    ),
    path(f"{PLAN}/updates/<uuid:update_id>/", PlanStatusUpdateEndpoint.as_view(), name="project-plan-update"),
    path(
        f"{PLAN}/updates/<uuid:update_id>/publish/",
        PlanStatusUpdateEndpoint.as_view(),
        name="project-plan-update-publish",
    ),
    path(
        f"{PROJECT}/issues/<uuid:issue_id>/deliverables/",
        IssuePlanDeliverablesEndpoint.as_view(),
        name="issue-plan-deliverables",
    ),
    path("workspaces/<str:slug>/plan-portfolio/", PlanPortfolioEndpoint.as_view(), name="plan-portfolio"),
]
