"""
The defect workflow of a tracker: which teamspaces may move an issue to each status, and which may change an issue
while it is at a status. A status lists teamspace ids in set_team_ids and edit_team_ids; an empty list is everyone in
the project. A teamspace's own status lists just that teamspace in set_team_ids.
Admins of the project or the workspace may always do everything.
"""

# Python imports
import uuid

# Third party imports
from rest_framework.exceptions import PermissionDenied

# Module imports
from plane.db.models import GlobalTeam

from .access import is_admin, user_team_ids


def setters(status):
    """The teamspace ids that may move an issue to the status (empty: everyone)."""
    return set(status.set_team_ids or [])


def editors(status):
    return set(status.edit_team_ids or [])


class Workflow:
    """What one person may do with issues in one project."""

    def __init__(self, project, user):
        self.admin = is_admin(project, user)
        self.teams = set() if self.admin else user_team_ids(project.workspace_id, user)

    def can_set(self, status):
        allowed = setters(status)
        return self.admin or not allowed or bool(self.teams & allowed)

    def can_change(self, status):
        if status is None:
            return True
        allowed = editors(status)
        return self.admin or not allowed or bool(self.teams & allowed)

    def allowed_status_ids(self, statuses, current):
        """The statuses the person may move an issue to (none when they may not change it where it is)."""
        if not self.can_change(current):
            return []
        return [str(s.id) for s in statuses if s.id == getattr(current, "id", None) or self.can_set(s)]


def _names(team_ids):
    names = list(GlobalTeam.objects.filter(pk__in=list(team_ids)).values_list("name", flat=True))
    return ", ".join(sorted(names)) or "other teamspaces"


def require_change(workflow, status):
    if not workflow.can_change(status):
        raise PermissionDenied(f"Only {_names(editors(status))} can change an issue that is {status.name}.")


def require_set(workflow, status):
    if not workflow.can_set(status):
        raise PermissionDenied(f"Only {_names(setters(status))} can move an issue to {status.name}.")


def clean_team_ids(value, workspace_id, field):
    """A list of the workspace's teamspace ids, or a ValueError naming the field."""
    if not isinstance(value, list):
        raise ValueError(f"Send {field} as a list of teamspaces.")
    wanted = {str(v) for v in value}
    valid = [v for v in wanted if _uuid(v)]
    found = {
        str(t) for t in GlobalTeam.objects.filter(workspace_id=workspace_id, pk__in=valid).values_list("id", flat=True)
    }
    if found != wanted:
        raise ValueError(f"Choose teamspaces of this workspace for {field}.")
    return sorted(found)


def _uuid(value):
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True
