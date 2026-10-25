# Python imports
import uuid
from datetime import timezone as dt_timezone

# Django imports
from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    FileAsset,
    Workspace,
    WorkspaceAnnouncement,
    WorkspaceAnnouncementRead,
    WorkspaceMember,
)
from plane.settings.storage import S3Storage
from plane.utils.path_validator import sanitize_filename

from .. import BaseAPIView

ANNOUNCEMENT_IMAGE_ENTITY_TYPE = "WORKSPACE_ANNOUNCEMENT"
ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/jpg", "image/gif"]
FORMATS = {choice.value for choice in WorkspaceAnnouncement.Format}
KINDS = {choice.value for choice in WorkspaceAnnouncement.Kind}


def image_url(slug, announcement):
    if not announcement.image_asset_id:
        return None
    # the version makes browsers fetch a replaced image instead of a cached one
    return f"/api/workspaces/{slug}/announcement/image/?v={announcement.image_asset_id}"


def problems_of(announcement):
    """Why the announcement can't be shown as it is (empty when it can)."""
    if announcement.format == WorkspaceAnnouncement.Format.IMAGE:
        asset = announcement.image_asset
        if asset is None or not asset.is_uploaded or asset.is_deleted:
            return ["Upload a banner image."]
        return []
    if not announcement.title.strip():
        return ["Add a title."]
    return []


def serialize(slug, announcement):
    return {
        "is_enabled": announcement.is_enabled,
        "format": announcement.format,
        "kind": announcement.kind,
        "title": announcement.title,
        "description": announcement.description,
        "image_asset_id": str(announcement.image_asset_id) if announcement.image_asset_id else None,
        "image_url": image_url(slug, announcement),
        "updated_at": announcement.updated_at,
        "problems": problems_of(announcement),
    }


def is_admin(user, workspace):
    return WorkspaceMember.objects.filter(
        workspace=workspace, member=user, is_active=True, role=ROLE.ADMIN.value
    ).exists()


def has_read(user, workspace, announcement):
    """Whether the person marked this version of the announcement as read (an admin's change shows it again)."""
    return WorkspaceAnnouncementRead.objects.filter(
        workspace=workspace, user=user, announcement_updated_at__gte=announcement.updated_at
    ).exists()


def announcement_of(workspace):
    announcement, _ = WorkspaceAnnouncement.objects.get_or_create(workspace=workspace)
    return announcement


class WorkspaceAnnouncementEndpoint(BaseAPIView):
    """
    The banner on the workspace home page. Every member reads what is shown (nothing when it is off, incomplete or
    already marked as read by them); admins also get the saved settings, and change them. Turning it off keeps
    everything that was written.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        announcement = WorkspaceAnnouncement.objects.filter(workspace=workspace).select_related("image_asset").first()
        shown = None
        if (
            announcement
            and announcement.is_enabled
            and not problems_of(announcement)
            and not has_read(request.user, workspace, announcement)
        ):
            data = serialize(slug, announcement)
            shown = {key: data[key] for key in ("format", "kind", "title", "description", "image_url", "updated_at")}
        return Response(
            {
                "shown": shown,
                "settings": serialize(slug, announcement or WorkspaceAnnouncement(workspace=workspace))
                if is_admin(request.user, workspace)
                else None,
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        announcement = announcement_of(workspace)
        data = request.data
        errors = {}
        if "format" in data:
            if data["format"] not in FORMATS:
                errors["format"] = "Choose an image banner or a text announcement."
            else:
                announcement.format = data["format"]
        if "kind" in data:
            if data["kind"] not in KINDS:
                errors["kind"] = "Choose information, success or security."
            else:
                announcement.kind = data["kind"]
        if "title" in data:
            title = str(data["title"] or "").strip()
            if len(title) > 160:
                errors["title"] = "Keep the title under 160 characters."
            announcement.title = title[:160]
        if "description" in data:
            description = str(data["description"] or "").strip()
            if len(description) > 1000:
                errors["description"] = "Keep the description under 1000 characters."
            announcement.description = description[:1000]
        if "image_asset_id" in data:
            asset_id = data["image_asset_id"]
            if asset_id in (None, ""):
                announcement.image_asset = None
            else:
                asset = FileAsset.objects.filter(
                    pk=asset_id, workspace=workspace, entity_type=ANNOUNCEMENT_IMAGE_ENTITY_TYPE, is_deleted=False
                ).first()
                if asset is None or not asset.is_uploaded:
                    errors["image_asset_id"] = "That image hasn't finished uploading. Upload it again."
                else:
                    announcement.image_asset = asset
        if "is_enabled" in data:
            if not isinstance(data["is_enabled"], bool):
                errors["is_enabled"] = "is_enabled must be true or false."
            else:
                announcement.is_enabled = data["is_enabled"]
        # an announcement can only be switched on once it has everything it needs to be shown
        if not errors and announcement.is_enabled and problems_of(announcement):
            errors["is_enabled"] = problems_of(announcement)[0]
        if errors:
            return Response(
                {"error": next(iter(errors.values())), "errors": errors}, status=status.HTTP_400_BAD_REQUEST
            )
        announcement.save()
        return Response(serialize(slug, announcement), status=status.HTTP_200_OK)


class WorkspaceAnnouncementReadEndpoint(BaseAPIView):
    """
    Any member marks the announcement as read, which hides it for them everywhere until an admin changes it. The client
    sends the updated_at it was shown, so a change made while they were reading still reaches them.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        announcement = WorkspaceAnnouncement.objects.filter(workspace=workspace).first()
        if announcement is None:
            return Response({"error": "There is no announcement."}, status=status.HTTP_404_NOT_FOUND)
        version = announcement.updated_at
        seen = request.data.get("updated_at")
        if seen not in (None, ""):
            seen_at = parse_datetime(str(seen))
            if seen_at is None:
                return Response({"error": "updated_at must be a date and time."}, status=status.HTTP_400_BAD_REQUEST)
            if timezone.is_naive(seen_at):
                seen_at = timezone.make_aware(seen_at, dt_timezone.utc)
            # never past the current version, so a later change still shows
            version = min(seen_at, announcement.updated_at)
        read, _ = WorkspaceAnnouncementRead.objects.update_or_create(
            workspace=workspace,
            user=request.user,
            defaults={"announcement_updated_at": version, "read_at": timezone.now()},
        )
        return Response(
            {"read_at": read.read_at, "announcement_updated_at": read.announcement_updated_at},
            status=status.HTTP_200_OK,
        )


class WorkspaceAnnouncementImageEndpoint(BaseAPIView):
    """
    The banner image: admins upload one (a presigned upload to the file store, then PATCH to say it finished); every
    member can load the current one (a redirect to a short-lived signed link). Admins can also load an uploaded image
    by id, to preview it before saving.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug, asset_id=None):
        workspace = get_object_or_404(Workspace, slug=slug)
        if asset_id is not None:
            if not is_admin(request.user, workspace):
                return Response({"error": "Only admins can preview images."}, status=status.HTTP_403_FORBIDDEN)
            asset = FileAsset.objects.filter(
                pk=asset_id, workspace=workspace, entity_type=ANNOUNCEMENT_IMAGE_ENTITY_TYPE, is_deleted=False
            ).first()
        else:
            announcement = (
                WorkspaceAnnouncement.objects.filter(workspace=workspace).select_related("image_asset").first()
            )
            asset = announcement.image_asset if announcement else None
        if asset is None or not asset.is_uploaded or asset.is_deleted:
            return Response({"error": "There is no banner image."}, status=status.HTTP_404_NOT_FOUND)
        return HttpResponseRedirect(S3Storage(request=request).generate_presigned_url(object_name=asset.asset.name))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        file_type = request.data.get("type", "")
        if file_type not in ALLOWED_IMAGE_TYPES:
            return Response(
                {"error": "Use a JPEG, PNG, WebP or GIF image."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            size = int(request.data.get("size", 0))
        except (TypeError, ValueError):
            size = 0
        if size <= 0 or size > settings.FILE_SIZE_LIMIT:
            return Response(
                {"error": f"The image must be smaller than {settings.FILE_SIZE_LIMIT // (1024 * 1024)} MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        name = sanitize_filename(request.data.get("name")) or "announcement"
        asset_key = f"{workspace.id}/{uuid.uuid4().hex}-{name}"
        asset = FileAsset.objects.create(
            attributes={"name": name, "type": file_type, "size": size},
            asset=asset_key,
            size=size,
            workspace=workspace,
            created_by=request.user,
            entity_type=ANNOUNCEMENT_IMAGE_ENTITY_TYPE,
            entity_identifier=str(workspace.id),
        )
        upload_data = S3Storage(request=request).generate_presigned_post(
            object_name=asset_key, file_type=file_type, file_size=size
        )
        return Response({"asset_id": str(asset.id), "upload_data": upload_data}, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, asset_id=None):
        asset = get_object_or_404(
            FileAsset,
            pk=asset_id,
            workspace__slug=slug,
            entity_type=ANNOUNCEMENT_IMAGE_ENTITY_TYPE,
            is_deleted=False,
        )
        if not S3Storage(request=request).get_object_metadata(object_name=asset.asset.name):
            return Response({"error": "The image didn't reach the file store."}, status=status.HTTP_400_BAD_REQUEST)
        asset.is_uploaded = True
        asset.save(update_fields=["is_uploaded"])
        return Response(
            {"asset_id": str(asset.id), "preview_url": f"/api/workspaces/{slug}/announcement/image/{asset.id}/"},
            status=status.HTTP_200_OK,
        )
