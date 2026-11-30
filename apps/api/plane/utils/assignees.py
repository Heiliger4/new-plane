"""
Who can be assigned a work item: anyone active in the workspace who isn't a guest, management included (admins, the
C-Suite, directors and other named roles), not only the project's members. Someone assigned in a project they have
no membership in becomes a member of it, so they can open the work item they were given; people who already reach
every project through their role (a hidden membership) keep it as it is.
"""

# Module imports
from plane.db.models import Project, ProjectMember, WorkspaceMember

MEMBER = 15


def assignable_ids(project_id, user_ids):
    """The ids among `user_ids` that can be assigned in the project (as given), each made a project member if needed."""
    # ids, or users (the serializers' fields turn ids into users)
    user_ids = [str(getattr(user_id, "pk", user_id)) for user_id in user_ids or [] if user_id]
    wanted = set(user_ids)
    if not wanted:
        return []
    project = Project.objects.filter(pk=project_id).only("id", "workspace_id").first()
    if project is None:
        return []
    allowed = {
        str(member_id)
        for member_id in WorkspaceMember.objects.filter(
            workspace_id=project.workspace_id,
            member_id__in=wanted,
            is_active=True,
            role__gte=MEMBER,
            member__is_bot=False,
        ).values_list("member_id", flat=True)
    }
    _ensure_members(project, allowed)
    # in the order given
    return [user_id for user_id in dict.fromkeys(user_ids) if user_id in allowed]


def _ensure_members(project, user_ids):
    """Adds the people with no active membership in the project as members (a hidden membership counts as one)."""
    if not user_ids:
        return
    memberships = {}
    for row in ProjectMember.all_objects.filter(project_id=project.id, member_id__in=user_ids):
        current = memberships.get(str(row.member_id))
        # a live membership wins over a deleted one
        if current is None or (current.deleted_at is not None and row.deleted_at is None):
            memberships[str(row.member_id)] = row
    for user_id in user_ids:
        row = memberships.get(user_id)
        if row is None:
            ProjectMember.objects.create(
                project_id=project.id, workspace_id=project.workspace_id, member_id=user_id, role=MEMBER
            )
        elif row.deleted_at is not None or not row.is_active:
            row.deleted_at = None
            row.is_active = True
            row.role = max(row.role, MEMBER)
            row.save(update_fields=["deleted_at", "is_active", "role", "updated_at"])
