# Python imports
from datetime import date

# Django imports
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework.exceptions import PermissionDenied, ValidationError

# Module imports
from plane.db.models import Project, ProjectMember, Workspace, WorkspacePerformanceSetting
from plane.utils.permissions.access import has_permission
from plane.utils.permissions.registry import PERFORMANCE_MANAGE_SPOTLIGHT
from plane.utils.performance.access import (
    is_any_lead_or_admin,
    is_project_lead_or_admin,
    is_workspace_admin,
    is_workspace_member,
)


def get_workspace(slug):
    return get_object_or_404(Workspace, slug=slug)


def require_workspace_member(user, slug):
    if not is_workspace_member(user, slug):
        raise PermissionDenied("You are not a member of this workspace.")


def require_workspace_admin(user, slug):
    if not is_workspace_admin(user, slug):
        raise PermissionDenied("Only workspace admins can change performance settings.")


def require_spotlight_manager(user, slug):
    if not has_permission(user, PERFORMANCE_MANAGE_SPOTLIGHT, workspace_slug=slug):
        raise PermissionDenied("Your role doesn't allow changing the Employee of the Month settings.")


def require_any_lead_or_admin(user, slug):
    if not is_any_lead_or_admin(user, slug):
        raise PermissionDenied("Only leads and admins can see this.")


def get_project_for_member(user, slug, project_id):
    """The project, if the user is an active member of it (or a workspace admin)."""
    project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
    if is_workspace_admin(user, slug):
        return project
    if not ProjectMember.objects.filter(project_id=project_id, member=user, is_active=True).exists():
        raise PermissionDenied("You are not a member of this project.")
    return project


def require_project_lead_or_admin(user, slug, project_id):
    if not is_project_lead_or_admin(user, slug, project_id):
        raise PermissionDenied("Only project leads, team leads and admins can do this.")


def get_or_create_settings(workspace):
    setting, _ = WorkspacePerformanceSetting.objects.get_or_create(workspace=workspace)
    return setting


def parse_month(value):
    """`YYYY-MM` to the first day of that month; defaults to the current month."""
    if not value:
        return timezone.localdate().replace(day=1)
    try:
        year, month = (int(part) for part in str(value).split("-")[:2])
        return date(year, month, 1)
    except (TypeError, ValueError):
        raise ValidationError({"month": "Use the YYYY-MM format."})
