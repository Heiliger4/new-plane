from django.urls import path

from plane.app.views.release import (
    ProjectReleaseEndpoint,
    ProjectReleaseIssueEndpoint,
    ProjectReleaseChangelogEndpoint,
    IssueReleaseEndpoint,
    ProjectReleaseIssueMapEndpoint,
)

PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>"
RELEASE = f"{PROJECT}/releases/<uuid:release_id>"

urlpatterns = [
    path(f"{PROJECT}/releases/", ProjectReleaseEndpoint.as_view(), name="project-releases"),
    path(f"{RELEASE}/", ProjectReleaseEndpoint.as_view(), name="project-release-detail"),
    path(f"{RELEASE}/issues/", ProjectReleaseIssueEndpoint.as_view(), name="project-release-issues"),
    path(
        f"{RELEASE}/issues/<uuid:issue_id>/",
        ProjectReleaseIssueEndpoint.as_view(),
        name="project-release-issue",
    ),
    path(f"{RELEASE}/changelog/", ProjectReleaseChangelogEndpoint.as_view(), name="project-release-changelog"),
    path(f"{PROJECT}/issues/<uuid:issue_id>/releases/", IssueReleaseEndpoint.as_view(), name="issue-releases"),
    path(f"{PROJECT}/release-issues/", ProjectReleaseIssueMapEndpoint.as_view(), name="project-release-issue-map"),
]
