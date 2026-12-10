# Python imports
import re

# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.directors import (
    DIRECTOR_ROLE_KEY,
    apply_access_change,
    is_director,
    revoke_director_access,
    sync_project_access,
)
from plane.utils.global_teams import drop_ineligible_directors, sync_member_teamspaces
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import ProjectMember, Workspace, WorkspaceMember, WorkspaceRole
from plane.utils.permissions.access import effective_role, ensure_roles, has_permission, role_permissions
from plane.utils.permissions.registry import (
    ADMIN,
    BASE_ROLE_LABELS,
    BUILT_IN_KEY_BY_BASE,
    GUEST,
    PERMISSION_REGISTRY,
    PROJECTS_VIEW_ALL,
    ROLES_MANAGE,
    list_permissions,
)

from .. import BaseAPIView


BASE_ROLE_KEYS = set(BUILT_IN_KEY_BY_BASE.values())


def bad_request(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def slugify(value):
    key = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")[:64]
    return f"r_{key}"[:64] if key and not key[0].isalpha() else key


def serialize_role(role, member_count=0):
    return {
        "id": str(role.id),
        "key": role.key,
        "name": role.name,
        "description": role.description,
        "base_role": role.base_role,
        "base_role_label": BASE_ROLE_LABELS.get(role.base_role, ""),
        # Admins hold every permission; the stored list is shown as granted for them
        "permissions": sorted(role_permissions(role)),
        "is_system": role.is_system,
        "is_locked": role.is_system and role.base_role == ADMIN,
        # Admin, Member and Guest mirror the built-in roles and always exist
        "is_deletable": role.key not in BASE_ROLE_KEYS,
        "member_count": member_count,
    }


def clean_permissions(value, base_role, role_key=None):
    if not isinstance(value, list) or any(not isinstance(key, str) for key in value):
        raise ValueError("Permissions must be a list of permission keys.")
    unknown = [key for key in value if key not in PERMISSION_REGISTRY]
    if unknown:
        raise ValueError(f"Unknown permissions: {', '.join(unknown)}.")
    reserved = [key for key in value if PERMISSION_REGISTRY[key].exclusive_to not in (None, role_key)]
    if reserved:
        raise ValueError("These permissions belong to one built-in role only: " + ", ".join(reserved) + ".")
    if base_role == GUEST:
        refused = [key for key in value if not PERMISSION_REGISTRY[key].allow_guest]
        if refused:
            raise ValueError("Roles based on Guest cannot have these permissions: " + ", ".join(refused) + ".")
    return sorted(set(value))


def holders_of(role):
    """Ids of the active members whose role is `role` (a built-in Member or Guest role included)."""
    roles_by_key = {item.key: item for item in ensure_roles(role.workspace_id)}
    members = WorkspaceMember.objects.filter(
        workspace_id=role.workspace_id, is_active=True, member__is_bot=False
    ).select_related("custom_role")
    return [
        member.member_id for member in members if getattr(effective_role(member, roles_by_key), "id", None) == role.id
    ]


class WorkspaceRoleEndpoint(BaseAPIView):
    """Workspace roles: built-in Admin / Member / Director / Guest plus roles admins create."""

    def payload(self, request, workspace):
        roles = ensure_roles(workspace.id)
        roles_by_key = {role.key: role for role in roles}
        members = WorkspaceMember.objects.filter(
            workspace=workspace, is_active=True, member__is_bot=False
        ).select_related("custom_role")
        assignments = {}
        counts = {}
        for member in members:
            role = effective_role(member, roles_by_key)
            if role is None:
                continue
            assignments[str(member.member_id)] = str(role.id)
            counts[role.id] = counts.get(role.id, 0) + 1
        return {
            "roles": [serialize_role(role, counts.get(role.id, 0)) for role in roles],
            "permissions": [permission.describe() for permission in list_permissions()],
            "assignments": assignments,
            "can_manage": has_permission(request.user, ROLES_MANAGE, workspace_id=workspace.id),
        }

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(self.payload(request, workspace), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not has_permission(request.user, ROLES_MANAGE, workspace_id=workspace.id):
            return Response({"error": "You cannot manage roles."}, status=status.HTTP_403_FORBIDDEN)
        name = str(request.data.get("name") or "").strip()
        if not name or len(name) > 100:
            return bad_request("The role name is required and must be at most 100 characters.")
        try:
            base_role = int(request.data.get("base_role", 15))
        except (TypeError, ValueError):
            base_role = -1
        if base_role not in BASE_ROLE_LABELS:
            return bad_request("Choose Admin, Member or Guest as the base role.")
        if (
            base_role == ADMIN
            and not WorkspaceMember.objects.filter(
                workspace=workspace, member=request.user, role=ADMIN, is_active=True
            ).exists()
        ):
            return bad_request("Only admins can create roles based on Admin.")
        try:
            permissions = clean_permissions(request.data.get("permissions", []), base_role)
        except ValueError as error:
            return bad_request(str(error))
        key = slugify(request.data.get("key") or name)
        if not key:
            return bad_request("The role name must contain letters or numbers.")
        if WorkspaceRole.objects.filter(workspace=workspace, key=key).exists():
            return bad_request(f"A role with the key '{key}' already exists.")
        ensure_roles(workspace.id)
        role = WorkspaceRole.objects.create(
            workspace=workspace,
            key=key,
            name=name,
            description=str(request.data.get("description") or "").strip()[:1000],
            base_role=base_role,
            permissions=permissions,
            sort_order=WorkspaceRole.objects.filter(workspace=workspace).count() * 1000 + 1000,
        )
        return Response(serialize_role(role), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, role_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not has_permission(request.user, ROLES_MANAGE, workspace_id=workspace.id):
            return Response({"error": "You cannot manage roles."}, status=status.HTTP_403_FORBIDDEN)
        role = get_object_or_404(WorkspaceRole, pk=role_id, workspace=workspace)
        if role.is_system and role.base_role == ADMIN:
            # Admin, Director and C-Suite hold every permission; only the ones held where ticked (explicit) change
            if set(request.data) - {"permissions"}:
                return bad_request("The Admin role always has every permission.")
            try:
                sent = clean_permissions(request.data.get("permissions", []), role.base_role, role.key)
            except ValueError as error:
                return bad_request(str(error))
            kept = [
                key for key in role.permissions or [] if not getattr(PERMISSION_REGISTRY.get(key), "explicit", False)
            ]
            role.permissions = sorted(set(kept) | {key for key in sent if PERMISSION_REGISTRY[key].explicit})
            role.save(update_fields=["permissions", "updated_at"])
            count = WorkspaceMember.objects.filter(workspace=workspace, custom_role=role, is_active=True).count()
            return Response(serialize_role(role, count), status=status.HTTP_200_OK)
        if not role.is_system:
            if "name" in request.data:
                name = str(request.data.get("name") or "").strip()
                if not name or len(name) > 100:
                    return bad_request("The role name is required and must be at most 100 characters.")
                role.name = name
            if "description" in request.data:
                role.description = str(request.data.get("description") or "").strip()[:1000]
        elif "name" in request.data or "base_role" in request.data:
            return bad_request("Built-in roles keep their name and base role; only their permissions can change.")
        could_see_all = PROJECTS_VIEW_ALL in role_permissions(role)
        if "permissions" in request.data:
            try:
                role.permissions = clean_permissions(request.data["permissions"], role.base_role, role.key)
            except ValueError as error:
                return bad_request(str(error))
        role.save()
        if could_see_all != (PROJECTS_VIEW_ALL in role_permissions(role)):
            # "See all projects" was ticked or unticked: the role's people gain or lose their access now
            sync_project_access(workspace.id, holders_of(role))
        # people whose role can no longer rate team leads stop directing teamspaces
        drop_ineligible_directors(workspace.id, request.user)
        count = WorkspaceMember.objects.filter(workspace=workspace, custom_role=role, is_active=True).count()
        return Response(serialize_role(role, count), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, role_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not has_permission(request.user, ROLES_MANAGE, workspace_id=workspace.id):
            return Response({"error": "You cannot manage roles."}, status=status.HTTP_403_FORBIDDEN)
        role = get_object_or_404(WorkspaceRole, pk=role_id, workspace=workspace)
        if role.key in BASE_ROLE_KEYS:
            return bad_request("Admin, Member and Guest can't be deleted.")
        with transaction.atomic():
            holder_ids = list(WorkspaceMember.objects.filter(custom_role=role).values_list("member_id", flat=True))
            # Members fall back to the built-in role for their base role
            WorkspaceMember.objects.filter(custom_role=role).update(custom_role=None)
            if role.key == DIRECTOR_ROLE_KEY:
                # without the role, the project access it gave goes too
                revoke_director_access(workspace.id, holder_ids)
            # Soft delete, so a deleted built-in role such as Director is not created again
            WorkspaceRole.objects.filter(pk=role.pk).update(deleted_at=timezone.now())
            # their access now follows their base role
            sync_project_access(workspace.id, holder_ids)
            drop_ineligible_directors(workspace.id, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceMemberRoleEndpoint(BaseAPIView):
    """Give a member a named role; their built-in role becomes the role's base role."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def put(self, request, slug, member_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not has_permission(request.user, ROLES_MANAGE, workspace_id=workspace.id):
            return Response({"error": "You cannot manage roles."}, status=status.HTTP_403_FORBIDDEN)
        member = get_object_or_404(
            WorkspaceMember, workspace=workspace, member_id=member_id, is_active=True, member__is_bot=False
        )
        if member.member_id == request.user.id:
            return bad_request("You cannot change your own role.")
        if member.member_id == workspace.owner_id:
            return bad_request("The workspace owner's role cannot be changed.")
        roles = ensure_roles(workspace.id)
        role = next((item for item in roles if str(item.id) == str(request.data.get("role_id"))), None)
        if role is None:
            return bad_request("Choose one of the workspace's roles.")
        requester_is_admin = WorkspaceMember.objects.filter(
            workspace=workspace, member=request.user, role=ADMIN, is_active=True
        ).exists()
        if (role.base_role == ADMIN or member.role == ADMIN) and not requester_is_admin:
            return bad_request("Only admins can grant or change admin-level roles.")

        was_director = is_director(workspace.id, member.member_id)
        with transaction.atomic():
            member.role = role.base_role
            # Plain built-in roles are expressed by the base role alone
            member.custom_role = None if role.key == BUILT_IN_KEY_BY_BASE.get(role.base_role) else role
            member.save(update_fields=["role", "custom_role", "updated_at"])
            if role.base_role == GUEST:
                # Same rule as the app's role change: guests can't hold other roles in projects
                ProjectMember.objects.filter(workspace=workspace, member_id=member.member_id).update(role=GUEST)
            # a new director reaches every project and leaves the teamspaces; a former one loses that access
            apply_access_change(workspace.id, member.member_id, was_director)
            sync_member_teamspaces(workspace.id, [member.member_id], request.user)
        return Response(
            {"member_id": str(member.member_id), "role_id": str(role.id), "base_role": member.role},
            status=status.HTTP_200_OK,
        )
