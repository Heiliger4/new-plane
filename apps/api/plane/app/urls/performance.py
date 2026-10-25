from django.urls import path

from plane.app.views.performance import (
    AwardImageEndpoint,
    AwardImageFileEndpoint,
    CodeReviewAccessEndpoint,
    CodeReviewLogEndpoint,
    DeveloperPointRuleEndpoint,
    EmployeeOfTheMonthEndpoint,
    IssueTimeTrackingEndpoint,
    IssueTimeTrackingLogEndpoint,
    KPIDefinitionEndpoint,
    KPIEvaluationEndpoint,
    KPIPerformanceLevelEndpoint,
    KPIRewardEndpoint,
    LeaderboardEndpoint,
    PerformanceSettingEndpoint,
    PointLedgerEndpoint,
    StateTimerConfigEndpoint,
    UnderperformanceFlagEndpoint,
)

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>"
PERFORMANCE = "workspaces/<str:slug>/performance"

urlpatterns = [
    # State timer flags
    path(f"{PROJECT}/state-timers/", StateTimerConfigEndpoint.as_view(), name="project-state-timers"),
    path(
        f"{PROJECT}/state-timers/<uuid:state_id>/",
        StateTimerConfigEndpoint.as_view(),
        name="project-state-timer",
    ),
    # Work item time tracking
    path(
        f"{PROJECT}/issues/<uuid:issue_id>/time-tracking/",
        IssueTimeTrackingEndpoint.as_view(),
        name="issue-time-tracking",
    ),
    path(
        f"{PROJECT}/issues/<uuid:issue_id>/time-tracking/logs/",
        IssueTimeTrackingLogEndpoint.as_view(),
        name="issue-time-tracking-logs",
    ),
    # Code review log
    path(f"{PROJECT}/code-reviews/", CodeReviewLogEndpoint.as_view(), name="project-code-reviews"),
    path(f"{PROJECT}/code-reviews/<uuid:pk>/", CodeReviewLogEndpoint.as_view(), name="project-code-review"),
    # Workspace performance configuration
    path(
        f"{PERFORMANCE}/code-review-access/", CodeReviewAccessEndpoint.as_view(), name="performance-code-review-access"
    ),
    path(f"{PERFORMANCE}/settings/", PerformanceSettingEndpoint.as_view(), name="performance-settings"),
    path(f"{PERFORMANCE}/kpis/", KPIDefinitionEndpoint.as_view(), name="performance-kpis"),
    path(f"{PERFORMANCE}/kpis/<uuid:pk>/", KPIDefinitionEndpoint.as_view(), name="performance-kpi"),
    path(
        f"{PERFORMANCE}/kpis/<uuid:kpi_id>/levels/",
        KPIPerformanceLevelEndpoint.as_view(),
        name="performance-kpi-levels",
    ),
    path(
        f"{PERFORMANCE}/kpis/<uuid:kpi_id>/levels/<uuid:pk>/",
        KPIPerformanceLevelEndpoint.as_view(),
        name="performance-kpi-level",
    ),
    path(
        f"{PERFORMANCE}/levels/<uuid:level_id>/rewards/",
        KPIRewardEndpoint.as_view(),
        name="performance-level-rewards",
    ),
    path(
        f"{PERFORMANCE}/levels/<uuid:level_id>/rewards/<uuid:pk>/",
        KPIRewardEndpoint.as_view(),
        name="performance-level-reward",
    ),
    path(f"{PERFORMANCE}/evaluations/", KPIEvaluationEndpoint.as_view(), name="performance-evaluations"),
    path(f"{PERFORMANCE}/point-rules/", DeveloperPointRuleEndpoint.as_view(), name="performance-point-rules"),
    path(
        f"{PERFORMANCE}/point-rules/<uuid:pk>/",
        DeveloperPointRuleEndpoint.as_view(),
        name="performance-point-rule",
    ),
    path(f"{PERFORMANCE}/point-ledger/", PointLedgerEndpoint.as_view(), name="performance-point-ledger"),
    path(f"{PERFORMANCE}/flags/", UnderperformanceFlagEndpoint.as_view(), name="performance-flags"),
    path(f"{PERFORMANCE}/flags/<uuid:pk>/", UnderperformanceFlagEndpoint.as_view(), name="performance-flag"),
    path(f"{PERFORMANCE}/award-images/", AwardImageEndpoint.as_view(), name="performance-award-images"),
    path(
        f"{PERFORMANCE}/award-images/<uuid:pk>/",
        AwardImageEndpoint.as_view(),
        name="performance-award-image",
    ),
    path(
        f"{PERFORMANCE}/award-images/<uuid:pk>/image/",
        AwardImageFileEndpoint.as_view(),
        name="performance-award-image-file",
    ),
    path(f"{PERFORMANCE}/leaderboard/", LeaderboardEndpoint.as_view(), name="performance-leaderboard"),
    path(
        f"{PERFORMANCE}/employee-of-the-month/",
        EmployeeOfTheMonthEndpoint.as_view(),
        name="performance-employee-of-the-month",
    ),
]
