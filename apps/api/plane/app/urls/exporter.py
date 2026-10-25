from django.urls import path

from plane.app.views import ExportDownloadEndpoint, ExportIssuesEndpoint


urlpatterns = [
    path(
        "workspaces/<str:slug>/export-issues/",
        ExportIssuesEndpoint.as_view(),
        name="export-issues",
    ),
    # a short-lived download link for an export (its creator or a workspace admin)
    path(
        "workspaces/<str:slug>/export-issues/<uuid:pk>/download/",
        ExportDownloadEndpoint.as_view(),
        name="export-issues-download",
    ),
]
