# Python imports
from datetime import date

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import EstimateScalePoints
from plane.utils.estimate_scale import (
    clean_points,
    clean_scale,
    get_scale,
    serialize_scale,
    sync_workspace,
)
from plane.utils.performance.access import is_workspace_admin, lead_project_ids

from ..base import BaseAPIView
from ..performance.helpers import get_workspace


def bad_request(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def scale_response(request, slug, workspace):
    data = serialize_scale(get_scale(workspace.id))
    is_admin = is_workspace_admin(request.user, slug)
    data["is_admin"] = is_admin
    # Who may set work item estimates: workspace admins everywhere, leads and project admins in their projects
    data["can_estimate_all"] = is_admin
    data["can_estimate_project_ids"] = [] if is_admin else lead_project_ids(request.user, slug)
    return data


class WorkspaceEstimateScaleEndpoint(BaseAPIView):
    """The workspace's estimate scale. Everyone can read it; only workspace admins change it."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        return Response(scale_response(request, slug, workspace), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def put(self, request, slug):
        workspace = get_workspace(slug)
        try:
            scale_type, template, levels = clean_scale(request.data if isinstance(request.data, dict) else {})
        except ValueError as error:
            return bad_request(str(error))
        with transaction.atomic():
            scale = get_scale(workspace.id)
            scale.type = scale_type
            scale.template = template
            scale.levels = levels
            scale.save(update_fields=["type", "template", "levels", "updated_at"])
            sync_workspace(workspace.id, scale)
        return Response(scale_response(request, slug, workspace), status=status.HTTP_200_OK)


class EstimateScalePointsEndpoint(BaseAPIView):
    """Workspace admins set the KPI points of each level, from a date on (today or later)."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            effective_from = date.fromisoformat(str(data.get("effective_from") or ""))
        except ValueError:
            return bad_request("Choose the date the new points apply from.")
        if effective_from < timezone.localdate():
            return bad_request("New points can't apply to the past: choose today or a later date.")
        try:
            points = clean_points(data.get("points"))
        except ValueError as error:
            return bad_request(str(error))
        with transaction.atomic():
            get_scale(workspace.id)
            row = EstimateScalePoints.objects.filter(workspace=workspace, effective_from=effective_from).first()
            if row is None:
                EstimateScalePoints.objects.create(workspace=workspace, effective_from=effective_from, points=points)
            else:
                row.points = points
                row.save(update_fields=["points", "updated_at"])
        return Response(scale_response(request, slug, workspace), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug):
        """Cancel points that haven't started yet."""
        workspace = get_workspace(slug)
        try:
            effective_from = date.fromisoformat(str(request.query_params.get("effective_from") or ""))
        except ValueError:
            return bad_request("Choose which planned points to cancel.")
        if effective_from <= timezone.localdate():
            return bad_request("Only points that haven't started yet can be cancelled.")
        EstimateScalePoints.objects.filter(workspace=workspace, effective_from=effective_from).delete(soft=False)
        return Response(scale_response(request, slug, workspace), status=status.HTTP_200_OK)
