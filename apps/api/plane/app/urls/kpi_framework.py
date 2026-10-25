from django.urls import path

from plane.app.views.kpi_framework import (
    KPICalculationEndpoint,
    KPICustomTemplateEndpoint,
    KPIDirectorEndpoint,
    KPILeaderboardEndpoint,
    KPIEmployeeOfTheMonthEndpoint,
    KPIScorecardEndpoint,
    KPITeamRatingEndpoint,
    KPITemplateEndpoint,
    KPITemplateVersionEndpoint,
)

KPI = "workspaces/<str:slug>/kpi"
PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>"

urlpatterns = [
    path(f"{KPI}/templates/", KPITemplateEndpoint.as_view(), name="kpi-templates"),
    path(f"{KPI}/custom-templates/", KPICustomTemplateEndpoint.as_view(), name="kpi-custom-templates"),
    path(
        f"{KPI}/custom-templates/<str:template_key>/",
        KPICustomTemplateEndpoint.as_view(),
        name="kpi-custom-template",
    ),
    path(
        f"{KPI}/templates/<str:template_key>/versions/<uuid:version_id>/",
        KPITemplateVersionEndpoint.as_view(),
        name="kpi-template-version",
    ),
    path(f"{KPI}/directors/", KPIDirectorEndpoint.as_view(), name="kpi-directors"),
    path(f"{KPI}/directors/<uuid:team_id>/", KPIDirectorEndpoint.as_view(), name="kpi-director"),
    path(f"{KPI}/calculation/", KPICalculationEndpoint.as_view(), name="kpi-calculation"),
    path(f"{KPI}/leaderboard/", KPILeaderboardEndpoint.as_view(), name="kpi-leaderboard"),
    path(
        f"{KPI}/employee-of-the-month/",
        KPIEmployeeOfTheMonthEndpoint.as_view(),
        name="kpi-employee-of-the-month",
    ),
    path(f"{KPI}/members/<uuid:member_id>/scorecard/", KPIScorecardEndpoint.as_view(), name="kpi-scorecard"),
    path(f"{PROJECT}/teams/<uuid:team_id>/kpi/ratings/", KPITeamRatingEndpoint.as_view(), name="kpi-team-ratings"),
]
