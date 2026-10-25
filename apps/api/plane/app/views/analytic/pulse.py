# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import ANALYTICS_VIEW
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Workspace
from plane.utils.analytics_pulse import workspace_pulse
from plane.utils.executive_dashboard import visible_project_ids

from ..base import BaseAPIView


class WorkspacePulseEndpoint(BaseAPIView):
    """Activity calendar, streaks, open work by priority and top finishers across the viewer's projects."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(ANALYTICS_VIEW)
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        project_ids = [str(pid) for pid in visible_project_ids(request.user, workspace)]
        requested = [pid for pid in (request.GET.get("project_ids") or "").split(",") if pid]
        if requested:
            # only narrow down, never widen
            project_ids = [pid for pid in project_ids if pid in requested]
        return Response(workspace_pulse(project_ids), status=status.HTTP_200_OK)
