"""Test runs: which cases a new run takes, and summaries of a run's results."""

from collections import defaultdict

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from plane.db.models import QaService, QaTestCase, QaTestResult, QaTestRun

from .config import result_scheme
from .results import FAILED, PASSED, add_result, empty_counts, finish_counts


def qa_list(item):
    """The QA ids of a service in a run request: assigned_qa_ids (a list), or the older single assigned_qa_id."""
    ids = item.get("assigned_qa_ids")
    if ids is None:
        ids = [item.get("assigned_qa_id")]
    return list(dict.fromkeys(str(i) for i in ids if i))


def split_among(count, qa_ids):
    """
    The QA of each of count cases in order, when several QAs share a service: equal parts one after another, the
    first part to the first QA. No QA gives None for every case.
    """
    if not qa_ids:
        return [None] * count
    return [qa_ids[min(i * len(qa_ids) // count, len(qa_ids) - 1)] for i in range(count)]


def assign_service(run, service_id, qa_ids, actor):
    """Reassign the cases of one service in a run, split among qa_ids in case order."""
    rows = list(
        QaTestResult.objects.filter(run=run, case__service_id=service_id).order_by("case__sort_order", "case__number")
    )
    for row, qa_id in zip(rows, split_among(len(rows), qa_ids)):
        row.assigned_qa_id = qa_id
        row.updated_by = actor
    QaTestResult.objects.bulk_update(rows, ["assigned_qa", "updated_by"], batch_size=1000)


def case_list(item):
    """The chosen case ids of a service in a run request, or None when the run takes its cases by scope."""
    ids = item.get("case_ids")
    if ids is None:
        return None
    return list(dict.fromkeys(str(i) for i in ids if i))


def sync_service_cases(run, service_id, case_ids, actor):
    """
    Make the run hold exactly these cases of one service: the missing ones join with Not run (and the service's
    current QA), the others leave the run (their results are soft-deleted). Returns (added, removed) counts.
    """
    wanted = set(
        QaTestCase.objects.filter(service_id=service_id, project_id=run.project_id, pk__in=case_ids).values_list(
            "id", flat=True
        )
    )
    current = {r.case_id: r for r in QaTestResult.objects.filter(run=run, case__service_id=service_id)}
    removed = [r.pk for case_id, r in current.items() if case_id not in wanted]
    if removed:
        QaTestResult.objects.filter(pk__in=removed).delete()
    qa_id = next((r.assigned_qa_id for r in current.values() if r.assigned_qa_id), None)
    added = [
        QaTestResult(
            run=run,
            case_id=case_id,
            assigned_qa_id=qa_id,
            project_id=run.project_id,
            workspace_id=run.workspace_id,
            created_by=actor,
        )
        for case_id in wanted - set(current)
    ]
    QaTestResult.objects.bulk_create(added, batch_size=1000)
    return len(added), len(removed)


def cases_for_scope(project_id, scope, service_ids, source_run=None):
    """The test cases a new run takes, in the chosen services."""
    cases = QaTestCase.objects.filter(project_id=project_id, service_id__in=service_ids)
    if scope == QaTestRun.Scope.SMOKE:
        cases = cases.filter(is_smoke=True)
    elif scope == QaTestRun.Scope.NOT_PASSED and source_run is not None:
        passing = result_scheme(source_run.tracker).keys(PASSED)
        passed_ids = QaTestResult.objects.filter(run=source_run, result__in=passing).values_list("case_id", flat=True)
        cases = cases.exclude(id__in=passed_ids)
    return cases


@transaction.atomic
def create_run(
    project,
    actor,
    *,
    module,
    tracker,
    name,
    scope,
    service_qa,
    service_cases=None,
    source_run=None,
    build="",
    environment="",
    platform="",
    start=False,
):
    """
    Create a run with a Not Executed result for every case in scope.
    service_qa maps each chosen service id to the QAs (a list of user ids, maybe empty) who run its cases; several
    QAs split the service's cases in order. service_cases (optional) maps a service id to the exact case ids it
    takes; the other services take their cases by scope.
    """
    run = QaTestRun.objects.create(
        project=project,
        module=module,
        tracker=tracker,
        name=name,
        scope=scope,
        source_run=source_run,
        build=build,
        environment=environment,
        platform=platform,
        status=QaTestRun.Status.ACTIVE if start else QaTestRun.Status.PLANNED,
        started_at=timezone.now() if start else None,
        created_by=actor,
    )
    service_cases = {k: v for k, v in (service_cases or {}).items() if v is not None}
    by_scope = [sid for sid in service_qa if sid not in service_cases]
    cases = cases_for_scope(project.id, scope, by_scope, source_run)
    chosen = [cid for ids in service_cases.values() for cid in ids]
    if chosen:
        cases = cases | QaTestCase.objects.filter(
            project_id=project.id, service_id__in=list(service_cases), pk__in=chosen
        )
    cases = cases.only("id", "service_id", "sort_order", "number").order_by("service_id", "sort_order", "number")
    by_service = defaultdict(list)
    for case in cases:
        by_service[str(case.service_id)].append(case)
    rows = []
    for service_id, service_cases in by_service.items():
        qa_ids = service_qa.get(service_id) or []
        if not isinstance(qa_ids, list):
            qa_ids = [qa_ids]
        for case, qa_id in zip(service_cases, split_among(len(service_cases), qa_ids)):
            rows.append(
                QaTestResult(
                    run=run,
                    case_id=case.id,
                    assigned_qa_id=qa_id,
                    project_id=project.id,
                    workspace_id=project.workspace_id,
                    created_by=actor,
                )
            )
    QaTestResult.objects.bulk_create(rows, batch_size=1000)
    return run


def add_case_to_open_runs(case, actor):
    """
    A new case joins every run that is not closed and takes all cases of its service
    (or the smoke set, when the case is a smoke case). Runs of only not-passed cases are left alone.
    """
    runs = (
        QaTestRun.objects.filter(
            project_id=case.project_id, module_id=case.service.module_id, tracker_id=case.service.tracker_id
        )
        .exclude(status=QaTestRun.Status.CLOSED)
        .filter(results__case__service_id=case.service_id)
        .distinct()
    )
    rows = []
    for run in runs:
        if run.scope == QaTestRun.Scope.NOT_PASSED:
            continue
        if run.scope == QaTestRun.Scope.SMOKE and not case.is_smoke:
            continue
        # the QA who already runs this service in the run
        qa_id = (
            QaTestResult.objects.filter(run=run, case__service_id=case.service_id, assigned_qa__isnull=False)
            .values_list("assigned_qa_id", flat=True)
            .first()
        )
        rows.append(
            QaTestResult(
                run=run,
                case=case,
                assigned_qa_id=qa_id,
                project_id=case.project_id,
                workspace_id=case.workspace_id,
                created_by=actor,
            )
        )
    QaTestResult.objects.bulk_create(rows, ignore_conflicts=True)


def run_counts(run_ids, scheme=None):
    """Totals per run id, for the run cards. scheme: the project's result values (the built-in ones when left out)."""
    counts = defaultdict(empty_counts)
    for row in QaTestResult.objects.filter(run_id__in=run_ids).values("run_id", "result").annotate(n=Count("id")):
        add_result(counts[row["run_id"]], row["result"], row["n"], scheme)
    return {run_id: finish_counts(counts[run_id]) for run_id in run_ids}


def run_summary(run, scheme=None):
    """Everything the Overview shows for a run: totals, by service, by QA, blocked by reason, attention items."""
    scheme = scheme or result_scheme(run.tracker)
    totals = empty_counts()
    by_service = defaultdict(empty_counts)
    by_qa = defaultdict(empty_counts)
    rows = (
        QaTestResult.objects.filter(run=run)
        .values("case__service_id", "assigned_qa_id", "result")
        .annotate(n=Count("id"))
    )
    for row in rows:
        add_result(totals, row["result"], row["n"], scheme)
        add_result(by_service[row["case__service_id"]], row["result"], row["n"], scheme)
        add_result(by_qa[row["assigned_qa_id"]], row["result"], row["n"], scheme)

    services = QaService.objects.filter(id__in=list(by_service.keys())).order_by("sort_order", "created_at")
    qa_by_service = defaultdict(set)
    for row in rows:
        if row["assigned_qa_id"]:
            qa_by_service[row["case__service_id"]].add(str(row["assigned_qa_id"]))
    service_rows = [
        {
            "service_id": str(service.id),
            "name": service.name,
            "remark": service.remark,
            "qa_ids": sorted(qa_by_service[service.id]),
            **finish_counts(by_service[service.id]),
        }
        for service in services
    ]

    failed = QaTestResult.objects.filter(run=run, result__in=scheme.keys(FAILED))
    attention = {
        "failed_without_bug": failed.filter(bug__isnull=True).count(),
        "failed_without_evidence": failed.filter(evidence__isnull=True).distinct().count(),
        "services_not_started": sum(1 for r in service_rows if r["executed"] == 0 and r["blocked"] == 0),
    }
    return {
        "run_id": str(run.id),
        "totals": finish_counts(totals),
        "services": service_rows,
        "qa": [
            {"assigned_qa_id": str(qa_id) if qa_id else None, **finish_counts(counts)}
            for qa_id, counts in by_qa.items()
        ],
        "attention": attention,
    }
