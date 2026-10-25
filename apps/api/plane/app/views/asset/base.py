# Django imports
from django.conf import settings

# Third party imports
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser

# Module imports
from ..base import BaseAPIView, BaseViewSet
from plane.app.permissions import WorkspaceMemberPermission
from plane.db.models import FileAsset, Workspace
from plane.app.serializers import FileAssetSerializer
from plane.utils.path_validator import sanitize_filename
from .v2 import can_access_project


def checked_upload(request):
    """
    The file of an old direct upload, checked like the current upload routes (type and size).
    Returns (fields to save, None) or (None, refusal). Nothing but the file itself comes from the request,
    so an upload can't be tied to another person, project, work item or page.
    """
    upload = request.FILES.get("asset")
    if upload is None:
        return None, Response({"error": "A file is required."}, status=status.HTTP_400_BAD_REQUEST)
    if upload.content_type not in settings.ATTACHMENT_MIME_TYPES:
        return None, Response({"error": "Invalid file type.", "status": False}, status=status.HTTP_400_BAD_REQUEST)
    if upload.size > settings.FILE_SIZE_LIMIT:
        return None, Response({"error": "File too large.", "status": False}, status=status.HTTP_400_BAD_REQUEST)
    attributes = {"name": sanitize_filename(upload.name) or "unnamed", "type": upload.content_type, "size": upload.size}
    return {"asset": upload, "attributes": attributes, "size": upload.size, "is_uploaded": True}, None


def project_files_only(request, workspace_id, files):
    """Files of a project are for that project's members (the same rule as the v2 file endpoints)."""
    return [f for f in files if can_access_project(request.user, workspace_id, f.project_id)]


class FileAssetEndpoint(BaseAPIView):
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    permission_classes = [IsAuthenticated, WorkspaceMemberPermission]

    """
    A viewset for viewing and editing task instances.
    """

    def get(self, request, workspace_id, asset_key):
        asset_key = str(workspace_id) + "/" + asset_key
        files = project_files_only(request, workspace_id, FileAsset.objects.filter(asset=asset_key))
        if files:
            serializer = FileAssetSerializer(files, context={"request": request}, many=True)
            return Response({"data": serializer.data, "status": True}, status=status.HTTP_200_OK)
        else:
            return Response(
                {"error": "Asset key does not exist", "status": False},
                status=status.HTTP_200_OK,
            )

    def post(self, request, slug):
        # WorkspaceMemberPermission already rejects unknown slugs before this runs.
        # Use .get() so any TOCTOU race still surfaces as a 404 via ObjectDoesNotExist.
        workspace = Workspace.objects.get(slug=slug)
        fields, refusal = checked_upload(request)
        if refusal is not None:
            return refusal
        upload = fields.pop("asset")
        serializer = FileAssetSerializer(data={"asset": upload})
        if serializer.is_valid():
            serializer.save(workspace_id=workspace.id, **fields)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, workspace_id, asset_key):
        asset_key = str(workspace_id) + "/" + asset_key
        file_asset = FileAsset.objects.get(asset=asset_key)
        if not project_files_only(request, workspace_id, [file_asset]):
            raise FileAsset.DoesNotExist
        file_asset.is_deleted = True
        file_asset.save(update_fields=["is_deleted"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class FileAssetViewSet(BaseViewSet):
    permission_classes = [IsAuthenticated, WorkspaceMemberPermission]

    def restore(self, request, workspace_id, asset_key):
        asset_key = str(workspace_id) + "/" + asset_key
        file_asset = FileAsset.objects.get(asset=asset_key)
        if not project_files_only(request, workspace_id, [file_asset]):
            raise FileAsset.DoesNotExist
        file_asset.is_deleted = False
        file_asset.save(update_fields=["is_deleted"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserAssetsEndpoint(BaseAPIView):
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request, asset_key):
        files = FileAsset.objects.filter(asset=asset_key, created_by=request.user)
        if files.exists():
            serializer = FileAssetSerializer(files, context={"request": request}, many=True)
            return Response({"data": serializer.data, "status": True}, status=status.HTTP_200_OK)
        else:
            return Response(
                {"error": "Asset key does not exist", "status": False},
                status=status.HTTP_200_OK,
            )

    def post(self, request):
        fields, refusal = checked_upload(request)
        if refusal is not None:
            return refusal
        upload = fields.pop("asset")
        serializer = FileAssetSerializer(data={"asset": upload})
        if serializer.is_valid():
            serializer.save(**fields)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, asset_key):
        file_asset = FileAsset.objects.get(asset=asset_key, created_by=request.user)
        file_asset.is_deleted = True
        file_asset.save(update_fields=["is_deleted"])
        return Response(status=status.HTTP_204_NO_CONTENT)
