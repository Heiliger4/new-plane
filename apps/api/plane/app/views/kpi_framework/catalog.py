# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import KPICustomTemplate, KPITemplateVersion, ProjectTeam
from plane.utils.kpi_framework.catalog import custom_template
from plane.utils.kpi_framework.templates import get_template
from plane.utils.kpi_framework.versions import ensure_versions, slugify

from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import KPI_MANAGE_TEMPLATES

from .. import BaseAPIView
from ..performance.helpers import get_workspace
from .workspace import serialize_template


def clean_text(data, field, label, max_length, required=False):
    value = str(data.get(field) or "").strip()
    if required and not value:
        return None, f"{label} is required."
    if len(value) > max_length:
        return None, f"{label} must be at most {max_length} characters."
    return value, None


def bad_request(message):
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


class KPICustomTemplateEndpoint(BaseAPIView):
    """KPI templates a workspace creates from the UI, starting from one of the registered templates."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def post(self, request, slug):
        workspace = get_workspace(slug)
        name, error = clean_text(request.data, "name", "The template name", 255, required=True)
        if error:
            return bad_request(error)
        description, error = clean_text(request.data, "description", "The description", 1000)
        if error:
            return bad_request(error)
        base = get_template(request.data.get("base_template_key") or "")
        if base is None or not base.is_configured:
            return bad_request("Choose a configured template to start from.")
        key = slugify(request.data.get("key") or name)
        if not key:
            return bad_request("The template key must contain letters or numbers.")
        if get_template(key) or KPICustomTemplate.objects.filter(workspace=workspace, key=key).exists():
            return bad_request(f"A KPI template with the key '{key}' already exists.")

        with transaction.atomic():
            row = KPICustomTemplate.objects.create(
                workspace=workspace, key=key, name=name, description=description, base_template_key=base.key
            )
            created = custom_template(row)
            ensure_versions(workspace.id, created)
        return Response(serialize_template(workspace.id, created, {}), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def patch(self, request, slug, template_key):
        workspace = get_workspace(slug)
        row = get_object_or_404(KPICustomTemplate, workspace=workspace, key=template_key)
        if "name" in request.data:
            name, error = clean_text(request.data, "name", "The template name", 255, required=True)
            if error:
                return bad_request(error)
            row.name = name
        if "description" in request.data:
            description, error = clean_text(request.data, "description", "The description", 1000)
            if error:
                return bad_request(error)
            row.description = description
        row.save()
        return Response(serialize_template(workspace.id, custom_template(row), {}), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    @require_feature_permission(KPI_MANAGE_TEMPLATES)
    def delete(self, request, slug, template_key):
        workspace = get_workspace(slug)
        if get_template(template_key):
            return bad_request("Built-in KPI templates cannot be deleted.")
        row = get_object_or_404(KPICustomTemplate, workspace=workspace, key=template_key)
        in_use = ProjectTeam.objects.filter(workspace=workspace, kpi_template_key=template_key).count()
        if in_use:
            return bad_request(f"{in_use} teamspace(s) use this template. Pick another template for them first.")
        with transaction.atomic():
            KPITemplateVersion.objects.filter(workspace=workspace, template_key=template_key).delete(soft=False)
            row.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
