# Python imports
import json
import re
from urllib.parse import quote

# Django imports
from django.db import transaction
from django.http import HttpResponse

# Third party imports
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Module, QaSection, QaService, QaTestCase, QaTestResult, QaTestRun, User
from plane.qa.importer import ImportFileError, apply_import, parse_workbook
from plane.qa.config import result_scheme
from plane.qa.runs import run_summary
from plane.qa.workbook import build_export, build_template, export_rows
from plane.utils.exception_logger import log_exception

from .. import BaseAPIView
from .helpers import (
    QaTabAccessMixin,
    active_member_ids,
    get_qa_project,
    get_run,
    get_tracker,
    module_from_params,
    require_test_cases,
)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def xlsx_response(content, filename):
    """The workbook as a download; the file name is kept to letters, digits, spaces, dots and dashes."""
    safe = re.sub(r"[^A-Za-z0-9 ._-]+", "", filename).strip() or "test-cases.xlsx"
    response = HttpResponse(content, content_type=XLSX)
    response["Content-Disposition"] = f"attachment; filename=\"{safe}\"; filename*=UTF-8''{quote(safe)}"
    response["Cache-Control"] = "no-store"
    return response


def _uploaded_file(request):
    file = request.FILES.get("file")
    if file is None:
        return None, Response({"error": "Choose an Excel file (.xlsx)."}, status=status.HTTP_400_BAD_REQUEST)
    if not file.name.lower().endswith((".xlsx", ".xlsm")):
        return None, Response({"error": "Only .xlsx files can be imported."}, status=status.HTTP_400_BAD_REQUEST)
    return file, None


def _parse(file, scheme):
    try:
        return parse_workbook(file, scheme), None
    except ImportFileError as e:
        return None, Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        log_exception(e)
        return None, Response(
            {"error": "The file could not be read as a test case workbook."}, status=status.HTTP_400_BAD_REQUEST
        )


class QaImportPreviewEndpoint(QaTabAccessMixin, BaseAPIView):
    """Read a workbook and report what an import would bring in. Nothing is saved."""

    qa_edit_tab = "cases"

    parser_classes = (MultiPartParser, FormParser)

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = get_tracker(project, request)
        require_test_cases(tracker)
        file, error = _uploaded_file(request)
        if error:
            return error
        parsed, error = _parse(file, result_scheme(tracker))
        if error:
            return error
        return Response(parsed.as_preview())


class QaImportEndpoint(QaTabAccessMixin, BaseAPIView):
    """
    Import a workbook. Send the file again with "options" (JSON):
    {"module_id": the project module the workbook becomes (a workbook is one module),
     "tabs": [...] or null, "names": {tab: service name}, "qa_users": {QA name: user id}, "run_name": "" or a name}
    """

    qa_edit_tab = "cases"

    parser_classes = (MultiPartParser, FormParser)

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        file, error = _uploaded_file(request)
        if error:
            return error
        try:
            options = json.loads(request.data.get("options") or "{}")
            if not isinstance(options, dict):
                raise ValueError
        except ValueError:
            return Response({"error": "The import options are not valid."}, status=status.HTTP_400_BAD_REQUEST)

        tabs = options.get("tabs")
        names = options.get("names") or {}
        qa_users = options.get("qa_users") or {}
        run_name = " ".join(str(options.get("run_name") or "").split())[:255]
        if (
            tabs is not None
            and not isinstance(tabs, list)
            or not isinstance(names, dict)
            or not isinstance(qa_users, dict)
        ):
            return Response({"error": "The import options are not valid."}, status=status.HTTP_400_BAD_REQUEST)
        qa_users = {str(k): str(v) for k, v in qa_users.items() if v}
        if set(qa_users.values()) - active_member_ids(project.id, qa_users.values()):
            return Response({"error": "Each QA must be a member of the project."}, status=status.HTTP_400_BAD_REQUEST)
        module = (
            Module.objects.filter(project=project, pk=str(options["module_id"])).first()
            if options.get("module_id")
            else None
        )
        if module is None:
            return Response(
                {"error": "Choose the module to import into. Modules are created in the project's Modules tab."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        tracker = get_tracker(project, request)
        require_test_cases(tracker)
        if run_name and QaTestRun.objects.filter(module=module, tracker=tracker, name__iexact=run_name).exists():
            return Response(
                {"error": f'A test run named "{run_name}" already exists in {module.name}. Choose another name.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        parsed, error = _parse(file, result_scheme(tracker))
        if error:
            return error
        with transaction.atomic():
            stats = apply_import(
                project,
                request.user,
                parsed,
                module=module,
                tracker=tracker,
                include_tabs=set(str(t) for t in tabs) if tabs is not None else None,
                names={str(k): str(v) for k, v in names.items()},
                qa_users=qa_users,
                run_name=run_name,
            )
        stats["module_id"] = str(module.id)
        return Response(stats, status=status.HTTP_201_CREATED)


class QaImportTemplateEndpoint(BaseAPIView):
    """The empty test case workbook to fill in, in the layout the import reads."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = get_tracker(project, request)
        require_test_cases(tracker)
        return xlsx_response(build_template(result_scheme(tracker)), "Test cases template.xlsx")


class QaExportEndpoint(BaseAPIView):
    """
    One module's test cases as a workbook (?module=), one tab per service. ?run=<id> adds that run's results,
    remarks and QA, and its Overall_Tracker and Test Report tabs. The file can be edited and imported again.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        run_id = request.query_params.get("run")
        run = get_run(project, run_id) if run_id else None
        module = run.module if run else module_from_params(project, request)
        tracker = run.tracker if run else get_tracker(project, request)
        require_test_cases(tracker)
        scheme = result_scheme(tracker)
        results = {}
        qa_names = {}
        if run is not None:
            results = {r.case_id: r for r in QaTestResult.objects.filter(run=run)}
            qa_ids = {r.assigned_qa_id for r in results.values() if r.assigned_qa_id}
            qa_names = {
                u.id: (u.display_name or u.first_name or u.email)
                for u in User.objects.filter(id__in=qa_ids).only("id", "display_name", "first_name", "email")
            }
        cases_by_service = {}
        for case in QaTestCase.objects.filter(service__module=module, service__tracker=tracker).order_by(
            "sort_order", "number"
        ):
            cases_by_service.setdefault(case.service_id, []).append(case)
        sections = {s.id: s.name for s in QaSection.objects.filter(service__module=module, service__tracker=tracker)}
        services = [
            (service.name, export_rows(cases_by_service.get(service.id, []), sections, results, qa_names, scheme))
            for service in QaService.objects.filter(module=module, tracker=tracker).order_by("sort_order", "created_at")
        ]
        report = None
        if run is not None:
            summary = run_summary(run, scheme)
            report = {
                "title": f"{project.name} {module.name} · {run.name}",
                "summary": summary,
                "remarks": {str(s.id): s.remark for s in QaService.objects.filter(module=module)},
                "qa_names": {str(k): v for k, v in qa_names.items()},
            }
        name = f"{project.name} - {module.name} - {run.name if run else 'Test cases'}.xlsx"
        return xlsx_response(build_export(services, report, scheme), name)
