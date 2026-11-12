"""
Documents attached to a project page (PDFs, Word and Excel files, ...), listed in the page's Documents tab.

They sit beside the page's content and don't change it: images in the content stay as they are. Everyone who can
open the page can download them. Uploading and removing are role permissions (Settings, Roles & permissions, Pages):
"Upload documents to pages" lets people add documents, and remove the ones they uploaded; "Remove documents from
pages" lets them remove anyone's. Both also need the right to edit that page, and the page must not be locked or
archived.

Uploads go straight to storage with a presigned post, like work item attachments: POST creates the record and
returns the upload form, the browser uploads the file, then PATCH marks it uploaded.
"""

# Python imports
import uuid

# Django imports
from django.conf import settings
from django.http import HttpResponseRedirect
from django.utils import timezone

# Third party imports
from rest_framework import serializers, status
from rest_framework.response import Response

# Module imports
from plane.bgtasks.storage_metadata_task import get_asset_object_metadata
from plane.db.models import FileAsset, ProjectMember, Workspace
from plane.settings.storage import S3Storage
from plane.utils.path_validator import sanitize_filename
from plane.utils.permissions.access import member_permissions
from plane.utils.permissions.registry import PAGES_REMOVE_DOCUMENTS, PAGES_UPLOAD_DOCUMENTS, PERMISSION_REGISTRY

from ..base import BaseAPIView
from .share import can_edit_project_page, get_project_page


class PageDocumentSerializer(serializers.ModelSerializer):
    asset_url = serializers.CharField(read_only=True)

    class Meta:
        model = FileAsset
        fields = ["id", "attributes", "asset_url", "page", "project", "size", "created_by", "created_at", "updated_at"]
        read_only_fields = fields


def forbidden(message):
    return Response({"error": message}, status=status.HTTP_403_FORBIDDEN)


def not_permitted(permission_key):
    return forbidden(f"Your role doesn't allow this ({PERMISSION_REGISTRY[permission_key].label}).")


def page_documents(page, project_id):
    return FileAsset.objects.filter(
        page=page,
        project_id=project_id,
        entity_type=FileAsset.EntityTypeContext.PAGE_ATTACHMENT,
    )


class PageDocumentEndpoint(BaseAPIView):
    def _page(self, request, slug, project_id, page_id):
        """The page, when the user is an active member of the project and may open it (else a 404 is raised)."""
        if not ProjectMember.objects.filter(
            project_id=project_id, workspace__slug=slug, member=request.user, is_active=True
        ).exists():
            return None
        return get_project_page(slug, project_id, page_id, request.user)

    def _change_refusal(self, request, slug, project_id, page):
        """Why the user can't add or remove documents on this page right now, or None."""
        if page.is_locked:
            return forbidden("The page is locked. Unlock it to change its documents.")
        if page.archived_at:
            return forbidden("The page is archived. Restore it to change its documents.")
        if not can_edit_project_page(request.user, page, slug, project_id):
            return forbidden("This page is shared with you as view only.")
        return None

    def get(self, request, slug, project_id, page_id, pk=None):
        page = self._page(request, slug, project_id, page_id)
        if page is None:
            return forbidden("You don't have access to this project.")

        if pk is None:
            documents = page_documents(page, project_id).filter(is_uploaded=True).order_by("-created_at")
            return Response(PageDocumentSerializer(documents, many=True).data, status=status.HTTP_200_OK)

        document = page_documents(page, project_id).filter(pk=pk, is_uploaded=True).first()
        if document is None:
            return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        storage = S3Storage(request=request)
        presigned_url = storage.generate_presigned_url(
            object_name=document.asset.name,
            disposition="attachment",
            filename=document.attributes.get("name"),
        )
        return HttpResponseRedirect(presigned_url)

    def post(self, request, slug, project_id, page_id):
        page = self._page(request, slug, project_id, page_id)
        if page is None:
            return forbidden("You don't have access to this project.")
        if PAGES_UPLOAD_DOCUMENTS not in member_permissions(request.user, workspace_slug=slug):
            return not_permitted(PAGES_UPLOAD_DOCUMENTS)
        refusal = self._change_refusal(request, slug, project_id, page)
        if refusal is not None:
            return refusal

        name = sanitize_filename(request.data.get("name")) or "unnamed"
        file_type = request.data.get("type", False)
        try:
            size = int(request.data.get("size", settings.FILE_SIZE_LIMIT))
        except (TypeError, ValueError):
            return Response({"error": "Size must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        if size < 0:
            return Response({"error": "Size can't be negative."}, status=status.HTTP_400_BAD_REQUEST)
        if not file_type or file_type not in settings.ATTACHMENT_MIME_TYPES:
            return Response({"error": "This type of file can't be attached."}, status=status.HTTP_400_BAD_REQUEST)
        if size > settings.FILE_SIZE_LIMIT:
            limit_mb = settings.FILE_SIZE_LIMIT // (1024 * 1024)
            return Response({"error": f"The file is larger than {limit_mb} MB."}, status=status.HTTP_400_BAD_REQUEST)

        workspace = Workspace.objects.get(slug=slug)
        asset_key = f"{workspace.id}/{uuid.uuid4().hex}-{name}"
        document = FileAsset.objects.create(
            attributes={"name": name, "type": file_type, "size": size},
            asset=asset_key,
            size=size,
            workspace_id=workspace.id,
            project_id=project_id,
            page=page,
            created_by=request.user,
            entity_type=FileAsset.EntityTypeContext.PAGE_ATTACHMENT,
        )
        storage = S3Storage(request=request)
        presigned_url = storage.generate_presigned_post(object_name=asset_key, file_type=file_type, file_size=size)
        return Response(
            {
                "upload_data": presigned_url,
                "asset_id": str(document.id),
                "attachment": PageDocumentSerializer(document).data,
                "asset_url": document.asset_url,
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request, slug, project_id, page_id, pk):
        """The browser finished the upload: show the document on the page."""
        page = self._page(request, slug, project_id, page_id)
        if page is None:
            return forbidden("You don't have access to this project.")
        document = page_documents(page, project_id).filter(pk=pk).first()
        if document is None:
            return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)
        # only the person who started the upload finishes it
        if document.created_by_id != request.user.id:
            return forbidden("Only the person who uploaded this document can finish its upload.")
        if not document.is_uploaded:
            document.is_uploaded = True
            document.save(update_fields=["is_uploaded", "updated_at"])
        if not document.storage_metadata:
            get_asset_object_metadata.delay(str(document.id))
        return Response(PageDocumentSerializer(document).data, status=status.HTTP_200_OK)

    def delete(self, request, slug, project_id, page_id, pk):
        page = self._page(request, slug, project_id, page_id)
        if page is None:
            return forbidden("You don't have access to this project.")
        document = page_documents(page, project_id).filter(pk=pk).first()
        if document is None:
            return Response({"error": "Document not found."}, status=status.HTTP_404_NOT_FOUND)

        permissions = member_permissions(request.user, workspace_slug=slug)
        own_upload = document.created_by_id == request.user.id
        if PAGES_REMOVE_DOCUMENTS not in permissions and not (own_upload and PAGES_UPLOAD_DOCUMENTS in permissions):
            return not_permitted(PAGES_REMOVE_DOCUMENTS)
        refusal = self._change_refusal(request, slug, project_id, page)
        if refusal is not None:
            return refusal

        # soft delete, like work item attachments: the file is cleaned up with the other deleted assets
        document.is_deleted = True
        document.deleted_at = timezone.now()
        document.save(update_fields=["is_deleted", "deleted_at", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
