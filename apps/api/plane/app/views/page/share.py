"""
Sharing for project pages, mirroring the teamspace page tiers (minus "teamspace"):

- private:        access=PRIVATE, nobody invited       -> the owner only
- specific_users: access=PRIVATE, PageShareMember rows -> the owner and the invited people
- project:        access=PUBLIC, no share token        -> every project member (upstream behaviour)
- public:         access=PUBLIC, share token set       -> every project member, plus anyone with the link (read only)

The tier is derived from the existing `access` column so every upstream code path that only knows
public/private keeps working unchanged.
"""

# Python imports
import secrets

# Django imports
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import serializers, status
from plane.space.permissions import can_open_project
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.project_team.helpers import is_project_admin
from plane.db.models import Page, PageShareMember, ProjectMember
from plane.utils.public_page_assets import public_page_asset_response

from ..base import BaseAPIView

PRIVATE = "private"
SPECIFIC_USERS = "specific_users"
PROJECT = "project"
PUBLIC = "public"
SHARE_LEVELS = (PRIVATE, SPECIFIC_USERS, PROJECT, PUBLIC)


def shared_with_user_q(user):
    """Matches private pages that were shared with `user` through "Specific people"."""
    return Q(Exists(PageShareMember.objects.filter(page_id=OuterRef("pk"), user=user)))


def visible_page_q(user):
    """Owner, project-wide pages, or private pages shared with the user."""
    return Q(owned_by=user) | Q(access=Page.PUBLIC_ACCESS) | shared_with_user_q(user)


def is_shared_with(page, user):
    return PageShareMember.objects.filter(page=page, user=user).exists()


def get_share_level(page):
    if page.access == Page.PUBLIC_ACCESS:
        return PUBLIC if page.share_token else PROJECT
    return SPECIFIC_USERS if PageShareMember.objects.filter(page=page).exists() else PRIVATE


def reset_page_sharing(page):
    """Called when `access` is flipped through the legacy public/private toggle: drop invitees and the link."""
    PageShareMember.objects.filter(page=page).delete(soft=False)
    if page.share_token:
        page.share_token = None
        page.save(update_fields=["share_token", "updated_at"])


def shareable_user_ids(project_id):
    """The people a page can be shared with: the project's active members and guests (no bots)."""
    return {
        str(member_id)
        for member_id in ProjectMember.objects.filter(
            project_id=project_id, is_active=True, member__is_bot=False
        ).values_list("member_id", flat=True)
    }


def is_project_guest(user, project_id):
    return ProjectMember.objects.filter(
        project_id=project_id, member=user, is_active=True, role=ROLE.GUEST.value
    ).exists()


def guest_page_q(user):
    """The pages a guest sees (read-only): their own, the project's pages and those shared with them."""
    return visible_page_q(user)


def can_edit_project_page(user, page, slug, project_id):
    """
    The owner and project admins always; anyone else only when the page lets the people it's shared with edit it:
    invited people on "Specific people" (guests included), non-guest project members on "Project" and "Public link".
    """
    if page.owned_by_id == user.id or is_project_admin(user, slug, project_id):
        return True
    if not page.shared_can_edit:
        return False
    level = get_share_level(page)
    if level == PRIVATE:
        return False
    if level == SPECIFIC_USERS:
        return is_shared_with(page, user)
    if is_project_guest(user, project_id):
        return False
    return ProjectMember.objects.filter(
        project_id=project_id, member=user, is_active=True, role__gte=ROLE.MEMBER.value
    ).exists()


def view_only_response():
    return Response(
        {"error": "This page is shared with you as view only."},
        status=status.HTTP_403_FORBIDDEN,
    )


def can_share_page(user, page, slug, project_id):
    """The owner always; project admins too, except on a fully private page."""
    if page.owned_by_id == user.id:
        return True
    if get_share_level(page) == PRIVATE:
        return False
    return is_project_admin(user, slug, project_id)


class ProjectPageShareSerializer(serializers.Serializer):
    access_level = serializers.ChoiceField(choices=SHARE_LEVELS)
    shared_user_ids = serializers.ListField(child=serializers.UUIDField(), required=False, allow_empty=True)
    # whether the people it's shared with may edit it (true) or only view it (false)
    can_edit = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if attrs["access_level"] == SPECIFIC_USERS:
            unique_ids = list(dict.fromkeys(str(user_id) for user_id in attrs.get("shared_user_ids") or []))
            if not unique_ids:
                raise serializers.ValidationError({"shared_user_ids": "Pick at least one person to share with."})
            eligible_ids = shareable_user_ids(self.context["project_id"])
            if any(user_id not in eligible_ids for user_id in unique_ids):
                raise serializers.ValidationError(
                    {"shared_user_ids": "Pages can only be shared with this project's members and guests."}
                )
            attrs["shared_user_ids"] = unique_ids
        return attrs


def get_project_page(slug, project_id, page_id, user):
    return get_object_or_404(
        Page.objects.filter(visible_page_q(user)),
        pk=page_id,
        workspace__slug=slug,
        project_pages__project_id=project_id,
        project_pages__deleted_at__isnull=True,
    )


def share_details(page):
    return {
        "id": str(page.id),
        "access": page.access,
        "access_level": get_share_level(page),
        "shared_user_ids": [
            str(user_id) for user_id in PageShareMember.objects.filter(page=page).values_list("user_id", flat=True)
        ],
        "secret_token": page.share_token if page.access == Page.PUBLIC_ACCESS else None,
        "can_edit": page.shared_can_edit,
    }


class ProjectPageShareEndpoint(BaseAPIView):
    """Read or change who can access a project page."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, page_id):
        page = get_project_page(slug, project_id, page_id, request.user)
        if not can_share_page(request.user, page, slug, project_id):
            return Response(
                {"error": "You don't have permission to view sharing for this page."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(share_details(page), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, page_id):
        page = get_project_page(slug, project_id, page_id, request.user)
        if not can_share_page(request.user, page, slug, project_id):
            return Response(
                {"error": "You don't have permission to change sharing for this page."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if page.archived_at:
            return Response({"error": "Archived pages can't be shared."}, status=status.HTTP_400_BAD_REQUEST)

        serializer = ProjectPageShareSerializer(data=request.data, context={"project_id": project_id})
        serializer.is_valid(raise_exception=True)
        access_level = serializer.validated_data["access_level"]
        was_public_link = page.access == Page.PUBLIC_ACCESS and bool(page.share_token)

        with transaction.atomic():
            members = PageShareMember.objects.filter(page=page)
            if access_level == SPECIFIC_USERS:
                user_ids = set(serializer.validated_data["shared_user_ids"])
                existing_ids = {str(user_id) for user_id in members.values_list("user_id", flat=True)}
                members.exclude(user_id__in=user_ids).delete(soft=False)
                PageShareMember.objects.bulk_create(
                    [
                        PageShareMember(
                            page=page,
                            user_id=user_id,
                            workspace_id=page.workspace_id,
                            created_by=request.user,
                        )
                        for user_id in user_ids - existing_ids
                    ],
                    ignore_conflicts=True,
                )
            else:
                members.delete(soft=False)

            if access_level == PUBLIC:
                # keep an existing link stable; issue a fresh unguessable token otherwise
                if not was_public_link:
                    page.share_token = secrets.token_urlsafe(32)
            else:
                # leaving the public tier revokes the link immediately
                page.share_token = None

            page.access = Page.PRIVATE_ACCESS if access_level in (PRIVATE, SPECIFIC_USERS) else Page.PUBLIC_ACCESS
            if "can_edit" in serializer.validated_data:
                page.shared_can_edit = serializer.validated_data["can_edit"]
            page.save(update_fields=["access", "share_token", "shared_can_edit", "updated_at", "updated_by"])

        return Response(share_details(page), status=status.HTTP_200_OK)


def public_project_page(token):
    """The project page a public link opens, or None when the link was turned off or the page is gone."""
    return (
        Page.objects.filter(
            share_token=token,
            access=Page.PUBLIC_ACCESS,
            archived_at__isnull=True,
            project_pages__deleted_at__isnull=True,
            project_pages__project__archived_at__isnull=True,
            project_pages__project__deleted_at__isnull=True,
        )
        .select_related("workspace")
        .first()
    )


NOT_INVITED = "You need to be invited to this project to open this page."


class PublicProjectPageEndpoint(BaseAPIView):
    """Read-only view of a project page published through a link.
    Only for someone logged in who is a member or guest of its project."""

    def get(self, request, token):
        page = public_project_page(token)
        if page is None:
            return Response({"error": "Page not found."}, status=status.HTTP_404_NOT_FOUND)
        if not can_open_project(request.user, page.projects.values_list("id", flat=True).first(), page.workspace_id):
            return Response({"error": NOT_INVITED}, status=status.HTTP_403_FORBIDDEN)
        project = page.projects.filter(archived_at__isnull=True).first()
        return Response(
            {
                "name": page.name,
                "description_html": page.description_html,
                "logo_props": page.logo_props,
                "project_name": project.name if project else None,
                "workspace_name": page.workspace.name,
                "updated_at": page.updated_at,
            },
            status=status.HTTP_200_OK,
        )


class PublicProjectPageAssetEndpoint(BaseAPIView):
    """An image of a project page published through a link (only the page's own images).
    Only for someone logged in who is a member or guest of its project."""

    def get(self, request, token, asset_id):
        page = public_project_page(token)
        if page is None:
            return Response({"error": "Page not found."}, status=status.HTTP_404_NOT_FOUND)
        if not can_open_project(request.user, page.projects.values_list("id", flat=True).first(), page.workspace_id):
            return Response({"error": NOT_INVITED}, status=status.HTTP_403_FORBIDDEN)
        return public_page_asset_response(request, page.workspace_id, page.description_html, asset_id)
