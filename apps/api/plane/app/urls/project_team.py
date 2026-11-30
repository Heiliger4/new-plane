from django.urls import path

from plane.app.views.project_team import (
    ProjectTeamEndpoint,
    ProjectTeamEnableEndpoint,
    GlobalTeamEndpoint,
    ProjectTeamMemberEndpoint,
    ProjectTeamActivityEndpoint,
    ProjectTeamUserPropertiesEndpoint,
    ProjectTeamCycleEndpoint,
    ProjectTeamWorkItemsEndpoint,
    ProjectTeamProgressEndpoint,
    ProjectTeamRelationsEndpoint,
    ProjectTeamCommentEndpoint,
    ProjectTeamViewEndpoint,
    ProjectTeamPageEndpoint,
    ProjectTeamPageShareEndpoint,
    ProjectSharedTeamPagesEndpoint,
    PublicTeamPageAssetEndpoint,
    PublicTeamPageEndpoint,
)

TEAM = "workspaces/<str:slug>/projects/<uuid:project_id>/teams/<uuid:team_id>"

urlpatterns = [
    path("workspaces/<str:slug>/global-teams/", GlobalTeamEndpoint.as_view(), name="global-teams"),
    path("workspaces/<str:slug>/global-teams/<uuid:team_id>/", GlobalTeamEndpoint.as_view(), name="global-team"),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/teams/enable/",
        ProjectTeamEnableEndpoint.as_view(),
        name="project-teams-enable",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/teams/",
        ProjectTeamEndpoint.as_view(),
        name="project-teams",
    ),
    path(f"{TEAM}/", ProjectTeamEndpoint.as_view(), name="project-team-detail"),
    path(f"{TEAM}/members/", ProjectTeamMemberEndpoint.as_view(), name="project-team-members"),
    path(f"{TEAM}/members/<uuid:member_id>/", ProjectTeamMemberEndpoint.as_view(), name="project-team-member"),
    path(f"{TEAM}/activities/", ProjectTeamActivityEndpoint.as_view(), name="project-team-activities"),
    path(f"{TEAM}/user-properties/", ProjectTeamUserPropertiesEndpoint.as_view(), name="project-team-user-properties"),
    path(
        f"{TEAM}/work-items/",
        ProjectTeamWorkItemsEndpoint.as_view({"get": "list"}),
        name="project-team-work-items",
    ),
    path(f"{TEAM}/progress/", ProjectTeamProgressEndpoint.as_view(), name="project-team-progress"),
    path(f"{TEAM}/relations/", ProjectTeamRelationsEndpoint.as_view(), name="project-team-relations"),
    path(f"{TEAM}/cycles/", ProjectTeamCycleEndpoint.as_view(), name="project-team-cycles"),
    path(f"{TEAM}/cycles/<uuid:cycle_id>/", ProjectTeamCycleEndpoint.as_view(), name="project-team-cycle-detail"),
    path(f"{TEAM}/comments/", ProjectTeamCommentEndpoint.as_view(), name="project-team-comments"),
    path(f"{TEAM}/comments/<uuid:comment_id>/", ProjectTeamCommentEndpoint.as_view(), name="project-team-comment"),
    path(f"{TEAM}/views/", ProjectTeamViewEndpoint.as_view(), name="project-team-views"),
    path(f"{TEAM}/views/<uuid:view_id>/", ProjectTeamViewEndpoint.as_view(), name="project-team-view"),
    path(f"{TEAM}/pages/", ProjectTeamPageEndpoint.as_view(), name="project-team-pages"),
    path(f"{TEAM}/pages/<uuid:page_id>/", ProjectTeamPageEndpoint.as_view(), name="project-team-page"),
    path(f"{TEAM}/pages/<uuid:page_id>/share/", ProjectTeamPageShareEndpoint.as_view(), name="project-team-page-share"),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/team-pages/",
        ProjectSharedTeamPagesEndpoint.as_view(),
        name="project-shared-team-pages",
    ),
    path("public/team-pages/<str:token>/", PublicTeamPageEndpoint.as_view(), name="public-team-page"),
    path(
        "public/team-pages/<str:token>/assets/<uuid:asset_id>/",
        PublicTeamPageAssetEndpoint.as_view(),
        name="public-team-page-asset",
    ),
]
