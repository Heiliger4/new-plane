"""
Automatic project access. Directors (workspace admins holding the built-in Director role) see and open every
project in the workspace without being added to each one, through project memberships marked `director_access`, and
they are never treated as project participants: those memberships are hidden from member lists and pickers, and
directors are in no project teamspace. Everyone else whose role has "See all projects" (Admin and C-Suite always,
other roles when ticked in Settings, Roles) gets the same kind of hidden membership in the projects they are not
already a member of, and stays a participant where they are.
"""

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import Project, ProjectMember, WorkspaceMember
from plane.db.models.project import ProjectNetwork
from plane.utils.permissions.registry import ADMIN, MEMBER

DIRECTOR_ROLE_KEY = "director"


def director_ids(workspace_id):
    """Ids (as strings) of the workspace's active directors."""
    return {
        str(member_id)
        for member_id in WorkspaceMember.objects.filter(
            workspace_id=workspace_id,
            is_active=True,
            role=ADMIN,
            custom_role__key=DIRECTOR_ROLE_KEY,
            member__is_bot=False,
        ).values_list("member_id", flat=True)
    }


def is_director(workspace_id, user_id):
    return str(user_id) in director_ids(workspace_id)


def grant_director_access(workspace_id, user_ids, project_ids=None):
    """
    Give directors an admin membership in every project of the workspace (or only `project_ids`), marked as
    director access. Memberships they already had become director access too: a director is no longer an ordinary
    participant. Their teamspace memberships and leads go with the teamspace sync that follows.
    """
    user_ids = [str(user_id) for user_id in user_ids]
    if not user_ids:
        return
    projects = Project.objects.filter(workspace_id=workspace_id)
    if project_ids is not None:
        projects = projects.filter(pk__in=project_ids)
    with transaction.atomic():
        for project in projects:
            existing = {
                str(member.member_id): member
                for member in ProjectMember.objects.filter(project=project, member_id__in=user_ids)
            }
            for user_id in user_ids:
                member = existing.get(user_id)
                if member is None:
                    ProjectMember.objects.create(
                        project=project,
                        workspace_id=workspace_id,
                        member_id=user_id,
                        role=ADMIN,
                        director_access=True,
                    )
                elif not (member.is_active and member.role == ADMIN and member.director_access):
                    member.is_active = True
                    member.role = ADMIN
                    member.director_access = True
                    member.save(update_fields=["is_active", "role", "director_access", "updated_at"])
    # imported here: the teamspace sync asks this module who the directors are
    from plane.utils.global_teams import sync_project_teamspaces

    sync_project_teamspaces(projects.values_list("id", flat=True))


def revoke_director_access(workspace_id, user_ids):
    """The Director role was taken away: the memberships it gave are removed (deactivated)."""
    user_ids = [str(user_id) for user_id in user_ids]
    if not user_ids:
        return
    ProjectMember.objects.filter(workspace_id=workspace_id, member_id__in=user_ids, director_access=True).update(
        is_active=False, director_access=False
    )


def grant_view_all_access(workspace_id, base_roles, project_ids=None):
    """
    People whose role has "See all projects" (other than directors): a membership marked `director_access` in every
    project (or only `project_ids`) they are not already a member of, at their workspace level (Admin or Member).
    Unlike directors, the projects they already work in are left as they are: they stay participants there.
    `base_roles` maps user id -> workspace base role.
    """
    base_roles = {str(user_id): role for user_id, role in base_roles.items()}
    if not base_roles:
        return
    projects = Project.objects.filter(workspace_id=workspace_id)
    if project_ids is not None:
        projects = projects.filter(pk__in=project_ids)
    project_list = list(projects.values_list("id", flat=True))
    existing = {
        (str(member.project_id), str(member.member_id)): member
        for member in ProjectMember.objects.filter(project_id__in=project_list, member_id__in=list(base_roles))
    }
    with transaction.atomic():
        for project_id in project_list:
            for user_id, base_role in base_roles.items():
                role = ADMIN if base_role == ADMIN else MEMBER
                member = existing.get((str(project_id), user_id))
                if member is None:
                    ProjectMember.objects.create(
                        project_id=project_id,
                        workspace_id=workspace_id,
                        member_id=user_id,
                        role=role,
                        director_access=True,
                    )
                elif not member.is_active:
                    member.is_active = True
                    member.role = role
                    member.director_access = True
                    member.save(update_fields=["is_active", "role", "director_access", "updated_at"])
                elif member.director_access and member.role != role:
                    # the automatic access follows their workspace level
                    member.role = role
                    member.save(update_fields=["role", "updated_at"])


def view_all_holder_ids(workspace_id):
    """Ids (as strings) of active members whose role has "See all projects"."""
    # imported here: the access module imports the models this one does
    from plane.utils.permissions.access import users_with_permission
    from plane.utils.permissions.registry import PROJECTS_VIEW_ALL

    return {str(user_id) for user_id in users_with_permission(workspace_id, PROJECTS_VIEW_ALL)}


def sync_project_access(workspace_id, user_ids=None, project_ids=None):
    """
    Bring people's automatic project access in line with their role: directors reach every project as directors,
    others whose role has "See all projects" get access to the projects they aren't in, and everyone else loses
    any automatic access they had. `user_ids` defaults to every member; with `project_ids` (e.g. a new project)
    only access to those projects is granted and nothing is revoked.
    """
    members = WorkspaceMember.objects.filter(workspace_id=workspace_id, is_active=True, member__is_bot=False)
    if user_ids is not None:
        user_ids = {str(user_id) for user_id in user_ids}
        members = members.filter(member_id__in=list(user_ids))
    base_roles = {str(member_id): role for member_id, role in members.values_list("member_id", "role")}
    targets = user_ids if user_ids is not None else set(base_roles)
    if not targets:
        return
    directors = director_ids(workspace_id)
    holders = view_all_holder_ids(workspace_id)
    grant_director_access(workspace_id, [user_id for user_id in targets if user_id in directors], project_ids)
    grant_view_all_access(
        workspace_id,
        {
            user_id: base_roles[user_id]
            for user_id in targets
            if user_id in holders and user_id not in directors and user_id in base_roles
        },
        project_ids,
    )
    if project_ids is None:
        revoke_director_access(workspace_id, [user_id for user_id in targets if user_id not in holders])
    # last, so a revoke above never takes away what a public project gives everyone
    grant_public_project_access(
        workspace_id, {user_id: role for user_id, role in base_roles.items() if user_id in targets}, project_ids
    )


def grant_public_project_access(workspace_id, base_roles, project_ids=None):
    """
    Public projects are open to the whole workspace without an invitation: every active non-guest member gets an
    ordinary (visible) membership in each public project (or only `project_ids`, when they are public), at their
    workspace level (Admin or Member). Guests still join only by invitation. Memberships people already have,
    including the hidden "See all projects" ones, are left as they are; inactive ones are switched back on.
    `base_roles` maps user id -> workspace base role.
    """
    base_roles = {str(user_id): role for user_id, role in base_roles.items() if role >= MEMBER}
    if not base_roles:
        return
    projects = Project.objects.filter(
        workspace_id=workspace_id, network=ProjectNetwork.PUBLIC.value, archived_at__isnull=True
    )
    if project_ids is not None:
        projects = projects.filter(pk__in=project_ids)
    project_list = list(projects.values_list("id", flat=True))
    if not project_list:
        return
    existing = {
        (str(member.project_id), str(member.member_id)): member
        for member in ProjectMember.objects.filter(project_id__in=project_list, member_id__in=list(base_roles))
    }
    changed = set()
    with transaction.atomic():
        for project_id in project_list:
            for user_id, base_role in base_roles.items():
                role = ADMIN if base_role == ADMIN else MEMBER
                member = existing.get((str(project_id), user_id))
                if member is None:
                    ProjectMember.objects.create(
                        project_id=project_id, workspace_id=workspace_id, member_id=user_id, role=role
                    )
                    changed.add(project_id)
                elif not member.is_active:
                    member.is_active = True
                    member.role = role
                    member.director_access = False
                    member.save(update_fields=["is_active", "role", "director_access", "updated_at"])
                    changed.add(project_id)
    if not changed:
        # nothing new: the teamspaces are left as they are (running this again changes nothing)
        return
    # imported here: the teamspace sync asks this module who the directors are
    from plane.utils.global_teams import sync_project_teamspaces

    sync_project_teamspaces(list(changed))


def apply_access_change(workspace_id, user_id, was_director):
    """
    Call after someone's workspace role changed. A former director first loses the access the role gave (including
    projects they worked in before, which it took over); then their access follows their new role.
    """
    if was_director and not is_director(workspace_id, user_id):
        revoke_director_access(workspace_id, [user_id])
    sync_project_access(workspace_id, [user_id])
