# Third Party imports
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import allow_permission, ROLE
from plane.app.serializers import ExporterHistorySerializer
from plane.bgtasks.export_task import issue_export_task
from plane.db.models import ExporterHistory, Project, Workspace, WorkspaceMember
from plane.settings.storage import S3Storage

# Module imports
from .. import BaseAPIView


class ExportIssuesEndpoint(BaseAPIView):
    model = ExporterHistory
    serializer_class = ExporterHistorySerializer

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        # Get the workspace
        workspace = Workspace.objects.get(slug=slug)

        provider = request.data.get("provider", False)
        multiple = request.data.get("multiple", False)
        project_ids = request.data.get("project", [])

        if provider in ["csv", "xlsx", "json"]:
            if not project_ids:
                project_ids = Project.objects.filter(
                    workspace__slug=slug,
                    project_projectmember__member=request.user,
                    project_projectmember__is_active=True,
                    archived_at__isnull=True,
                ).values_list("id", flat=True)
                project_ids = [str(project_id) for project_id in project_ids]

            exporter = ExporterHistory.objects.create(
                workspace=workspace,
                project=project_ids,
                initiated_by=request.user,
                provider=provider,
                type="issue_exports",
            )

            issue_export_task.delay(
                provider=exporter.provider,
                workspace_id=workspace.id,
                project_ids=project_ids,
                token_id=exporter.token,
                multiple=multiple,
                slug=slug,
            )
            return Response(
                {"message": "Once the export is ready you will be able to download it"},
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {"error": f"Provider '{provider}' not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        exporter_history = ExporterHistory.objects.filter(workspace__slug=slug, type="issue_exports").select_related(
            "workspace", "initiated_by"
        )
        # admins see every export; members only their own (an export can cover projects others aren't in)
        if not _is_workspace_admin(request.user, slug):
            exporter_history = exporter_history.filter(initiated_by=request.user)

        if request.GET.get("per_page", False) and request.GET.get("cursor", False):
            return self.paginate(
                order_by=request.GET.get("order_by", "-created_at"),
                request=request,
                queryset=exporter_history,
                on_results=lambda exporter_history: ExporterHistorySerializer(exporter_history, many=True).data,
            )
        else:
            return Response(
                {"error": "per_page and cursor are required"},
                status=status.HTTP_400_BAD_REQUEST,
            )


DOWNLOAD_LINK_SECONDS = 300


def _is_workspace_admin(user, slug):
    return WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, is_active=True, role=ROLE.ADMIN.value
    ).exists()


class ExportDownloadEndpoint(BaseAPIView):
    """
    A short-lived link to download an export (its creator or a workspace admin). Exports are kept private in storage;
    links are made on request, valid DOWNLOAD_LINK_SECONDS, and never stored.
    """

    @allow_permission(allowed_roles=[ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, pk):
        exporter = ExporterHistory.objects.filter(pk=pk, workspace__slug=slug, type="issue_exports").first()
        if exporter is None or (
            exporter.initiated_by_id != request.user.id and not _is_workspace_admin(request.user, slug)
        ):
            return Response({"error": "Export not found."}, status=status.HTTP_404_NOT_FOUND)
        if exporter.status != "completed" or not exporter.key:
            return Response({"error": "This export isn't ready."}, status=status.HTTP_400_BAD_REQUEST)
        storage = S3Storage(request=request)
        url = storage.generate_presigned_url(
            object_name=exporter.key,
            expiration=DOWNLOAD_LINK_SECONDS,
            disposition="attachment",
            filename=exporter.key.rsplit("/", 1)[-1],
        )
        if not url:
            return Response(
                {"error": "The download link couldn't be made."}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        # links relative to the app where the deployment serves storage under /uploads
        relative = getattr(storage, "_public", None)
        return Response({"url": relative(url) if relative else url, "expires_in": DOWNLOAD_LINK_SECONDS})
