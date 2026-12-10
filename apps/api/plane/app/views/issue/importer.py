# Python imports
import json
import re
from urllib.parse import quote

# Django imports
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import Project
from plane.utils.exception_logger import log_exception
from plane.utils.host import base_host
from plane.utils.work_item_import import (
    Context,
    ImportFileError,
    apply_rows,
    build_template,
    preview,
    read_sheet,
    template_rows,
)

from .. import BaseAPIView

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _project(slug, project_id):
    return Project.objects.filter(pk=project_id, workspace__slug=slug).first()


def _sheet(request):
    file = request.FILES.get("file")
    if file is None:
        return None, Response({"error": "Choose an Excel (.xlsx) or CSV file."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        return read_sheet(file), None
    except ImportFileError as e:
        return None, Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        log_exception(e)
        return None, Response(
            {"error": "The file could not be read as a work item sheet."}, status=status.HTTP_400_BAD_REQUEST
        )


class WorkItemImportTemplateEndpoint(BaseAPIView):
    """The sheet to fill in. ?items=1 fills it with the project's work items, to edit and import again."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        with_items = request.query_params.get("items") in ("1", "true")
        content = build_template(project, template_rows(project) if with_items else ())
        name = f"{project.identifier} work items.xlsx" if with_items else f"{project.identifier} import template.xlsx"
        safe = re.sub(r"[^A-Za-z0-9 ._-]+", "", name).strip() or "work-items.xlsx"
        response = HttpResponse(content, content_type=XLSX)
        response["Content-Disposition"] = f"attachment; filename=\"{safe}\"; filename*=UTF-8''{quote(safe)}"
        response["Cache-Control"] = "no-store"
        return response


class WorkItemImportPreviewEndpoint(BaseAPIView):
    """What importing the file would do, row by row. Nothing is saved."""

    parser_classes = (MultiPartParser, FormParser)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        sheet, error = _sheet(request)
        if error:
            return error
        return Response(preview(Context(project, request.user, slug), sheet))


class WorkItemImportEndpoint(BaseAPIView):
    """
    Import the file: rows without an ID become new work items in the Backlog; rows with an ID update those work items.
    Rows with problems are left out (the preview lists them).
    """

    parser_classes = (MultiPartParser, FormParser)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = _project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        sheet, error = _sheet(request)
        if error:
            return error
        actor_id = str(request.user.id)
        origin = base_host(request=request, is_app=True)

        def on_created(issue, data):
            issue_activity.delay(
                type="issue.activity.created",
                requested_data=json.dumps(data, cls=DjangoJSONEncoder),
                actor_id=actor_id,
                issue_id=str(issue.id),
                project_id=str(project.id),
                current_instance=None,
                epoch=int(timezone.now().timestamp()),
                notification=True,
                origin=origin,
            )

        def on_updated(issue, data, current):
            issue_activity.delay(
                type="issue.activity.updated",
                requested_data=json.dumps(data, cls=DjangoJSONEncoder),
                actor_id=actor_id,
                issue_id=str(issue.id),
                project_id=str(project.id),
                current_instance=json.dumps(current, cls=DjangoJSONEncoder),
                epoch=int(timezone.now().timestamp()),
                notification=True,
                origin=origin,
            )

        result = apply_rows(Context(project, request.user, slug), sheet, on_created=on_created, on_updated=on_updated)
        if not result["created"] and not result["updated"] and (result["skipped"] or result["failed"]):
            return Response(
                {**result, "error": "Nothing was imported: every row has a problem. Check the file and try again."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(result, status=status.HTTP_201_CREATED)
