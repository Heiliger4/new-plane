# Python imports
from collections import Counter
from datetime import timedelta

# Django imports
from django.db.models import Count, F
from django.utils import timezone

# Third party imports
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    QaBug,
    QaBugStatusChange,
    QaDefectStatus,
    QaOption,
    QaResult,
    QaTestCase,
    QaTestResult,
    QaTestRun,
)
from plane.qa.access import is_admin, tracker_access, user_team_ids
from plane.qa.config import ensure_defect_statuses, ensure_options, result_scheme
from plane.qa.results import add_result, empty_counts, finish_counts

from .. import BaseAPIView
from .helpers import QaTabAccessMixin, get_module, get_qa_project, get_tracker, project_trackers

# a defect in one of these kinds is done with; every other kind (or none) is still open
RESOLVED_KINDS = {QaDefectStatus.Kind.PASSED, QaDefectStatus.Kind.CLOSED}
WEEKS = 8


def _by_option(rows, options, field):
    """Count of issues (and open ones) per value of a tracker list, in the list's order, then the ones with none."""
    total, open_ = Counter(), Counter()
    for row in rows:
        total[row[field] or ""] += 1
        if row["open"]:
            open_[row[field] or ""] += 1
    result = [
        {"key": o.key, "name": o.name, "color": o.color, "count": total[o.key], "open": open_[o.key]} for o in options
    ]
    known = {o.key for o in options}
    # values no longer in the list, and issues with none
    for key in sorted(k for k in total if k not in known):
        result.append({"key": key, "name": key or "None", "color": "", "count": total[key], "open": open_[key]})
    return result


class QaIssuesReportEndpoint(QaTabAccessMixin, BaseAPIView):
    """
    The report of a tracker's issues in the project (?tracker=, ?module= to narrow it): how many are open and
    resolved, by status, severity, priority, assignee, module and environment, and opened against resolved per week
    for the last eight weeks. Every tracker has it, with or without test cases.
    """

    qa_view_tab = "report"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = get_tracker(project, request)
        statuses = ensure_defect_statuses(tracker)
        kinds = {s.id: s.kind for s in statuses}
        bugs = QaBug.objects.filter(project=project, tracker=tracker)
        module = None
        if request.query_params.get("module"):
            module = get_module(project, request.query_params["module"])
            bugs = bugs.filter(module=module)

        fields = ("id", "status_id", "severity", "priority", "environment", "module_id", "module__name", "created_at")
        rows = list(bugs.values(*fields))
        for row in rows:
            row["open"] = kinds.get(row["status_id"]) not in RESOLVED_KINDS
        open_ids = {row["id"] for row in rows if row["open"]}
        now = timezone.now()

        # by status, in the tracker's order
        per_status = Counter(row["status_id"] for row in rows)
        by_status = [
            {"id": str(s.id), "name": s.name, "color": s.color, "kind": s.kind, "count": per_status[s.id]}
            for s in statuses
        ]
        if per_status[None]:
            by_status.append({"id": None, "name": "No status", "color": "", "kind": "", "count": per_status[None]})

        # by assignee: an issue with two assignees counts for both
        assigned = list(
            QaBug.assignees.through.objects.filter(qabug_id__in=[row["id"] for row in rows]).values_list(
                "qabug_id", "user_id"
            )
        )
        people_total, people_open = Counter(), Counter()
        has_assignee = set()
        for bug_id, user_id in assigned:
            has_assignee.add(bug_id)
            people_total[str(user_id)] += 1
            if bug_id in open_ids:
                people_open[str(user_id)] += 1
        by_assignee = sorted(
            ({"user_id": u, "count": n, "open": people_open[u]} for u, n in people_total.items()),
            key=lambda r: (-r["open"], -r["count"]),
        )
        unassigned = [row for row in rows if row["id"] not in has_assignee]

        # by module
        modules = {}
        for row in rows:
            key = str(row["module_id"]) if row["module_id"] else None
            item = modules.setdefault(
                key, {"id": key, "name": row["module__name"] or "No module", "count": 0, "open": 0}
            )
            item["count"] += 1
            item["open"] += row["open"]
        by_module = sorted(modules.values(), key=lambda r: (r["id"] is None, -r["count"]))

        environments = Counter(row["environment"] or "" for row in rows)
        by_environment = [
            {"name": name or "None", "count": n} for name, n in sorted(environments.items(), key=lambda x: -x[1])
        ]

        # opened against resolved, per week (weeks start on Monday)
        today = timezone.localdate()
        first = today - timedelta(days=today.weekday() + 7 * (WEEKS - 1))
        resolved_at = QaBugStatusChange.objects.filter(
            bug_id__in=[row["id"] for row in rows],
            to_status__kind__in=RESOLVED_KINDS,
            created_at__date__gte=first,
        ).values_list("created_at", flat=True)
        weeks = []
        for index in range(WEEKS):
            start = first + timedelta(days=7 * index)
            end = start + timedelta(days=7)
            weeks.append(
                {
                    "start": start.isoformat(),
                    "opened": sum(1 for row in rows if start <= timezone.localdate(row["created_at"]) < end),
                    "resolved": sum(1 for at in resolved_at if start <= timezone.localdate(at) < end),
                }
            )

        open_ages = [(now - row["created_at"]).days for row in rows if row["open"]]
        week_ago = now - timedelta(days=7)
        return Response(
            {
                "tracker_id": str(tracker.id),
                "module_id": str(module.id) if module else None,
                "total": len(rows),
                "open": len(open_ids),
                "resolved": len(rows) - len(open_ids),
                "unassigned_open": sum(1 for row in unassigned if row["open"]),
                "opened_last_7_days": sum(1 for row in rows if row["created_at"] >= week_ago),
                "resolved_last_7_days": sum(1 for at in resolved_at if at >= week_ago),
                "average_open_age_days": round(sum(open_ages) / len(open_ages), 1) if open_ages else 0,
                "oldest_open_age_days": max(open_ages, default=0),
                "by_status": by_status,
                "by_severity": _by_option(rows, ensure_options(tracker, QaOption.Kind.SEVERITY), "severity"),
                "by_priority": _by_option(rows, ensure_options(tracker, QaOption.Kind.PRIORITY), "priority"),
                "by_assignee": by_assignee,
                "unassigned": {"count": len(unassigned), "open": sum(1 for row in unassigned if row["open"])},
                "by_module": by_module,
                "by_environment": by_environment,
                "weeks": weeks,
            }
        )


def _tests_summary(project, tracker):
    """
    Where a tracker's test cases stand: each case's latest result across the started runs (a case passed in one run
    and not yet touched in the next still counts as passed); a case no run has tested counts as not run. Also the
    latest started run of each module, with its own counts.
    """
    scheme = result_scheme(tracker)
    cases = QaTestCase.objects.filter(project=project, service__tracker=tracker).count()
    started = QaTestResult.objects.filter(project=project, run__tracker=tracker, case__deleted_at__isnull=True).exclude(
        run__status=QaTestRun.Status.PLANNED
    )
    # the newest recorded result of each case first; a case only ever "not run" keeps that
    latest = (
        started.order_by("case_id", F("executed_at").desc(nulls_last=True), "-updated_at")
        .distinct("case_id")
        .values_list("result", flat=True)
    )
    total = empty_counts()
    for result in latest:
        add_result(total, result, 1, scheme)
    untested = max(cases - total["total"], 0)
    if untested:
        add_result(total, QaResult.NOT_EXECUTED, untested, scheme)

    newest = {}
    for run in (
        QaTestRun.objects.filter(project=project, tracker=tracker)
        .exclude(status=QaTestRun.Status.PLANNED)
        .select_related("module")
        .order_by("-started_at", "-created_at")
    ):
        newest.setdefault(run.module_id, run)
    runs = []
    for run in newest.values():
        counts = empty_counts()
        for row in QaTestResult.objects.filter(run=run).values("result").annotate(n=Count("id")):
            add_result(counts, row["result"], row["n"], scheme)
        runs.append(
            {
                "id": str(run.id),
                "name": run.name,
                "module": run.module.name if run.module else "",
                "status": run.status,
                "counts": finish_counts(counts),
            }
        )
    return {"cases": cases, "runs": sorted(runs, key=lambda r: r["module"].lower()), "totals": finish_counts(total)}


class QaTrackersReportEndpoint(BaseAPIView):
    """
    Every tracker of the project at a glance (those whose report the person may see): its issues, open and resolved
    and by severity, and for a tracker with test cases what its latest runs have tested, passed, failed and blocked.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        admin, teams = is_admin(project, request.user), user_team_ids(project.workspace_id, request.user)
        rows = []
        for tracker in project_trackers(project):
            access = tracker_access(tracker, project, request.user, admin=admin, teams=teams)
            if not access.get("report", {}).get("view"):
                continue
            kinds = {s.id: s.kind for s in ensure_defect_statuses(tracker)}
            bugs = list(QaBug.objects.filter(project=project, tracker=tracker).values("status_id", "severity"))
            for bug in bugs:
                bug["open"] = kinds.get(bug["status_id"]) not in RESOLVED_KINDS
            open_count = sum(1 for bug in bugs if bug["open"])
            rows.append(
                {
                    "tracker": {
                        "id": str(tracker.id),
                        "name": tracker.name,
                        "color": tracker.color,
                        "prefix": tracker.prefix,
                        "has_test_cases": tracker.has_test_cases,
                    },
                    "issues": {
                        "total": len(bugs),
                        "open": open_count,
                        "resolved": len(bugs) - open_count,
                        "by_severity": _by_option(bugs, ensure_options(tracker, QaOption.Kind.SEVERITY), "severity"),
                    },
                    "tests": _tests_summary(project, tracker) if tracker.has_test_cases else None,
                }
            )
        return Response(rows)
