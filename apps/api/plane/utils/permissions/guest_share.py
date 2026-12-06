"""What a project guest may see: the work items they created and the ones shared with them."""

# Django imports
from django.db.models import Q

# Module imports
from plane.db.models import ProjectMember, WorkItemGuestShare
from plane.db.models.project import ROLE


def shared_issue_ids(user):
    return WorkItemGuestShare.objects.filter(guest=user, deleted_at__isnull=True).values("issue_id")


def guest_visible_q(user, prefix=""):
    """Work items a guest may see; prefix points at the work item from another model, e.g. "issue__"."""
    return Q(**{f"{prefix}created_by": user}) | Q(**{f"{prefix}id__in": shared_issue_ids(user)})


def is_limited_guest(user, project):
    """A guest of the project who sees only their own and shared work items."""
    if project.guest_view_all_features:
        return False
    return ProjectMember.objects.filter(
        project_id=project.id, member=user, role=ROLE.GUEST.value, is_active=True
    ).exists()


def guest_can_see(user, issue):
    return issue.created_by_id == user.id or WorkItemGuestShare.objects.filter(issue=issue, guest=user).exists()
