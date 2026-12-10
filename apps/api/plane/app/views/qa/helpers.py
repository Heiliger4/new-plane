# Django imports
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.exceptions import ValidationError as InvalidInput
from rest_framework.permissions import SAFE_METHODS

# Module imports
from plane.db.models import (
    FileAsset,
    Project,
    Module,
    ProjectMember,
    ProjectTeam,
    QaBug,
    QaProjectSettings,
    QaTracker,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTestRun,
)
from plane.qa.access import require_access
from plane.qa.config import ensure_trackers, result_scheme
from plane.qa.results import add_result, empty_counts, finish_counts

CASE_LIST_FIELDS = ("id", "service_id", "section_id", "number", "title", "category", "automation", "is_smoke")
CASE_DETAIL_FIELDS = CASE_LIST_FIELDS + ("description", "precondition", "steps", "expected_result", "sort_order")


def get_qa_project(slug, project_id):
    """The project, refusing access when the Issue tracker is not turned on for it."""
    project = get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)
    if not project.qa_view:
        raise PermissionDenied("The Issue tracker is not turned on for this project.")
    return project


def get_qa_settings(project):
    settings = QaProjectSettings.objects.filter(project=project).first()
    if settings is None:
        settings = QaProjectSettings.objects.create(project=project)
    return settings


def project_trackers(project):
    """
    The workspace's trackers this project uses, in the workspace's order: those whose teamspace is enabled in the
    project, and those with no teamspace that the project turned on by hand.
    """
    ensure_trackers(project.workspace_id)
    teams = ProjectTeam.objects.filter(project=project, global_team__isnull=False).values("global_team_id")
    return list(
        QaTracker.objects.filter(workspace_id=project.workspace_id)
        .filter(Q(teams__isnull=True, project_settings=get_qa_settings(project)) | Q(teams__in=teams))
        .distinct()
        .order_by("sort_order", "created_at")
    )


def get_tracker(project, request, value=None):
    """
    The tracker a request works in: value, ?tracker= or the body's tracker_id (an id or a key), among the project's
    trackers; without one, the project's first tracker.
    """
    data = getattr(request, "data", None)
    wanted = value or request.query_params.get("tracker") or (data.get("tracker_id") if hasattr(data, "get") else None)
    trackers = project_trackers(project)
    if not trackers:
        raise NotFound("This project uses no tracker yet. Choose its trackers in the project's settings.")
    if not wanted:
        return trackers[0]
    match = next((t for t in trackers if str(t.id) == str(wanted) or t.key == wanted), None)
    if match is None:
        raise NotFound("This tracker is not used in this project.")
    return match


class QaTabAccessMixin:
    """
    Checks the tracker's tab permissions before the view runs: writes need edit on qa_edit_tab, reads need view on
    qa_view_tab. The tracker comes from the object the URL names (issue, run, service, case), the body's service, or
    the request's tracker.
    """

    qa_edit_tab = None
    qa_view_tab = None

    def _qa_tracker(self, project, request, kwargs):
        if kwargs.get("bug_id"):
            bug = QaBug.objects.filter(project=project, pk=kwargs["bug_id"]).select_related("tracker").first()
            return bug.tracker if bug else None
        if kwargs.get("run_id"):
            run = QaTestRun.objects.filter(project=project, pk=kwargs["run_id"]).select_related("tracker").first()
            return run.tracker if run else None
        service_id = kwargs.get("service_id")
        if not service_id and kwargs.get("case_id"):
            case = QaTestCase.objects.filter(project=project, pk=kwargs["case_id"]).first()
            service_id = case.service_id if case else None
        data = getattr(request, "data", None)
        if not service_id and hasattr(data, "get") and data.get("service_id"):
            service_id = data.get("service_id")
        if service_id:
            try:
                service = QaService.objects.filter(project=project, pk=service_id).select_related("tracker").first()
            except (ValueError, ValidationError):
                return None
            return service.tracker if service else None
        return get_tracker(project, request)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        tab = self.qa_view_tab if request.method in SAFE_METHODS else self.qa_edit_tab
        if not tab or not request.user.is_authenticated:
            return
        project = Project.objects.filter(pk=kwargs.get("project_id"), workspace__slug=kwargs.get("slug")).first()
        if project is None:
            return
        try:
            tracker = self._qa_tracker(project, request, kwargs)
        except APIException:
            # the view answers it (not found, not this project's tracker ...)
            return
        if tracker is not None:
            require_access(tracker, project, request.user, tab, edit=request.method not in SAFE_METHODS)


def require_test_cases(tracker):
    """Test cases, test runs, import and export are for trackers that have test cases."""
    if not tracker.has_test_cases:
        raise NotFound(f"{tracker.name} has no test cases. Turn them on for it in the workspace settings.")


def serialize_tracker(tracker):
    return {
        "id": str(tracker.id),
        "key": tracker.key,
        "name": tracker.name,
        "prefix": tracker.prefix,
        "description": tracker.description,
        "color": tracker.color,
        "has_test_cases": tracker.has_test_cases,
        "is_helpdesk": tracker.is_helpdesk,
        "sla": tracker.sla or {},
        "team_ids": [str(t) for t in tracker.teams.values_list("id", flat=True)],
        "permissions": tracker.permissions or {},
        "sort_order": tracker.sort_order,
    }


def get_module(project, module_id):
    module = Module.objects.filter(project=project, pk=module_id).first() if module_id else None
    if module is None:
        raise NotFound("Module not found.")
    return module


def module_from_params(project, request):
    """The module named by ?module=; when the project has exactly one module, that one."""
    module_id = request.query_params.get("module")
    if module_id:
        return get_module(project, module_id)
    modules = list(Module.objects.filter(project=project, archived_at__isnull=True)[:2])
    if len(modules) == 1:
        return modules[0]
    raise NotFound("Choose a module.")


def get_service(project, service_id):
    service = QaService.objects.filter(project=project, pk=service_id).first()
    if service is None:
        raise NotFound("Service not found.")
    return service


def get_case(project, case_id):
    case = QaTestCase.objects.filter(project=project, pk=case_id).select_related("service").first()
    if case is None:
        raise NotFound("Test case not found.")
    return case


def get_run(project, run_id):
    run = QaTestRun.objects.filter(project=project, pk=run_id).first()
    if run is None:
        raise NotFound("Test run not found.")
    return run


def active_member_ids(project_id, user_ids):
    """The ids among user_ids that are active members of the project."""
    ids = {str(u) for u in user_ids if u}
    if not ids:
        return set()
    return {
        str(m)
        for m in ProjectMember.objects.filter(project_id=project_id, member_id__in=ids, is_active=True).values_list(
            "member_id", flat=True
        )
    }


def case_key(prefix, number):
    return f"{prefix}{number}"


def serialize_case(case, prefix, detail=False):
    fields = CASE_DETAIL_FIELDS if detail else CASE_LIST_FIELDS
    data = {name: getattr(case, name) for name in fields}
    for name in ("id", "service_id", "section_id"):
        data[name] = str(data[name]) if data[name] else None
    data["key"] = case_key(prefix, case.number)
    if detail:
        # where it lives, so its page can open the right module and runs
        data["module_id"] = str(case.service.module_id) if case.service.module_id else None
        data["service_name"] = case.service.name
    return data


def serialize_service(service, counts=None, sections=None):
    data = {
        "id": str(service.id),
        "module_id": str(service.module_id),
        "name": service.name,
        "remark": service.remark,
        "source_tab": service.source_tab,
        "sort_order": service.sort_order,
        "case_count": getattr(service, "case_count", None),
    }
    if sections is not None:
        data["sections"] = [{"id": str(s.id), "name": s.name, "sort_order": s.sort_order} for s in sections]
    if counts is not None:
        data["counts"] = counts
    return data


def services_with_counts(project, module, tracker, run=None):
    """Every service of the module in the tracker with its sections, and its counts in the run when one is given."""
    services = (
        QaService.objects.filter(project=project, module=module, tracker=tracker)
        .annotate(case_count=Count("cases", filter=Q(cases__deleted_at__isnull=True), distinct=True))
        .prefetch_related("sections")
        .order_by("sort_order", "created_at")
    )
    per_service = {}
    # the QAs of each service in the run, with how many of its cases each has
    qa_per_service = {}
    if run is not None:
        scheme = result_scheme(tracker)
        rows = QaTestResult.objects.filter(run=run).values("case__service_id", "result").annotate(n=Count("id"))
        for row in rows:
            counts = per_service.setdefault(row["case__service_id"], empty_counts())
            add_result(counts, row["result"], row["n"], scheme)
        assigned = (
            QaTestResult.objects.filter(run=run, assigned_qa__isnull=False)
            .values("case__service_id", "assigned_qa_id")
            .annotate(n=Count("id"))
        )
        for row in assigned:
            qa_per_service.setdefault(row["case__service_id"], {})[str(row["assigned_qa_id"])] = row["n"]
    result = []
    for service in services:
        data = serialize_service(
            service,
            counts=finish_counts(per_service.get(service.id, empty_counts())) if run is not None else None,
            sections=list(service.sections.all()),
        )
        if run is not None:
            qas = qa_per_service.get(service.id, {})
            data["qa_ids"] = sorted(qas, key=lambda qa_id: -qas[qa_id])
            data["qa_case_counts"] = qas
        result.append(data)
    return result


def serialize_runs(runs, counts):
    return [
        {
            "id": str(run.id),
            "module_id": str(run.module_id),
            "name": run.name,
            "status": run.status,
            "scope": run.scope,
            "source_run_id": str(run.source_run_id) if run.source_run_id else None,
            "build": run.build,
            "environment": run.environment,
            "platform": run.platform,
            "started_at": run.started_at,
            "closed_at": run.closed_at,
            "created_at": run.created_at,
            "counts": counts.get(run.id),
            "qa_ids": sorted(
                {str(q) for q in run.results.exclude(assigned_qa__isnull=True).values_list("assigned_qa_id", flat=True)}
            ),
        }
        for run in runs
    ]


def serialize_result(result, prefix):
    case = result.case
    evidence = getattr(result, "evidence_count", None)
    return {
        "id": str(result.id),
        "run_id": str(result.run_id),
        "case": serialize_case(case, prefix),
        "result": result.result,
        "remark": result.remark,
        "assigned_qa_id": str(result.assigned_qa_id) if result.assigned_qa_id else None,
        "executed_by_id": str(result.executed_by_id) if result.executed_by_id else None,
        "executed_at": result.executed_at,
        "issue": (
            {
                "id": str(result.issue_id),
                "sequence_id": result.issue.sequence_id,
                "name": result.issue.name,
                "state_id": str(result.issue.state_id) if result.issue.state_id else None,
            }
            if result.issue_id and result.issue is not None and result.issue.deleted_at is None
            else None
        ),
        "evidence_count": evidence,
        "bug": serialize_bug_status(getattr(result, "bug", None)),
    }


def serialize_status(status):
    if status is None:
        return None
    return {"id": str(status.id), "name": status.name, "color": status.color, "kind": status.kind}


def serialize_bug_status(bug):
    """The bug raised from a failed case, with its defect status, for the case and defect lists."""
    if bug is None or bug.deleted_at is not None:
        return None
    return {
        "id": str(bug.id),
        "key": f"{bug.tracker.prefix}-{bug.number}",
        "title": bug.title,
        "status": serialize_status(bug.status),
        "reported_by_id": str(bug.created_by_id) if bug.created_by_id else None,
        "assignee_ids": [str(a.id) for a in bug.assignees.all()],
        "severity": bug.severity,
        "priority": bug.priority,
    }


def evidence_images(project, asset_ids, settings, already=0):
    """
    The uploaded QA evidence images among asset_ids, checked against the tracker's image rules (on, size, how
    many). Raises InvalidInput (a 400).
    """
    ids = [str(i) for i in asset_ids or []]
    if not ids:
        return []
    if not settings.evidence_images_enabled:
        raise InvalidInput({"evidence": ["Images are turned off for this tracker."]})
    if already + len(ids) > settings.evidence_images_per_case:
        raise InvalidInput({"evidence": [f"At most {settings.evidence_images_per_case} images each."]})
    assets = list(
        FileAsset.objects.filter(
            pk__in=ids, project=project, entity_type=FileAsset.EntityTypeContext.QA_EVIDENCE, is_uploaded=True
        )
    )
    if len(assets) != len(set(ids)):
        raise InvalidInput({"evidence": ["An image did not finish uploading. Add it again."]})
    limit = settings.evidence_image_max_mb * 1024 * 1024
    if any(int((a.attributes or {}).get("size") or 0) > limit for a in assets):
        raise InvalidInput({"evidence": [f"Each image can be up to {settings.evidence_image_max_mb} MB."]})
    if any(not str((a.attributes or {}).get("type", "")).startswith("image/") for a in assets):
        raise InvalidInput({"evidence": ["Only images can be added here."]})
    return assets


def serialize_evidence(item):
    return {
        "id": str(item.id),
        "kind": item.kind,
        "url": item.url,
        "asset_id": str(item.asset_id) if item.asset_id else None,
        # an image: where to show it (the file store hands out a signed link)
        "image_url": (
            f"/api/assets/v2/workspaces/{item.project.workspace.slug}/projects/{item.project_id}/{item.asset_id}/"
            if item.asset_id
            else None
        ),
        "caption": item.caption,
        "created_at": item.created_at,
        "created_by_id": str(item.created_by_id) if item.created_by_id else None,
    }


def serialize_modules(project, tracker):
    """
    The project's modules (from the Modules tab, archived ones left out), each with the tracker's service and case
    counts and its current run's totals.
    """
    from plane.qa.runs import run_counts

    modules = list(
        Module.objects.filter(project=project, archived_at__isnull=True)
        .annotate(
            service_count=Count(
                "qa_services",
                filter=Q(qa_services__deleted_at__isnull=True, qa_services__tracker=tracker),
                distinct=True,
            ),
            case_count=Count(
                "qa_services__cases",
                filter=Q(
                    qa_services__deleted_at__isnull=True,
                    qa_services__tracker=tracker,
                    qa_services__cases__deleted_at__isnull=True,
                ),
                distinct=True,
            ),
        )
        .order_by(Lower("name"), "created_at")
    )
    current = {}
    for module in modules:
        runs = list(QaTestRun.objects.filter(module=module, tracker=tracker).order_by("-created_at"))
        run = next((r for r in runs if r.status == QaTestRun.Status.ACTIVE), None) or next(
            (r for r in runs if r.status == QaTestRun.Status.PLANNED), None
        )
        current[module.id] = run or (runs[0] if runs else None)
    counts = run_counts([r.id for r in current.values() if r], result_scheme(tracker))
    return [
        {
            "id": str(m.id),
            "name": m.name,
            "description": m.description or "",
            "sort_order": m.sort_order,
            "service_count": m.service_count,
            "case_count": m.case_count,
            "current_run": (
                {
                    "id": str(current[m.id].id),
                    "name": current[m.id].name,
                    "status": current[m.id].status,
                    "counts": counts.get(current[m.id].id),
                }
                if current[m.id]
                else None
            ),
        }
        for m in modules
    ]
