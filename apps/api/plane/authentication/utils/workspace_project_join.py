# Django imports

# Module imports
from plane.utils.global_teams import place_in_global_team, sync_project_teamspaces
from plane.db.models import (
    ProjectMember,
    ProjectMemberInvite,
    WorkspaceMember,
    WorkspaceMemberInvite,
)
from plane.utils.cache import invalidate_cache_directly


def process_workspace_project_invitations(user):
    """This function takes in User and adds him to all workspace and projects that the user has accepted invited of"""

    # Check if user has any accepted invites for workspace and add them to workspace
    workspace_member_invites = WorkspaceMemberInvite.objects.filter(email=user.email, accepted=True)

    WorkspaceMember.objects.bulk_create(
        [
            WorkspaceMember(
                workspace_id=workspace_member_invite.workspace_id,
                member=user,
                role=workspace_member_invite.role,
            )
            for workspace_member_invite in workspace_member_invites
        ],
        ignore_conflicts=True,
    )

    for workspace_member_invite in workspace_member_invites:
        place_in_global_team(workspace_member_invite.workspace_id, [user.id], workspace_member_invite.global_team_id)
        invalidate_cache_directly(
            path=f"/api/workspaces/{str(workspace_member_invite.workspace.slug)}/members/",
            url_params=False,
            user=False,
            multiple=True,
        )

    # Accepted project invites add people to projects of workspaces they are already in; a project invitation
    # never creates a workspace membership (people are added to the workspace in Settings, Members)
    project_member_invites = ProjectMemberInvite.objects.filter(email=user.email, accepted=True)
    member_workspace_ids = set(
        WorkspaceMember.objects.filter(member=user, is_active=True).values_list("workspace_id", flat=True)
    )
    joinable = [invite for invite in project_member_invites if invite.workspace_id in member_workspace_ids]
    ProjectMember.objects.bulk_create(
        [
            ProjectMember(
                workspace_id=project_member_invite.workspace_id,
                project_id=project_member_invite.project_id,
                role=(project_member_invite.role if project_member_invite.role in [5, 15] else 15),
                member=user,
                created_by_id=project_member_invite.created_by_id,
            )
            for project_member_invite in joinable
        ],
        ignore_conflicts=True,
    )
    sync_project_teamspaces([invite.project_id for invite in joinable])

    # Delete all the invites
    workspace_member_invites.delete()
    project_member_invites.delete()
