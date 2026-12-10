# Django imports
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_date

# Third party imports
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, QaRequest, QaSection, QaService, QaTestCase, QaTestResult, QaTestRun
from plane.qa.access import is_admin, require_access, tracker_access, user_team_ids

from .. import BaseAPIView
from .helpers import active_member_ids, get_module, get_qa_project, get_tracker, project_trackers


def serialize_request(item):
    issue = item.issue
    return {
        "id": str(item.id),
        "tracker": {"id": str(item.tracker_id), "name": item.tracker.name, "color": item.tracker.color},
        "issue": {
            "id": str(issue.id),
            "key": f"{issue.project.identifier}-{issue.sequence_id}",
            "name": issue.name,
            "state": {"name": issue.state.name, "color": issue.state.color, "group": issue.state.group}
            if issue.state_id
            else None,
        },
        "note": item.note,
        "status": item.status,
        "module": {"id": str(item.module_id), "name": item.module.name} if item.module_id else None,
        "service": {"id": str(item.service_id), "name": item.service.name} if item.service_id else None,
        "assigned_qa_id": str(item.assigned_qa_id) if item.assigned_qa_id else None,
        "due_date": item.due_date,
        "requested_by_id": str(item.created_by_id) if item.created_by_id else None,
        "created_at": item.created_at,
        "decided_by_id": str(item.decided_by_id) if item.decided_by_id else None,
        "decided_at": item.decided_at,
        "decision_note": item.decision_note,
        "outcome": item.outcome,
        "outcome_note": item.outcome_note,
        "run": {"id": str(item.run_id), "name": item.run.name, "status": item.run.status} if item.run_id else None,
        "case": {"id": str(item.case_id), "number": item.case.number} if item.case_id else None,
        "tested_at": item.tested_at,
    }


def request_queryset(project):
    return QaRequest.objects.filter(project=project).select_related(
        "tracker", "issue", "issue__project", "issue__state", "module", "service", "run", "case"
    )


INTAKE_SECTION = "From intake"


def case_from_request(project, item, service, actor):
    """The work item as a test case of the service, in its "From intake" section (made the first time)."""
    section = QaSection.objects.filter(service=service, name=INTAKE_SECTION).first()
    if section is None:
        last = service.sections.aggregate(m=Max("sort_order"))["m"] or 0
        section = QaSection.objects.create(
            project=project, service=service, name=INTAKE_SECTION, sort_order=last + 1000, created_by=actor
        )
    issue = item.issue
    description = "\n\n".join(part for part in [issue.description_stripped or "", item.note] if part.strip())
    # lock the service so two cases added at once get different numbers
    QaService.objects.select_for_update().filter(pk=service.pk).first()
    number = (QaTestCase.all_objects.filter(service=service).aggregate(m=Max("number"))["m"] or 0) + 1
    return QaTestCase.objects.create(
        project=project,
        service=service,
        section=section,
        number=number,
        title=issue.name[:500],
        description=description[:20000],
        sort_order=(service.cases.aggregate(m=Max("sort_order"))["m"] or 0) + 1000,
        created_by=actor,
    )


OPEN_STATUSES = (QaRequest.Status.PENDING, QaRequest.Status.ACCEPTED)


class QaRequestEndpoint(BaseAPIView):
    """
    A tracker's intake: work items sent to it to be tested. GET lists the tracker's (?tracker=, ?status=), or with
    ?issue=<id> every request of one work item across the trackers (for the work item's page). POST sends a work item
    ({issue_id, tracker_id, note}): any member of the project may.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        items = request_queryset(project)
        if request.query_params.get("issue"):
            items = items.filter(issue_id=request.query_params["issue"])
        else:
            items = items.filter(tracker=get_tracker(project, request))
        if request.query_params.get("status"):
            items = items.filter(status__in=request.query_params["status"].split(","))
        return Response([serialize_request(i) for i in items])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        issue = Issue.issue_objects.filter(project=project, pk=request.data.get("issue_id")).first()
        if issue is None:
            return Response({"issue_id": ["Choose a work item of this project."]}, status=400)
        tracker = get_tracker(project, request, request.data.get("tracker_id"))
        if QaRequest.objects.filter(issue=issue, tracker=tracker, status__in=OPEN_STATUSES).exists():
            return Response({"error": f"This work item is already with {tracker.name}."}, status=400)
        item = QaRequest.objects.create(
            project=project,
            workspace_id=project.workspace_id,
            tracker=tracker,
            issue=issue,
            note=str(request.data.get("note") or "").strip()[:5000],
            created_by=request.user,
        )
        return Response(serialize_request(request_queryset(project).get(pk=item.pk)), status=status.HTTP_201_CREATED)


class QaRequestDetailEndpoint(BaseAPIView):
    """
    One request. PATCH {action}:
    - accept {module_id, service_id, run_id?, assigned_qa_id?, due_date?, note?} and decline {note?}: by those who
      may edit the tracker's Intake. In a tracker with test cases it becomes a case of the service, in its
      "From intake" section, and joins the run when one is chosen;
    - done {outcome: passed|failed|blocked, note?, run_id?}: by its QA, or those who may edit the Intake;
    - reopen: back to waiting, by those who may edit the Intake.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, request_id):
        project = get_qa_project(slug, project_id)
        item = request_queryset(project).filter(pk=request_id).first()
        if item is None:
            raise NotFound("Request not found.")
        data = request.data
        action = data.get("action")
        now = timezone.now()

        if action in ("accept", "decline", "reopen"):
            require_access(item.tracker, project, request.user, "intake", edit=True)
        if action == "accept":
            if not data.get("module_id"):
                return Response({"module_id": ["Choose the module it is tested in."]}, status=400)
            module = get_module(project, data["module_id"])
            service = None
            if data.get("service_id"):
                service = QaService.objects.filter(project=project, module=module, pk=data["service_id"]).first()
                if service is None:
                    return Response({"service_id": ["Choose a service of the module."]}, status=400)
            qa_id = data.get("assigned_qa_id") or None
            if qa_id and not active_member_ids(project.id, [qa_id]):
                return Response({"assigned_qa_id": ["The QA must be a member of the project."]}, status=400)
            due = parse_date(str(data["due_date"])) if data.get("due_date") else None
            run = None
            if data.get("run_id"):
                run = QaTestRun.objects.filter(
                    project=project, tracker=item.tracker, module=module, pk=data["run_id"]
                ).first()
                if run is None or run.status == QaTestRun.Status.CLOSED:
                    return Response({"run_id": ["Choose an open test run of the module."]}, status=400)
            # a tracker with test cases turns it into a case of the service (and the run)
            if item.tracker.has_test_cases and service is None:
                return Response({"service_id": ["Choose the service it is tested in."]}, status=400)
            with transaction.atomic():
                if item.tracker.has_test_cases and item.case_id is None:
                    item.case = case_from_request(project, item, service, request.user)
                if run is not None and item.case_id:
                    QaTestResult.objects.get_or_create(
                        run=run,
                        case_id=item.case_id,
                        defaults={
                            "project": project,
                            "workspace_id": project.workspace_id,
                            "assigned_qa_id": qa_id,
                            "created_by": request.user,
                        },
                    )
                item.run = run
            item.status, item.module, item.service, item.assigned_qa_id, item.due_date = (
                QaRequest.Status.ACCEPTED,
                module,
                service,
                qa_id,
                due,
            )
            item.decided_by, item.decided_at = request.user, now
            item.decision_note = str(data.get("note") or "").strip()
        elif action == "decline":
            item.status = QaRequest.Status.DECLINED
            item.decided_by, item.decided_at = request.user, now
            item.decision_note = str(data.get("note") or "").strip()
        elif action == "done":
            if item.status != QaRequest.Status.ACCEPTED:
                return Response({"error": "Accept it before recording how it tested."}, status=400)
            if str(item.assigned_qa_id) != str(request.user.id):
                require_access(item.tracker, project, request.user, "intake", edit=True)
            if data.get("outcome") not in QaRequest.Outcome.values:
                return Response({"outcome": ["Choose passed, failed or blocked."]}, status=400)
            if data.get("run_id"):
                item.run = QaTestRun.objects.filter(project=project, tracker=item.tracker, pk=data["run_id"]).first()
            item.status, item.outcome = QaRequest.Status.DONE, data["outcome"]
            item.outcome_note = str(data.get("note") or "").strip()
            item.tested_at = now
        elif action == "reopen":
            item.status = QaRequest.Status.PENDING
            item.outcome, item.outcome_note, item.tested_at = "", "", None
        else:
            return Response({"action": ["Send accept, decline, done or reopen."]}, status=400)
        item.updated_by = request.user
        item.save()
        return Response(serialize_request(request_queryset(project).get(pk=item.pk)))


class QaIntakeTrackersEndpoint(BaseAPIView):
    """The project's trackers a work item can be sent to, with whether the person decides each one's intake."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        admin, teams = is_admin(project, request.user), user_team_ids(project.workspace_id, request.user)
        return Response(
            [
                {
                    "id": str(t.id),
                    "name": t.name,
                    "color": t.color,
                    "decides": tracker_access(t, project, request.user, admin=admin, teams=teams)["intake"]["edit"],
                }
                for t in project_trackers(project)
            ]
        )
