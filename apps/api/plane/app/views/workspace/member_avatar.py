# Python imports
import uuid

# Django imports
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import allow_permission, ROLE
from plane.app.views.base import BaseAPIView
from plane.app.views.workspace.member import _managed_member
from plane.bgtasks.storage_metadata_task import get_asset_object_metadata
from plane.db.models import FileAsset, UserAuditLog
from plane.settings.storage import S3Storage
from plane.utils.cache import generate_cache_key, invalidate_cache
from plane.utils.path_validator import sanitize_filename
from plane.utils.user_audit import log_user_audit

# the same image types a user may pick for their own profile picture
AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp", "image/jpg", "image/gif"]


def _retire_asset(asset_id):
    """Mark an old picture deleted; the storage clean-up job removes the file."""
    FileAsset.objects.filter(id=asset_id, is_deleted=False).update(is_deleted=True, deleted_at=timezone.now())


def _forget_cached_profile(user):
    """The member's own /users/me/ responses are cached per user: drop them so they see the new picture."""
    cache.delete_many(
        [
            generate_cache_key("/api/users/me/", str(user.id)),
            generate_cache_key("/api/users/me/settings/", str(user.id)),
        ]
    )


class WorkspaceMemberAvatarEndpoint(BaseAPIView):
    """
    A workspace admin sets, replaces or removes another member's profile picture. The upload goes to the file store
    the same way a user's own picture does (a presigned POST here, then a PATCH to WorkspaceMemberAvatarUploadEndpoint to say it is uploaded), and the member's
    `avatar_asset` points at it. Each change is written to the user audit log with the admin who made it.
    """

    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        """Start an upload: returns the presigned POST for the file store and the new asset's id."""
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        name = sanitize_filename(request.data.get("name")) or "unnamed"
        file_type = request.data.get("type", "image/jpeg")
        try:
            size = int(request.data.get("size", settings.FILE_SIZE_LIMIT))
        except (TypeError, ValueError):
            return Response({"error": "Size must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        if size < 0:
            return Response({"error": "Size can't be negative."}, status=status.HTTP_400_BAD_REQUEST)
        if file_type not in AVATAR_TYPES:
            return Response(
                {"error": "Invalid file type. Only JPEG, PNG, WebP, JPG and GIF files are allowed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        size_limit = min(size, settings.FILE_SIZE_LIMIT)
        asset_key = f"{uuid.uuid4().hex}-{name}"
        # the picture belongs to the member; created_by records the admin who uploaded it
        asset = FileAsset.objects.create(
            attributes={"name": name, "type": file_type, "size": size_limit},
            asset=asset_key,
            size=size_limit,
            user=workspace_member.member,
            workspace=workspace_member.workspace,
            created_by=request.user,
            entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
        )
        storage = S3Storage(request=request)
        presigned_url = storage.generate_presigned_post(
            object_name=asset_key, file_type=file_type, file_size=size_limit
        )
        return Response(
            {"upload_data": presigned_url, "asset_id": str(asset.id), "asset_url": asset.asset_url},
            status=status.HTTP_200_OK,
        )

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        """Remove the member's picture; they show their initial again."""
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        user = workspace_member.member
        previous_asset_id = user.avatar_asset_id
        if not previous_asset_id and not user.avatar:
            return Response(status=status.HTTP_204_NO_CONTENT)
        if previous_asset_id:
            _retire_asset(previous_asset_id)
        user.avatar = ""
        user.avatar_asset_id = None
        user.save(update_fields=["avatar", "avatar_asset"])
        _forget_cached_profile(user)
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.MEMBER_AVATAR_REMOVED,
            target_user=user,
            workspace=workspace_member.workspace,
            metadata={"previous_asset_id": str(previous_asset_id) if previous_asset_id else None},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberAvatarUploadEndpoint(BaseAPIView):
    """The second step of an admin's upload of a member's picture: the file is in the store, so use it."""

    @invalidate_cache(path="/api/workspaces/:slug/members/", url_params=True, user=False, multiple=True)
    @allow_permission(allowed_roles=[ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk, asset_id):
        """The upload finished: make it the member's picture and retire the old one."""
        workspace_member, error = _managed_member(request, slug, pk, active_only=False)
        if error:
            return error
        user = workspace_member.member
        asset = FileAsset.objects.filter(
            id=asset_id,
            user=user,
            workspace=workspace_member.workspace,
            entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
            is_deleted=False,
        ).first()
        if asset is None:
            return Response({"error": "Upload not found."}, status=status.HTTP_404_NOT_FOUND)
        asset.is_uploaded = True
        asset.attributes = request.data.get("attributes", asset.attributes)
        asset.save(update_fields=["is_uploaded", "attributes"])
        if not asset.storage_metadata:
            get_asset_object_metadata.delay(asset_id=str(asset.id))

        previous_asset_id = user.avatar_asset_id
        if previous_asset_id and previous_asset_id != asset.id:
            _retire_asset(previous_asset_id)
        user.avatar = ""
        user.avatar_asset_id = asset.id
        user.save(update_fields=["avatar", "avatar_asset"])
        _forget_cached_profile(user)
        log_user_audit(
            request=request,
            action=UserAuditLog.Action.MEMBER_AVATAR_CHANGED,
            target_user=user,
            workspace=workspace_member.workspace,
            metadata={
                "asset_id": str(asset.id),
                "previous_asset_id": str(previous_asset_id) if previous_asset_id else None,
            },
        )
        return Response({"avatar_url": user.avatar_url}, status=status.HTTP_200_OK)
