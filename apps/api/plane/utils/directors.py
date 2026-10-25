"""
Directors: workspace admins holding the built-in Director role. They see and open every project in the workspace
without being added to each one, through project memberships marked `director_access`, and they are never treated
as project participants: those memberships are hidden from member lists and pickers, and directors are in no
project teamspace.
"""

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import Project, ProjectMember, WorkspaceMember
from plane.utils.permissions.registry import ADMIN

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


def apply_director_change(workspace_id, user_id, was_director):
    """Call after someone's workspace role changed: grants or revokes director access when it flipped."""
    now_director = is_director(workspace_id, user_id)
    if now_director and not was_director:
        grant_director_access(workspace_id, [user_id])
    elif was_director and not now_director:
        revoke_director_access(workspace_id, [user_id])
