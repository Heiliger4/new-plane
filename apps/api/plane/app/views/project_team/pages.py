# Python imports
import secrets

# Django imports
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from plane.space.permissions import can_open_project
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.project_team import ProjectTeamPageSerializer, ProjectTeamPageShareSerializer
from plane.db.models import ProjectTeamMember, ProjectTeamPage, ProjectTeamPageAccess, ProjectTeamPageMember
from plane.utils.public_page_assets import public_page_asset_response

from .. import BaseAPIView
from .helpers import (
    get_project_team,
    get_project_with_teamspaces,
    is_project_admin,
    is_team_member,
    record_team_activity,
)

Access = ProjectTeamPageAccess


def visible_pages_q(user, is_admin):
    """
    Page visibility for an authenticated project member (see Security.md, "Teamspace Pages"):
    - private: author only (admins included: private means private)
    - teamspace: members of the page's teamspace, plus project admins who administer it
    - project / public: every non-guest project member
    - specific_users: the author and the invited users
    """
    is_page_team_member = Exists(ProjectTeamMember.objects.filter(team_id=OuterRef("team_id"), member=user))
    is_invited = Exists(ProjectTeamPageMember.objects.filter(page_id=OuterRef("pk"), user=user))

    teamspace_q = Q(access_level=Access.TEAMSPACE) & (Q(is_page_team_member=True) | Q(created_by=user))
    if is_admin:
        teamspace_q = Q(access_level=Access.TEAMSPACE)

    return (
        Q(access_level=Access.PRIVATE, created_by=user)
        | teamspace_q
        | Q(access_level__in=[Access.PROJECT, Access.PUBLIC])
        | (Q(access_level=Access.SPECIFIC_USERS) & (Q(is_invited=True) | Q(created_by=user)))
    ), {"is_page_team_member": is_page_team_member, "is_invited": is_invited}


def visible_pages(queryset, user, is_admin):
    condition, annotations = visible_pages_q(user, is_admin)
    return queryset.annotate(**annotations).filter(condition)


def can_edit_page(user, page, is_admin):
    if page.created_by_id == user.id:
        return True
    # view-only sharing: the people it's shared with can read it; its author and admins can still edit
    if not page.shared_can_edit:
        return is_admin and page.access_level != Access.PRIVATE
    if page.access_level == Access.PRIVATE:
        return False
    if page.access_level == Access.SPECIFIC_USERS:
        return ProjectTeamPageMember.objects.filter(page=page, user=user).exists()
    if is_admin:
        return True
    if page.access_level == Access.TEAMSPACE:
        return is_team_member(user, page.team)
    # project / public pages are editable by any non-guest project member (enforced by allow_permission)
    return True


def can_share_page(user, page, is_admin):
    """Author, teamspace members or admins may change sharing; nobody but the author touches a private page."""
    if page.created_by_id == user.id:
        return True
    if page.access_level == Access.PRIVATE:
        return False
    return is_admin or is_team_member(user, page.team)


def page_queryset():
    return ProjectTeamPage.objects.select_related("team").prefetch_related("page_members")


class ProjectTeamPageEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id, page_id=None):
        team = get_project_team(slug, project_id, team_id)
        is_admin = is_project_admin(request.user, slug, project_id)
        pages = visible_pages(page_queryset().filter(team=team), request.user, is_admin)
        if page_id:
            page = get_object_or_404(pages, pk=page_id)
            data = ProjectTeamPageSerializer(page).data
            data["can_edit"] = can_edit_page(request.user, page, is_admin)
            data["can_share"] = can_share_page(request.user, page, is_admin)
            return Response(data, status=status.HTTP_200_OK)
        return Response(
            ProjectTeamPageSerializer(pages.order_by("-updated_at"), many=True).data,
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, team_id):
        team = get_project_team(slug, project_id, team_id)
        if not (is_team_member(request.user, team) or is_project_admin(request.user, slug, project_id)):
            return Response(
                {"error": "Only teamspace members can create teamspace pages."}, status=status.HTTP_403_FORBIDDEN
            )
        serializer = ProjectTeamPageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # New pages are always teamspace-scoped; sharing is changed explicitly afterwards.
        page = serializer.save(team=team, project_id=team.project_id, access_level=Access.TEAMSPACE)
        record_team_activity(team, request.user, "created", field="page", new_value=page.name, new_identifier=page.id)
        return Response(ProjectTeamPageSerializer(page).data, status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, team_id, page_id):
        team = get_project_team(slug, project_id, team_id)
        is_admin = is_project_admin(request.user, slug, project_id)
        page = get_object_or_404(visible_pages(page_queryset().filter(team=team), request.user, is_admin), pk=page_id)
        if not can_edit_page(request.user, page, is_admin):
            return Response({"error": "You don't have permission to edit this page."}, status=status.HTTP_403_FORBIDDEN)
        payload = {key: request.data[key] for key in ("name", "description_html", "logo_props") if key in request.data}
        serializer = ProjectTeamPageSerializer(page, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        page = serializer.save()
        return Response(ProjectTeamPageSerializer(page).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, team_id, page_id):
        team = get_project_team(slug, project_id, team_id)
        is_admin = is_project_admin(request.user, slug, project_id)
        page = get_object_or_404(visible_pages(page_queryset().filter(team=team), request.user, is_admin), pk=page_id)
        if page.created_by_id != request.user.id and not is_admin:
            return Response(
                {"error": "Only the author or an admin can delete this page."}, status=status.HTTP_403_FORBIDDEN
            )
        # revoke any public link together with the (soft) delete
        page.secret_token = None
        page.delete()
        record_team_activity(team, request.user, "deleted", field="page", old_value=page.name, old_identifier=page.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectTeamPageShareEndpoint(BaseAPIView):
    """Change a page's access tier: private, teamspace, project, specific users or public link."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, team_id, page_id):
        team = get_project_team(slug, project_id, team_id)
        is_admin = is_project_admin(request.user, slug, project_id)
        page = get_object_or_404(visible_pages(page_queryset().filter(team=team), request.user, is_admin), pk=page_id)
        if not can_share_page(request.user, page, is_admin):
            return Response(
                {"error": "You don't have permission to change sharing for this page."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = ProjectTeamPageShareSerializer(data=request.data, context={"project_id": project_id})
        serializer.is_valid(raise_exception=True)
        access_level = serializer.validated_data["access_level"]
        old_access_level = page.access_level

        with transaction.atomic():
            if access_level == Access.SPECIFIC_USERS:
                user_ids = set(serializer.validated_data["shared_user_ids"])
                existing_ids = {
                    str(uid)
                    for uid in ProjectTeamPageMember.objects.filter(page=page).values_list("user_id", flat=True)
                }
                ProjectTeamPageMember.objects.filter(page=page).exclude(user_id__in=user_ids).delete(soft=False)
                ProjectTeamPageMember.objects.bulk_create(
                    [
                        ProjectTeamPageMember(
                            page=page,
                            user_id=user_id,
                            project_id=page.project_id,
                            workspace_id=page.workspace_id,
                            created_by=request.user,
                        )
                        for user_id in user_ids - existing_ids
                    ],
                    ignore_conflicts=True,
                )

            if access_level == Access.PUBLIC:
                # keep an existing link stable; issue a fresh unguessable token otherwise
                if not page.secret_token or old_access_level != Access.PUBLIC:
                    page.secret_token = secrets.token_urlsafe(32)
            else:
                # leaving the public tier revokes the link immediately
                page.secret_token = None

            page.access_level = access_level
            if "can_edit" in serializer.validated_data:
                page.shared_can_edit = serializer.validated_data["can_edit"]
            page.save(update_fields=["access_level", "secret_token", "shared_can_edit", "updated_at", "updated_by"])

        if old_access_level != access_level:
            record_team_activity(
                team,
                request.user,
                "updated",
                field="page_access",
                old_value=old_access_level,
                new_value=access_level,
                new_identifier=page.id,
            )

        data = ProjectTeamPageSerializer(page_queryset().get(pk=page.pk)).data
        data["secret_token"] = page.secret_token
        return Response(data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, team_id, page_id):
        """Return the current share settings, including the public token, to users allowed to share."""
        team = get_project_team(slug, project_id, team_id)
        is_admin = is_project_admin(request.user, slug, project_id)
        page = get_object_or_404(visible_pages(page_queryset().filter(team=team), request.user, is_admin), pk=page_id)
        if not can_share_page(request.user, page, is_admin):
            return Response(
                {"error": "You don't have permission to view sharing for this page."},
                status=status.HTTP_403_FORBIDDEN,
            )
        data = ProjectTeamPageSerializer(page).data
        data["secret_token"] = page.secret_token
        return Response(data, status=status.HTTP_200_OK)


class ProjectSharedTeamPagesEndpoint(BaseAPIView):
    """Teamspace pages shared with the whole project; listed in the project's Pages section."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_project_with_teamspaces(slug, project_id)
        pages = (
            page_queryset()
            .filter(project=project, access_level__in=[Access.PROJECT, Access.PUBLIC])
            .order_by("-updated_at")
        )
        data = ProjectTeamPageSerializer(pages, many=True).data
        team_names = {str(page.id): page.team.name for page in pages}
        for item in data:
            item["team_name"] = team_names.get(str(item["id"]))
        return Response(data, status=status.HTTP_200_OK)


def public_team_page(token):
    """The teamspace page a public link opens (404 when the link was turned off or the page is gone)."""
    return get_object_or_404(
        ProjectTeamPage.objects.select_related("team", "project", "workspace"),
        secret_token=token,
        access_level=Access.PUBLIC,
        team__deleted_at__isnull=True,
        project__archived_at__isnull=True,
        project__deleted_at__isnull=True,
    )


class PublicTeamPageEndpoint(BaseAPIView):
    """Read-only view of a page published through a link.
    Only for someone logged in who is a member or guest of its project."""

    def get(self, request, token):
        page = public_team_page(token)
        if not can_open_project(request.user, page.project_id, page.workspace_id):
            return Response(
                {"error": "You need to be invited to this project to open this page."}, status=status.HTTP_403_FORBIDDEN
            )
        return Response(
            {
                "name": page.name,
                "description_html": page.description_html,
                "logo_props": page.logo_props,
                "team_name": page.team.name,
                "project_name": page.project.name,
                "workspace_name": page.workspace.name,
                "updated_at": page.updated_at,
            },
            status=status.HTTP_200_OK,
        )


class PublicTeamPageAssetEndpoint(BaseAPIView):
    """An image of a teamspace page published through a link (only the page's own images).
    Only for members and guests of its project."""

    def get(self, request, token, asset_id):
        page = public_team_page(token)
        if not can_open_project(request.user, page.project_id, page.workspace_id):
            return Response(
                {"error": "You need to be invited to this project to open this page."}, status=status.HTTP_403_FORBIDDEN
            )
        return public_page_asset_response(request, page.workspace_id, page.description_html, asset_id)
