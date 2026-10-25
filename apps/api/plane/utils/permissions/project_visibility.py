"""
Which projects a person can see. Workspace admins see every project. Everyone else sees only the projects they are
an active member of: public projects are no longer listed (or joinable) for people who were not added or invited.
"""

# Django imports
from django.db.models import Q

# Module imports
from plane.utils.permissions.work_items import is_workspace_admin


def visible_projects_filter(user, workspace_slug):
    """A filter on Project querysets: everything for admins, otherwise the person's own active memberships."""
    if is_workspace_admin(user, workspace_slug=workspace_slug):
        return Q()
    return Q(
        project_projectmember__member=user,
        project_projectmember__is_active=True,
        project_projectmember__deleted_at__isnull=True,
    )


def visible_work_items_q(user):
    """
    A filter on Issue querysets: work items in the person's active projects, except that a guest of a project that
    doesn't show guests everything sees only what they created (the rule of the work item lists).
    """
    return Q(
        Q(project__project_projectmember__role__gt=5)
        | Q(project__project_projectmember__role=5, project__guest_view_all_features=True)
        | Q(project__project_projectmember__role=5, project__guest_view_all_features=False, created_by=user),
        project__project_projectmember__member=user,
        project__project_projectmember__is_active=True,
    )
