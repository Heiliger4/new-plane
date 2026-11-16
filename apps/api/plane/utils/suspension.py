"""Someone suspended from every workspace they were in."""

from plane.db.models import WorkspaceMember


def suspended_workspace_names(user):
    """
    The workspaces that suspended this person, when they're in no workspace any more: they see a page that says so
    instead of the one for creating a workspace. Empty while they're still active in any workspace.
    """
    memberships = WorkspaceMember.objects.filter(member_id=user.id)
    if memberships.filter(is_active=True).exists():
        return []
    suspended = memberships.filter(is_active=False).order_by("workspace__name")
    return list(suspended.values_list("workspace__name", flat=True))
