"""Resolving a member's workspace role and its feature permissions."""

# Django imports
from django.db import IntegrityError, transaction

# Module imports
from plane.db.models import WorkspaceMember, WorkspaceRole

from .registry import ADMIN, BUILT_IN_KEY_BY_BASE, BUILT_IN_ROLES, PERMISSION_REGISTRY


def ordered(roles):
    """Admin, Member and Guest first, then every other role (Director, custom roles) in creation order."""
    base_order = {key: index for index, key in enumerate(("admin", "member", "guest"))}
    return sorted(roles, key=lambda role: (base_order.get(role.key, len(base_order)), role.created_at))


def ensure_roles(workspace_id):
    """
    The workspace's roles, creating the built-in ones the first time. A built-in role that was deleted
    (Director can be) stays deleted.
    """
    existing_keys = set(WorkspaceRole.all_objects.filter(workspace_id=workspace_id).values_list("key", flat=True))
    missing = [role for role in BUILT_IN_ROLES if role.key not in existing_keys]
    if missing:
        try:
            with transaction.atomic():
                WorkspaceRole.objects.bulk_create(
                    [
                        WorkspaceRole(
                            workspace_id=workspace_id,
                            key=role.key,
                            name=role.name,
                            description=role.description,
                            base_role=role.base_role,
                            permissions=list(role.permissions),
                            is_system=True,
                            sort_order=index * 1000,
                        )
                        for index, role in enumerate(BUILT_IN_ROLES)
                        if role in missing
                    ]
                )
        except IntegrityError:
            # Created concurrently by another request
            pass
    return ordered(WorkspaceRole.objects.filter(workspace_id=workspace_id))


def effective_role(member, roles_by_key=None):
    """The member's named role: their custom role, or the built-in role for their base role."""
    if member.custom_role_id and member.custom_role and member.custom_role.base_role == member.role:
        return member.custom_role
    roles_by_key = roles_by_key or {role.key: role for role in ensure_roles(member.workspace_id)}
    return roles_by_key.get(BUILT_IN_KEY_BY_BASE.get(member.role, "guest"))


def role_permissions(role):
    """
    Permission keys a role grants. Built-in admin-based roles hold every registered permission, except ones reserved
    for another built-in role (only the C-Suite role holds the AI assistant); roles made in the workspace hold what
    is ticked.
    """
    if role is None:
        return set()
    # permissions reserved for one built-in role (e.g. the C-Suite's assistant) never reach anyone else
    allowed = {
        key
        for key, permission in PERMISSION_REGISTRY.items()
        if permission.exclusive_to is None or permission.exclusive_to == role.key
    }
    if role.base_role == ADMIN and not role.is_system:
        # a role made in the workspace holds what is ticked, whatever its base access
        return {key for key in role.permissions or [] if key in allowed}
    if role.base_role == ADMIN:
        # every permission, except the ones held only where they are ticked (explicit)
        ticked = {key for key in role.permissions or [] if key in allowed}
        automatic = {
            key
            for key in allowed
            if PERMISSION_REGISTRY[key].exclusive_to is None and not PERMISSION_REGISTRY[key].explicit
        }
        explicit = {key for key in ticked if PERMISSION_REGISTRY[key].explicit}
        if role.key == "admin":
            return automatic | explicit
        return automatic | ticked
    granted = {key for key in role.permissions or [] if key in allowed}
    if role.base_role < 15:
        granted = {key for key in granted if PERMISSION_REGISTRY[key].allow_guest}
    return granted


def super_admin_ids():
    """The instance's Super Admins (instance admins)."""
    from plane.license.models import Instance, InstanceAdmin

    instance = Instance.objects.first()
    if instance is None:
        return set()
    return set(InstanceAdmin.objects.filter(instance=instance, role__gte=15).values_list("user_id", flat=True))


def member_permissions(user, workspace_slug=None, workspace_id=None):
    lookup = {"workspace__slug": workspace_slug} if workspace_slug else {"workspace_id": workspace_id}
    member = WorkspaceMember.objects.filter(member=user, is_active=True, **lookup).select_related("custom_role").first()
    if member is None:
        return set()
    # the Super Admin holds every permission in every workspace they belong to, whatever their role there
    if member.member_id in super_admin_ids():
        return set(PERMISSION_REGISTRY)
    return role_permissions(effective_role(member))


def has_permission(user, permission_key, workspace_slug=None, workspace_id=None):
    return permission_key in member_permissions(user, workspace_slug=workspace_slug, workspace_id=workspace_id)


def users_with_permission(workspace_id, permission_key):
    """Ids of active, non-bot workspace members whose role grants the permission."""
    roles_by_key = {role.key: role for role in ensure_roles(workspace_id)}
    members = WorkspaceMember.objects.filter(
        workspace_id=workspace_id, is_active=True, member__is_bot=False
    ).select_related("custom_role")
    super_admins = super_admin_ids()
    return {
        member.member_id
        for member in members
        if member.member_id in super_admins or permission_key in role_permissions(effective_role(member, roles_by_key))
    }
