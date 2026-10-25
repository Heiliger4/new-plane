"""
The workspace timezone is the one timezone setting: admins change it in the workspace settings, and everything else
follows it. Projects and the people in the workspace take it over (their own timezone fields are read-only), and the
server works in it for that workspace: each workspace API request, and the KPI calculations, run with it as Django's
current timezone, so "today", month boundaries and day lookups on stored times (e.g. completed_at__date) fall on the
workspace's calendar rather than UTC's.
"""

# Python imports
from contextlib import contextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.utils import timezone

DEFAULT_TIMEZONE = "Africa/Addis_Ababa"


def zone(name):
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def workspace_zone(workspace_id=None, workspace_slug=None):
    from plane.db.models import Workspace

    lookup = {"id": workspace_id} if workspace_id else {"slug": workspace_slug}
    return zone(Workspace.objects.filter(**lookup).values_list("timezone", flat=True).first())


@contextmanager
def in_workspace_timezone(workspace_id=None, workspace_slug=None):
    """Work in the workspace's timezone for the duration of the block."""
    with timezone.override(workspace_zone(workspace_id=workspace_id, workspace_slug=workspace_slug)):
        yield


def apply_workspace_timezone(workspace):
    """Bring the workspace's projects and its active members in line with its timezone. Returns (projects, people)."""
    from plane.db.models import Project, User

    tz = workspace.timezone
    projects = Project.all_objects.filter(workspace_id=workspace.id).exclude(timezone=tz).update(timezone=tz)
    people = (
        User.objects.filter(member_workspace__workspace_id=workspace.id, member_workspace__is_active=True)
        .exclude(user_timezone=tz)
        .update(user_timezone=tz)
    )
    return projects, people
