# Python imports
from uuid import UUID

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.qa import (
    QaJamEvidenceSerializer,
    QaResultUpdateSerializer,
    QaRunCreateSerializer,
    QaRunUpdateSerializer,
    QaSectionSerializer,
    QaServiceSerializer,
    QaSettingsSerializer,
    QaWorkspaceSettingsSerializer,
    QaTestCaseSerializer,
)
from plane.db.models import (
    QaRequest,
    QaBug,
    ProjectMember,
    QaEvidence,
    QaOption,
    QaSection,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTestRun,
)
from plane.qa.config import ensure_trackers, get_tracker_settings, options_by_key, result_scheme
from plane.qa.access import is_admin, tracker_access, user_team_ids
from plane.qa.results import BLOCKED, FAILED, NOT_RUN, PASSED
from plane.qa.runs import (
    add_case_to_open_runs,
    assign_service,
    case_list,
    create_run,
    qa_list,
    run_counts,
    run_summary,
    sync_service_cases,
)

from .. import BaseAPIView
from .helpers import (
    evidence_images,
    QaTabAccessMixin,
    active_member_ids,
    get_case,
    get_module,
    get_qa_project,
    get_qa_settings,
    get_run,
    get_service,
    get_tracker,
    project_trackers,
    require_test_cases,
    serialize_tracker,
    module_from_params,
    serialize_case,
    serialize_evidence,
    serialize_modules,
    serialize_result,
    serialize_runs,
    serialize_service,
    services_with_counts,
)

CLOSED_RUN_ERROR = "This test run is closed. Its results can no longer change."


class QaSettingsEndpoint(BaseAPIView):
    """
    The settings a project works with in a tracker (?tracker=): its own case ID prefix and trackers, and the tracker's
    rules (read-only here; they are changed in the workspace settings). Members read them; project admins change the
    prefix and choose the project's trackers ({"tracker_ids": [...]}).
    """

    def _data(self, project, tracker):
        return {
            **QaWorkspaceSettingsSerializer(get_tracker_settings(tracker)).data,
            **QaSettingsSerializer(get_qa_settings(project)).data,
            "tracker": serialize_tracker(tracker),
        }

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        return Response(self._data(project, get_tracker(project, request)))

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        settings = get_qa_settings(project)
        serializer = QaSettingsSerializer(settings, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(self._data(project, get_tracker(project, request)))


class QaProjectTrackerEndpoint(BaseAPIView):
    """
    The trackers of the workspace, each marked whether this project uses it. A tracker tied to teamspaces follows
    them: on wherever one is enabled. PUT {"tracker_ids": [...]} sets the project's other trackers (project admins);
    the project keeps at least one.
    """

    def _data(self, project, user):
        used = {t.id for t in project_trackers(project)}
        admin, teams = is_admin(project, user), user_team_ids(project.workspace_id, user)
        rows = []
        for t in ensure_trackers(project.workspace_id):
            row = serialize_tracker(t)
            rows.append(
                {
                    **row,
                    "enabled": t.id in used,
                    "by_teamspace": bool(row["team_ids"]),
                    # what this person may see and change in each of its tabs
                    "access": tracker_access(t, project, user, admin=admin, teams=teams),
                }
            )
        return rows

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        return Response(self._data(project, request.user))

    @allow_permission([ROLE.ADMIN])
    def put(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        ids = request.data.get("tracker_ids")
        if not isinstance(ids, list):
            return Response({"tracker_ids": ["Choose at least one tracker."]}, status=400)
        trackers = [t for t in ensure_trackers(project.workspace_id) if str(t.id) in {str(i) for i in ids}]
        if len(trackers) != len(set(map(str, ids))):
            return Response({"tracker_ids": ["Choose trackers of this workspace."]}, status=400)
        settings = get_qa_settings(project)
        before = list(settings.trackers.all())
        # a tracker tied to teamspaces is not turned on by hand
        settings.trackers.set([t for t in trackers if not t.teams.exists()])
        if not project_trackers(project):
            settings.trackers.set(before)
            return Response({"tracker_ids": ["Choose at least one tracker."]}, status=400)
        return Response(self._data(project, request.user))


class QaModuleEndpoint(BaseAPIView):
    """
    The modules QA works in: the project's own modules (created in the Modules tab, never here), with their
    service and case counts and current run.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        return Response(serialize_modules(project, get_tracker(project, request)))


class QaServiceEndpoint(QaTabAccessMixin, BaseAPIView):
    """The services of a module (?module=). ?run=<id> adds each service's counts in that run."""

    qa_edit_tab = "cases"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        run_id = request.query_params.get("run")
        run = get_run(project, run_id) if run_id else None
        tracker = run.tracker if run else get_tracker(project, request)
        require_test_cases(tracker)
        module = run.module if run else module_from_params(project, request)
        return Response(services_with_counts(project, module, tracker, run))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        serializer = QaServiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data.get("module_id"):
            return Response({"module_id": ["Choose a module."]}, status=status.HTTP_400_BAD_REQUEST)
        module = get_module(project, data["module_id"])
        tracker = get_tracker(project, request)
        require_test_cases(tracker)
        name = data["name"]
        if QaService.objects.filter(module=module, tracker=tracker, name__iexact=name).exists():
            return Response(
                {"name": ["A service with this name already exists in this module."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        sort_order = data.get("sort_order")
        if sort_order is None:
            sort_order = (
                QaService.objects.filter(module=module, tracker=tracker).aggregate(m=Max("sort_order"))["m"] or 0
            ) + 1000
        service = QaService.objects.create(
            project=project,
            module=module,
            tracker=tracker,
            name=name,
            remark=data.get("remark", ""),
            sort_order=sort_order,
            created_by=request.user,
        )
        return Response(serialize_service(service, sections=[]), status=status.HTTP_201_CREATED)


class QaServiceDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "cases"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, service_id):
        project = get_qa_project(slug, project_id)
        service = get_service(project, service_id)
        serializer = QaServiceSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "module_id" in data and str(data["module_id"]) != str(service.module_id):
            return Response({"module_id": ["A service cannot move to another module."]}, status=400)
        if "name" in data:
            duplicate = QaService.objects.filter(
                module=service.module, tracker=service.tracker, name__iexact=data["name"]
            ).exclude(pk=service.pk)
            if duplicate.exists():
                return Response(
                    {"name": ["A service with this name already exists in this module."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            service.name = data["name"]
        for key in ("remark", "sort_order"):
            if key in data:
                setattr(service, key, data[key])
        service.updated_by = request.user
        service.save()
        return Response(serialize_service(service, sections=list(service.sections.all())))

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, service_id):
        project = get_qa_project(slug, project_id)
        service = get_service(project, service_id)
        with transaction.atomic():
            # results in closed runs are history: deleting a service is refused while they hold its cases
            if QaTestResult.objects.filter(case__service=service, run__status=QaTestRun.Status.CLOSED).exists():
                return Response(
                    {"error": "This service has results in closed test runs, so it cannot be deleted."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            QaTestResult.objects.filter(case__service=service).delete()
            QaTestCase.objects.filter(service=service).delete()
            QaSection.objects.filter(service=service).delete()
            service.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class QaSectionEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "cases"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, service_id):
        project = get_qa_project(slug, project_id)
        service = get_service(project, service_id)
        serializer = QaSectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sort_order = serializer.validated_data.get("sort_order")
        if sort_order is None:
            sort_order = (service.sections.aggregate(m=Max("sort_order"))["m"] or 0) + 1000
        section = QaSection.objects.create(
            project=project,
            service=service,
            name=serializer.validated_data["name"].strip(),
            sort_order=sort_order,
            created_by=request.user,
        )
        return Response({"id": str(section.id), "name": section.name, "sort_order": section.sort_order}, status=201)


class QaSectionDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "cases"

    def _section(self, project, service_id, section_id):
        service = get_service(project, service_id)
        section = QaSection.objects.filter(service=service, pk=section_id).first()
        if section is None:
            raise NotFound("Section not found.")
        return section

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, service_id, section_id):
        project = get_qa_project(slug, project_id)
        section = self._section(project, service_id, section_id)
        serializer = QaSectionSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for key, value in serializer.validated_data.items():
            setattr(section, key, value.strip() if isinstance(value, str) else value)
        section.updated_by = request.user
        section.save()
        return Response({"id": str(section.id), "name": section.name, "sort_order": section.sort_order})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, service_id, section_id):
        project = get_qa_project(slug, project_id)
        section = self._section(project, service_id, section_id)
        # the section's cases stay, without a heading
        QaTestCase.objects.filter(section=section).update(section=None)
        section.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class QaTestCaseEndpoint(QaTabAccessMixin, BaseAPIView):
    """Test cases. ?module= or ?service= limits them; ?search= matches title or number."""

    qa_edit_tab = "cases"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        prefix = get_qa_settings(project).case_id_prefix
        cases = QaTestCase.objects.filter(project=project)
        service_id = request.query_params.get("service")
        if not service_id:
            cases = cases.filter(service__tracker=get_tracker(project, request))
        if request.query_params.get("module"):
            cases = cases.filter(service__module=get_module(project, request.query_params["module"]))
        if service_id:
            cases = cases.filter(service=get_service(project, service_id))
        search = request.query_params.get("search", "").strip()
        if search:
            number = search.removeprefix(prefix)
            query = Q(title__icontains=search)
            if number.isdigit():
                query |= Q(number=int(number))
            cases = cases.filter(query)
        cases = cases.order_by("service__sort_order", "sort_order", "number")
        return Response([serialize_case(c, prefix) for c in cases])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        serializer = QaTestCaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if not data.get("service_id"):
            return Response({"service_id": ["Choose a service."]}, status=status.HTTP_400_BAD_REQUEST)
        service = get_service(project, data.pop("service_id"))
        if data.get("category") and data["category"] not in options_by_key(service.tracker, QaOption.Kind.SEVERITY):
            return Response({"category": ["Choose one of the tracker's severities."]}, status=400)
        section_id = data.pop("section_id", None)
        if section_id and not service.sections.filter(pk=section_id).exists():
            return Response({"section_id": ["This section is not in the service."]}, status=400)
        with transaction.atomic():
            # lock the service so two people adding a case get different numbers
            QaService.objects.select_for_update().filter(pk=service.pk).first()
            number = (QaTestCase.all_objects.filter(service=service).aggregate(m=Max("number"))["m"] or 0) + 1
            if data.get("sort_order") is None:
                data["sort_order"] = (service.cases.aggregate(m=Max("sort_order"))["m"] or 0) + 1000
            case = QaTestCase.objects.create(
                project=project,
                service=service,
                section_id=section_id,
                number=number,
                created_by=request.user,
                **data,
            )
            add_case_to_open_runs(case, request.user)
        return Response(serialize_case(case, get_qa_settings(project).case_id_prefix, detail=True), status=201)


class QaTestCaseDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "cases"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, case_id):
        project = get_qa_project(slug, project_id)
        case = get_case(project, case_id)
        return Response(serialize_case(case, get_qa_settings(project).case_id_prefix, detail=True))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, case_id):
        project = get_qa_project(slug, project_id)
        case = get_case(project, case_id)
        serializer = QaTestCaseSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if data.get("category") and data["category"] not in options_by_key(
            case.service.tracker, QaOption.Kind.SEVERITY
        ):
            return Response({"category": ["Choose one of the tracker's severities."]}, status=400)
        if "service_id" in data and str(data["service_id"]) != str(case.service_id):
            return Response({"service_id": ["A case cannot move to another service."]}, status=400)
        data.pop("service_id", None)
        if data.get("section_id") and not case.service.sections.filter(pk=data["section_id"]).exists():
            return Response({"section_id": ["This section is not in the service."]}, status=400)
        for key, value in data.items():
            setattr(case, key, value)
        case.updated_by = request.user
        case.save()
        return Response(serialize_case(case, get_qa_settings(project).case_id_prefix, detail=True))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, case_id):
        project = get_qa_project(slug, project_id)
        case = get_case(project, case_id)
        if case.results.filter(run__status=QaTestRun.Status.CLOSED).exists():
            return Response(
                {"error": "This case has results in closed test runs, so it cannot be deleted."}, status=400
            )
        with transaction.atomic():
            case.results.all().delete()
            case.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class QaTestRunEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "runs"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = get_tracker(project, request)
        runs = QaTestRun.objects.filter(project=project, tracker=tracker)
        if request.query_params.get("module"):
            runs = runs.filter(module=get_module(project, request.query_params["module"]))
        runs = list(runs.order_by("-created_at"))
        return Response(serialize_runs(runs, run_counts([r.id for r in runs], result_scheme(tracker))))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        serializer = QaRunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        module = get_module(project, data["module_id"])
        tracker = get_tracker(project, request)
        require_test_cases(tracker)
        name = " ".join(data["name"].split())
        # a run for each chosen platform, named after it ("Regression 8 · Android")
        allowed_platforms = get_tracker_settings(tracker).platforms or []
        platforms = list(dict.fromkeys(p.strip() for p in data.get("platforms", []) if p.strip()))
        if any(p not in allowed_platforms for p in platforms):
            return Response({"platforms": ["Choose platforms of this tracker."]}, status=400)
        names = [f"{name} · {p}" for p in platforms] if len(platforms) > 1 else [name]
        if any(QaTestRun.objects.filter(module=module, tracker=tracker, name__iexact=n).exists() for n in names):
            return Response({"name": ["A test run with this name already exists in this module."]}, status=400)
        service_ids = {str(s.get("service_id")) for s in data["services"]}
        known = {
            str(i)
            for i in QaService.objects.filter(module=module, tracker=tracker, pk__in=service_ids).values_list(
                "id", flat=True
            )
        }
        if known != service_ids:
            return Response({"services": ["A chosen service is not in this module."]}, status=400)
        try:
            qa_ids = {str(UUID(qa)) for s in data["services"] for qa in qa_list(s)}
            service_cases = {
                str(s["service_id"]): [str(UUID(c)) for c in case_list(s)]
                for s in data["services"]
                if case_list(s) is not None
            }
        except (TypeError, ValueError, AttributeError):
            return Response({"services": ["Send QA and case ids as lists of ids."]}, status=400)
        if any(not ids for ids in service_cases.values()):
            return Response({"services": ["Choose at least one case in each chosen service."]}, status=400)
        if qa_ids - active_member_ids(project.id, qa_ids):
            return Response({"services": ["Each QA must be a member of the project."]}, status=400)
        source_run = get_run(project, data["source_run_id"]) if data.get("source_run_id") else None
        if source_run is not None and source_run.module_id != module.id:
            return Response({"source_run_id": ["Choose a run of the same module."]}, status=400)
        runs = []
        try:
            with transaction.atomic():
                for run_name, platform in zip(names, platforms or [""]):
                    runs.append(
                        create_run(
                            project,
                            request.user,
                            module=module,
                            tracker=tracker,
                            name=run_name,
                            scope=data["scope"],
                            service_qa={str(s["service_id"]): qa_list(s) for s in data["services"]},
                            service_cases=service_cases,
                            source_run=source_run,
                            build=data.get("build", ""),
                            environment=data.get("environment", ""),
                            platform=platform,
                            start=data["start"],
                        )
                    )
        except IntegrityError:
            return Response({"name": ["A test run with this name already exists."]}, status=400)
        serialized = serialize_runs(runs, run_counts([r.id for r in runs], result_scheme(tracker)))
        # the first run, and every run made (one per platform)
        return Response({**serialized[0], "runs": serialized}, status=status.HTTP_201_CREATED)


class QaTestRunDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "runs"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, run_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        return Response(serialize_runs([run], run_counts([run.id], result_scheme(run.tracker)))[0])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, run_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        serializer = QaRunUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if run.status == QaTestRun.Status.CLOSED and data.get("status", run.status) == QaTestRun.Status.CLOSED:
            return Response({"error": CLOSED_RUN_ERROR}, status=400)
        if data.get("services"):
            qa_ids = {qa for _, ids, _ in data["services"] for qa in (ids or [])}
            if qa_ids - {str(i) for i in active_member_ids(project.id, list(qa_ids))}:
                return Response({"services": ["Each QA must be a member of the project."]}, status=400)
            service_ids = {sid for sid, _, _ in data["services"]}
            in_module = {
                str(i)
                for i in QaService.objects.filter(module=run.module, pk__in=service_ids).values_list("id", flat=True)
            }
            if in_module != service_ids:
                return Response({"services": ["A chosen service is not in this run's module."]}, status=400)
            # a case whose bug was raised in this run stays in it
            for sid, _, case_ids in data["services"]:
                if case_ids is None:
                    continue
                with_bug = QaBug.objects.filter(test_result__run=run, test_result__case__service_id=sid).exclude(
                    test_result__case_id__in=case_ids
                )
                if with_bug.exists():
                    return Response(
                        {"services": ["A case with a bug cannot leave the run. Keep it, or delete the bug first."]},
                        status=400,
                    )
        if "name" in data:
            name = " ".join(data["name"].split())
            if not name:
                return Response({"name": ["Give the test run a name."]}, status=400)
            if (
                QaTestRun.objects.filter(module=run.module, tracker=run.tracker, name__iexact=name)
                .exclude(pk=run.pk)
                .exists()
            ):
                return Response({"name": ["A test run with this name already exists in this module."]}, status=400)
            run.name = name
        for key in ("build", "environment"):
            if key in data:
                setattr(run, key, data[key])
        new_status = data.get("status")
        if new_status and new_status != run.status:
            # reopening a closed run is for admins only: it changes a round that is already reported
            if run.status == QaTestRun.Status.CLOSED and not self._is_admin(request, project):
                return Response({"error": "Only a project admin can reopen a closed test run."}, status=403)
            if new_status == QaTestRun.Status.ACTIVE and run.started_at is None:
                run.started_at = timezone.now()
            run.closed_at = timezone.now() if new_status == QaTestRun.Status.CLOSED else None
            run.status = new_status
        for service_id, ids, case_ids in data.get("services", []):
            if case_ids is not None:
                sync_service_cases(run, service_id, case_ids, request.user)
            if ids is not None:
                assign_service(run, service_id, ids, request.user)
        run.updated_by = request.user
        run.save()
        return Response(serialize_runs([run], run_counts([run.id], result_scheme(run.tracker)))[0])

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, run_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        with transaction.atomic():
            QaEvidence.objects.filter(test_result__run=run).delete()
            run.results.all().delete()
            run.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @staticmethod
    def _is_admin(request, project):
        return ProjectMember.objects.filter(
            project=project, member=request.user, is_active=True, role=ROLE.ADMIN.value
        ).exists()


class QaTestRunSummaryEndpoint(BaseAPIView):
    """What the Overview shows for a run."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, run_id):
        project = get_qa_project(slug, project_id)
        return Response(run_summary(get_run(project, run_id)))


class QaTestResultEndpoint(BaseAPIView):
    """
    The cases of a run with their results.
    Filters: ?service=, ?result= (a value, or blocked / not_passed), ?qa= (a user id, or me), ?search=.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, run_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        prefix = get_qa_settings(project).case_id_prefix
        results = (
            QaTestResult.objects.filter(run=run)
            .select_related("case", "issue", "bug__status", "bug__tracker")
            .prefetch_related("bug__assignees")
        )
        params = request.query_params
        if params.get("service"):
            results = results.filter(case__service=get_service(project, params["service"]))
        wanted = params.get("result")
        scheme = result_scheme(run.tracker)
        if wanted == "blocked":
            results = results.filter(result__in=scheme.keys(BLOCKED))
        elif wanted == "not_passed":
            results = results.exclude(result__in=scheme.keys(PASSED))
        elif wanted == "failed":
            # every result that counts as failed: the defects
            results = results.filter(result__in=scheme.keys(FAILED))
        elif wanted:
            results = results.filter(result=wanted)
        qa = params.get("qa")
        if qa == "me":
            results = results.filter(assigned_qa=request.user)
        elif qa:
            results = results.filter(assigned_qa_id=qa)
        search = params.get("search", "").strip()
        if search:
            number = search.removeprefix(prefix)
            query = Q(case__title__icontains=search)
            if number.isdigit():
                query |= Q(case__number=int(number))
            results = results.filter(query)
        results = results.annotate(
            evidence_count=Count("evidence", filter=Q(evidence__deleted_at__isnull=True))
        ).order_by("case__service__sort_order", "case__sort_order", "case__number")
        return Response([serialize_result(r, prefix) for r in results])


class QaTestResultDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    """Record a case's result in a run. The first result recorded in a planned run starts the run."""

    qa_edit_tab = "runs"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, run_id, case_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        result = (
            QaTestResult.objects.filter(run=run, case_id=case_id)
            .select_related("case", "case__service", "issue", "bug__status", "bug__tracker")
            .annotate(evidence_count=Count("evidence", filter=Q(evidence__deleted_at__isnull=True)))
            .first()
        )
        if result is None:
            raise NotFound("This case is not in the test run.")
        data = serialize_result(result, get_qa_settings(project).case_id_prefix)
        bug = getattr(result, "bug", None)
        data.update(
            {
                "run": {"id": str(run.id), "name": run.name, "status": run.status, "module_id": str(run.module_id)},
                "service_name": result.case.service.name,
                "bug_id": str(bug.id) if bug is not None and bug.deleted_at is None else None,
            }
        )
        return Response(data)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, run_id, case_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        if run.status == QaTestRun.Status.CLOSED:
            return Response({"error": CLOSED_RUN_ERROR}, status=400)
        result = QaTestResult.objects.filter(run=run, case_id=case_id).select_related("case", "issue").first()
        if result is None:
            return Response({"error": "This case is not in the test run."}, status=404)
        serializer = QaResultUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        scheme = result_scheme(run.tracker)
        if "result" in data and data["result"] not in scheme.counts_as:
            return Response({"result": ["This is not one of the project's result values."]}, status=400)
        if "assigned_qa_id" in data:
            qa_id = data["assigned_qa_id"]
            if qa_id and not active_member_ids(project.id, [qa_id]):
                return Response({"assigned_qa_id": ["The QA must be a member of the project."]}, status=400)
            result.assigned_qa_id = qa_id
        if "remark" in data:
            result.remark = data["remark"]
        if "result" in data and data["result"] != result.result:
            result.result = data["result"]
            executed = scheme.kind(data["result"]) != NOT_RUN
            result.executed_by = request.user if executed else None
            result.executed_at = timezone.now() if executed else None
        result.updated_by = request.user
        result.save()
        if run.status == QaTestRun.Status.PLANNED and scheme.kind(result.result) != NOT_RUN:
            run.status = QaTestRun.Status.ACTIVE
            run.started_at = run.started_at or timezone.now()
            run.save(update_fields=["status", "started_at", "updated_at"])
        complete_requests(result, scheme, request.user)
        result.evidence_count = result.evidence.count()
        return Response(serialize_result(result, get_qa_settings(project).case_id_prefix))


def complete_requests(result, scheme, actor):
    """An intake request whose case is recorded in its run takes that outcome (passed, failed or blocked)."""
    kind = scheme.kind(result.result)
    outcome = {PASSED: "passed", FAILED: "failed", BLOCKED: "blocked"}.get(kind)
    requests = QaRequest.objects.filter(case_id=result.case_id, run_id=result.run_id)
    if outcome:
        requests.filter(status__in=[QaRequest.Status.ACCEPTED, QaRequest.Status.DONE]).update(
            status=QaRequest.Status.DONE, outcome=outcome, tested_at=timezone.now(), updated_by=actor
        )
    else:
        # set back to not run: the request waits for its result again
        requests.filter(status=QaRequest.Status.DONE).update(
            status=QaRequest.Status.ACCEPTED, outcome="", tested_at=None, updated_by=actor
        )


class QaEvidenceEndpoint(QaTabAccessMixin, BaseAPIView):
    """The evidence on a case's result in a run: Jam recording links ({url}) and images ({asset_id}, uploaded first)."""

    qa_edit_tab = "runs"

    def _result(self, project, run_id, case_id):
        run = get_run(project, run_id)
        result = QaTestResult.objects.filter(run=run, case_id=case_id).first()
        if result is None:
            raise NotFound("This case is not in the test run.")
        return run, result

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, run_id, case_id):
        project = get_qa_project(slug, project_id)
        _, result = self._result(project, run_id, case_id)
        return Response([serialize_evidence(e) for e in result.evidence.all()])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, run_id, case_id):
        project = get_qa_project(slug, project_id)
        run, result = self._result(project, run_id, case_id)
        if run.status == QaTestRun.Status.CLOSED:
            return Response({"error": CLOSED_RUN_ERROR}, status=400)
        settings = get_tracker_settings(result.run.tracker)
        # an image uploaded as QA evidence
        if request.data.get("asset_id"):
            assets = evidence_images(project, [request.data["asset_id"]], settings, result.evidence.count())
            item = QaEvidence.objects.create(
                project=project,
                test_result=result,
                kind=QaEvidence.Kind.IMAGE,
                asset=assets[0],
                caption=(assets[0].attributes or {}).get("name", "")[:500],
                created_by=request.user,
            )
            return Response(serialize_evidence(item), status=status.HTTP_201_CREATED)
        if not settings.evidence_jam_enabled:
            return Response({"error": "Video links are turned off in this project's QA settings."}, status=400)
        serializer = QaJamEvidenceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = QaEvidence.objects.create(
            project=project,
            test_result=result,
            kind=QaEvidence.Kind.JAM,
            url=serializer.validated_data["url"],
            caption=serializer.validated_data.get("caption", ""),
            created_by=request.user,
        )
        return Response(serialize_evidence(item), status=status.HTTP_201_CREATED)


class QaEvidenceDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "runs"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, run_id, case_id, evidence_id):
        project = get_qa_project(slug, project_id)
        run = get_run(project, run_id)
        if run.status == QaTestRun.Status.CLOSED:
            return Response({"error": CLOSED_RUN_ERROR}, status=400)
        item = QaEvidence.objects.filter(
            project=project, test_result__run=run, test_result__case_id=case_id, pk=evidence_id
        ).first()
        if item is None:
            return Response({"error": "Evidence not found."}, status=404)
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
