# Python imports
import re

# Django imports
from django.utils import timezone

# Module imports
from plane.utils.workspace_timezone import workspace_zone

# Routes that belong to one workspace: the app API, the public API and the person's own view of a workspace
_WORKSPACE_PATH = re.compile(r"^/api/(?:v1/|users/me/)?workspaces/([^/]+)/")


class WorkspaceTimezoneMiddleware:
    """
    Requests to a workspace's routes run in that workspace's timezone (plane.utils.workspace_timezone), so dates the
    server works out for it ("today", this month, the day something was completed) follow the workspace setting.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        match = _WORKSPACE_PATH.match(request.path)
        if not match or match.group(1) in ("file-assets",):
            return self.get_response(request)
        timezone.activate(workspace_zone(workspace_slug=match.group(1)))
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
