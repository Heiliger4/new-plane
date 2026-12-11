# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.qa import QaBugCreateSerializer, QaBugUpdateSerializer
from plane.db.models import (
    GlobalTeam,
    Issue,
    IssueAssignee,
    ProjectMember,
    ProjectTeam,
    QaBug,
    QaDefectStatus,
    QaOption,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTestRun,
)
from plane.qa.bugs import change_status, create_bug, missing_fields, notify_assigned
from plane.qa.config import ensure_defect_statuses, get_tracker_settings, options_by_key
from plane.qa.workflow import Workflow, require_change, require_set

from .. import BaseAPIView
from .helpers import (
    evidence_images,
    QaTabAccessMixin,
    active_member_ids,
    get_module,
    get_qa_project,
    get_qa_settings,
    get_tracker,
    serialize_evidence,
    serialize_status,
)


def serialize_bug(bug, prefix, identifier):
    result = bug.test_result
    issue = bug.issue if bug.issue_id and bug.issue and bug.issue.deleted_at is None else None
    source = (
        bug.source_issue if bug.source_issue_id and bug.source_issue and bug.source_issue.deleted_at is None else None
    )
    return {
        "id": str(bug.id),
        "key": f"{bug.tracker.prefix}-{bug.number}",
        "tracker_id": str(bug.tracker_id),
        "number": bug.number,
        "title": bug.title,
        "description": bug.description,
        "assignee_ids": [str(a.id) for a in bug.assignees.all()],
        "labels": list(bug.labels or []),
        # a bug raised before QA kept its own bugs was a work item: that work item, for reference
        "issue": (
            {"id": str(issue.id), "key": f"{identifier}-{issue.sequence_id}", "sequence_id": issue.sequence_id}
            if issue
            else None
        ),
        "module_id": str(bug.module_id) if bug.module_id else None,
        "service_id": str(bug.service_id) if bug.service_id else None,
        "service_name": bug.service.name if bug.service_id and bug.service else "",
        "source": "test_case" if result is not None else "exploratory",
        "case": (
            {
                "run_id": str(result.run_id),
                "run_name": result.run.name,
                "case_id": str(result.case_id),
                "key": f"{prefix}{result.case.number}",
                "title": result.case.title,
            }
            if result is not None
            else None
        ),
        "severity": bug.severity,
        "priority": bug.priority,
        "status": serialize_status(bug.status),
        "found_in_build": bug.found_in_build,
        "environment": bug.environment,
        "steps": bug.steps,
        "expected_result": bug.expected_result,
        "actual_result": bug.actual_result,
        "reported_by_id": str(bug.created_by_id) if bug.created_by_id else None,
        "team_id": str(bug.team_id) if bug.team_id else None,
        "team_ids": [str(team.id) for team in bug.teams.all()] or ([str(bug.team_id)] if bug.team_id else []),
        "caller_name": bug.caller_name,
        "caller_phone": bug.caller_phone,
        "caller_channel": bug.caller_channel,
        "caller_account": bug.caller_account,
        "first_response_at": bug.first_response_at,
        "created_at": bug.created_at,
        "updated_at": bug.updated_at,
        "evidence": [serialize_evidence(e) for e in bug.evidence.all()],
        # raised from a work item (Add to defect): that work item and the test cases it covers
        "source_issue": (
            {
                "id": str(source.id),
                "key": f"{identifier}-{source.sequence_id}",
                "name": source.name,
            }
            if source
            else None
        ),
        "cases": [
            {"id": str(c.id), "key": f"{prefix}{c.number}", "title": c.title, "service_id": str(c.service_id)}
            for c in sorted(bug.cases.all(), key=lambda c: c.number)
        ],
    }


# how far up the parents a defect counts (a guard against a parent loop)
MAX_PARENT_DEPTH = 20


def bug_queryset(project):
    return (
        QaBug.objects.filter(project=project)
        .select_related(
            "issue",
            "source_issue",
            "tracker",
            "service",
            "status",
            "test_result",
            "test_result__run",
            "test_result__case",
        )
        .prefetch_related("evidence", "assignees", "cases", "teams")
    )


def defect_button_error(project, issue):
    """Why "Add to defect" isn't offered on this work item (the project's Issue tracker settings), or None."""
    # defects are raised on the work item itself: a parent's are raised on its sub-work items
    if Issue.issue_objects.filter(parent_id=issue.id).exists():
        return "Raise the defect on one of its sub-work items."
    settings = get_qa_settings(project)
    if not settings.defect_from_work_item:
        return "Raising defects from work items is turned off in this project's Issue tracker settings."
    states = settings.defect_from_work_item_state_ids or []
    if states and str(issue.state_id) not in states:
        return "Defects can't be raised from work items in this state."
    return None


def work_item_and_cases(project, data, service, test_result):
    """
    The work item a defect is raised from and the test cases it covers (Add to defect), checked: (issue, cases, None),
    or (None, [], an error dict).
    """
    issue, cases = None, []
    if data.get("source_issue_id"):
        issue = Issue.issue_objects.filter(project=project, pk=data["source_issue_id"]).first()
        if issue is None:
            return None, [], {"source_issue_id": ["This work item is not in the project."]}
        # only linked from the tracker's form: the Add to defect rules (its state) don't apply
        error = None if data.get("link_only") else defect_button_error(project, issue)
        if error:
            return None, [], {"error": error}
    case_ids = {str(case_id) for case_id in data.get("case_ids") or []}
    if case_ids:
        if test_result is not None:
            return None, [], {"case_ids": ["A bug from a failed case covers that case only."]}
        if service is None:
            return None, [], {"case_ids": ["Choose the service the test cases are in."]}
        cases = list(QaTestCase.objects.filter(project=project, service=service, pk__in=case_ids))
        if len(cases) != len(case_ids):
            return None, [], {"case_ids": ["Choose test cases of the service."]}
    return issue, cases, None


def sent_team_ids(data):
    """The teamspaces the body sets (team_ids, or the older single team_id), or None when it sets none."""
    if "team_ids" in data:
        return list(dict.fromkeys(str(team_id) for team_id in data["team_ids"]))
    if "team_id" in data:
        return [str(data["team_id"])] if data["team_id"] else []
    return None


def check_team(project, data):
    """The body's teamspaces as the workspace's: an error dict, or None."""
    team_ids = sent_team_ids(data) or []
    found = GlobalTeam.objects.filter(workspace_id=project.workspace_id, pk__in=team_ids).count()
    if found != len(team_ids):
        return {"team_ids": ["Choose teamspaces of this workspace."]}
    return None


def set_teams(bug, team_ids):
    """Assign the bug to these teamspaces; team keeps the first."""
    bug.teams.set(team_ids)
    QaBug.objects.filter(pk=bug.pk).update(team_id=team_ids[0] if team_ids else None)


def default_team(project, tracker, user):
    """A new issue starts with its reporter's teamspace among those tied to the tracker."""
    return (
        GlobalTeam.objects.filter(qa_trackers=tracker, team_members__member=user, team_members__deleted_at__isnull=True)
        .values_list("id", flat=True)
        .first()
    )


def default_assignee_ids(project, source_issue, team_ids, reporter):
    """
    Who a new defect goes to when its reporter picks no one: raised from a work item, the developer who has it (its
    assignees other than the reporter, else whoever had it last); otherwise, or with no such developer, the leads of
    the defect's teamspaces in this project.
    """
    if source_issue is not None:
        current = list(
            IssueAssignee.objects.filter(issue=source_issue)
            .exclude(assignee=reporter)
            .order_by("created_at")
            .values_list("assignee_id", flat=True)
        )
        if not current:
            last = (
                IssueAssignee.all_objects.filter(issue=source_issue, deleted_at__isnull=False)
                .exclude(assignee=reporter)
                .order_by("-deleted_at")
                .values_list("assignee_id", flat=True)
                .first()
            )
            current = [last] if last else []
        found = active_member_ids(project.id, current)
        if found:
            return [str(i) for i in current if str(i) in found]
    teams = ProjectTeam.objects.filter(project=project, global_team_id__in=team_ids or [])
    leads = {str(i) for i in teams.values_list("leads", flat=True) if i}
    leads |= {str(i) for i in teams.values_list("lead_id", flat=True) if i}
    return sorted(active_member_ids(project.id, leads))


def check_lists(project, tracker, data):
    """Severity, priority, labels and assignees must be the tracker's and the project's: an error dict, or None."""
    severities = options_by_key(tracker, QaOption.Kind.SEVERITY)
    priorities = options_by_key(tracker, QaOption.Kind.PRIORITY)
    labels = options_by_key(tracker, QaOption.Kind.LABEL)
    if data.get("severity") and data["severity"] not in severities:
        return {"severity": ["Choose one of the tracker's severities."]}
    if data.get("priority") and data["priority"] not in priorities:
        return {"priority": ["Choose one of the tracker's priorities."]}
    if any(key not in labels for key in data.get("labels", [])):
        return {"labels": ["Choose labels from the tracker's list."]}
    assignees = {str(i) for i in data.get("assignee_ids", [])}
    if assignees - active_member_ids(project.id, assignees):
        return {"assignee": ["Each assignee must be a member of the project."]}
    return None


class QaBugEndpoint(QaTabAccessMixin, BaseAPIView):
    """
    QA bugs, kept in QA (not work items). GET ?module= lists them (?source=exploratory for the defects found outside
    the test cases). POST raises one, from a failed case (run_id + case_id) or found outside the test cases.
    """

    qa_edit_tab = "issues"
    qa_view_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = get_tracker(project, request)
        bugs = bug_queryset(project).filter(tracker=tracker)
        if request.query_params.get("module"):
            bugs = bugs.filter(module=get_module(project, request.query_params["module"]))
        if request.query_params.get("source") == "exploratory":
            bugs = bugs.filter(test_result__isnull=True)
        if request.query_params.get("status"):
            bugs = bugs.filter(status_id=request.query_params["status"])
        ensure_defect_statuses(tracker)
        prefix = get_qa_settings(project).case_id_prefix
        return Response([serialize_bug(b, prefix, project.identifier) for b in bugs])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        prefix = get_qa_settings(project).case_id_prefix
        serializer = QaBugCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        test_result = None
        if data.get("run_id"):
            run = QaTestRun.objects.filter(project=project, pk=data["run_id"]).first()
            test_result = (
                QaTestResult.objects.filter(run=run, case_id=data["case_id"])
                .select_related("case__service", "run")
                .first()
                if run
                else None
            )
            if test_result is None:
                raise NotFound("This case is not in the test run.")
            if test_result.run.status == QaTestRun.Status.CLOSED:
                return Response(
                    {"error": "This test run is closed. Raise the issue outside the test cases instead."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if QaBug.objects.filter(test_result=test_result).exists():
                return Response({"error": "This failed case already has a bug."}, status=status.HTTP_400_BAD_REQUEST)
            module, service = test_result.run.module, test_result.case.service
            tracker = test_result.run.tracker
        else:
            tracker = get_tracker(project, request)
            module = get_module(project, data["module_id"]) if data.get("module_id") else None
            service = None
            if data.get("service_id"):
                service = QaService.objects.filter(project=project, pk=data["service_id"]).first()
                if service is None or service.tracker_id != tracker.id or (module and service.module_id != module.id):
                    return Response({"service_id": ["This service is not in the module."]}, status=400)
                module = module or service.module

        source_issue, cases, error = work_item_and_cases(project, data, service, test_result)
        if error:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        settings = get_tracker_settings(tracker)
        error = check_lists(project, tracker, data) or check_team(project, data)
        if error:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        # a status other than the default must be one the reporter's teamspace may set
        start_status = None
        if data.get("status_id"):
            start_status = QaDefectStatus.objects.filter(tracker=tracker, pk=data["status_id"]).first()
            if start_status is None:
                return Response({"status_id": ["Choose one of the tracker's defect statuses."]}, status=400)
            if not start_status.is_default:
                require_set(Workflow(project, request.user), start_status)
        severities = options_by_key(tracker, QaOption.Kind.SEVERITY)
        carried = test_result.evidence.count() if test_result is not None and settings.evidence_carry_to_bug else 0
        data["evidence_assets"] = evidence_images(project, data.get("evidence_asset_ids"), settings)
        missing = missing_fields(
            settings,
            data,
            carried + len(data.get("evidence_urls", [])) + len(data["evidence_assets"]),
            {key for key, option in severities.items() if option.needs_evidence},
        )
        if missing:
            return Response(missing, status=status.HTTP_400_BAD_REQUEST)

        bug = create_bug(
            project,
            request.user,
            data,
            tracker=tracker,
            module=module,
            service=service,
            test_result=test_result,
            carry_evidence=settings.evidence_carry_to_bug,
            source_issue=source_issue,
            cases=cases,
        )
        team_ids = sent_team_ids(data)
        if team_ids is None:
            default = default_team(project, tracker, request.user)
            team_ids = [str(default)] if default else []
        if team_ids:
            set_teams(bug, team_ids)
        if not data.get("assignee_ids"):
            assignee_ids = default_assignee_ids(project, source_issue, team_ids, request.user)
            if assignee_ids:
                bug.assignees.set(assignee_ids)
                notify_assigned(bug, assignee_ids, request.user)
        if start_status is not None and start_status.id != bug.status_id:
            change_status(bug, start_status, request.user, "")
        bug = bug_queryset(project).get(pk=bug.pk)
        return Response(serialize_bug(bug, prefix, project.identifier), status=status.HTTP_201_CREATED)


def serialize_history(bug):
    return [
        {
            "id": str(change.id),
            "from_name": change.from_name,
            "to_name": change.to_name,
            "to_color": change.to_status.color if change.to_status else None,
            "note": change.note,
            "actor_id": str(change.created_by_id) if change.created_by_id else None,
            "created_at": change.created_at,
        }
        for change in bug.status_changes.select_related("to_status").order_by("created_at")
    ]


EDITABLE = [
    "description",
    "steps",
    "expected_result",
    "actual_result",
    "severity",
    "priority",
    "labels",
    "found_in_build",
    "environment",
    "caller_name",
    "caller_phone",
    "caller_channel",
    "caller_account",
]


class QaBugDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    """
    One bug with its status history. PATCH changes its details, and/or moves it to another status ({status_id,
    note}) (members). DELETE removes it (project admins, or the QA who reported it).
    """

    qa_edit_tab = "issues"
    qa_view_tab = "issues"

    def _detail(self, project, bug, user):
        data = serialize_bug(bug, get_qa_settings(project).case_id_prefix, project.identifier)
        data["history"] = serialize_history(bug)
        # what this person may do with it, by the tracker's workflow
        workflow = Workflow(project, user)
        data["can_change"] = workflow.can_change(bug.status)
        data["allowed_status_ids"] = workflow.allowed_status_ids(ensure_defect_statuses(bug.tracker), bug.status)
        return data

    def _bug(self, project, bug_id):
        bug = bug_queryset(project).filter(pk=bug_id).first()
        if bug is None:
            raise NotFound("Bug not found.")
        ensure_defect_statuses(bug.tracker)
        return bug

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, bug_id):
        project = get_qa_project(slug, project_id)
        return Response(self._detail(project, self._bug(project, bug_id), request.user))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, bug_id):
        project = get_qa_project(slug, project_id)
        bug = self._bug(project, bug_id)
        serializer = QaBugUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        error = check_lists(project, bug.tracker, data) or check_team(project, data)
        if error:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        new_status = None
        if data.get("status_id"):
            new_status = QaDefectStatus.objects.filter(tracker=bug.tracker, pk=data["status_id"]).first()
            if new_status is None:
                return Response({"status_id": ["Choose one of the tracker's defect statuses."]}, status=400)
        # the workflow: who may change it where it is, and who may move it where it goes
        workflow = Workflow(project, request.user)
        require_change(workflow, bug.status)
        if new_status is not None and new_status.id != bug.status_id:
            require_set(workflow, new_status)
        team_ids = sent_team_ids(data)
        if team_ids is not None:
            set_teams(bug, team_ids)

        fields = [key for key in EDITABLE if key in data]
        for key in fields:
            setattr(bug, key, data[key].strip() if isinstance(data[key], str) else data[key])
        if "name" in data:
            bug.title = data["name"]
            fields.append("title")
        if fields:
            bug.updated_by = request.user
            bug.save(update_fields=[*fields, "updated_by", "updated_at"])
        if "assignee_ids" in data:
            before = {str(i) for i in bug.assignees.values_list("id", flat=True)}
            bug.assignees.set(data["assignee_ids"])
            # the people just added to it are told
            added = [str(i) for i in data["assignee_ids"] if str(i) not in before]
            if added:
                notify_assigned(bug, added, request.user)

        case_updated = False
        note = data.get("note", "")
        if new_status is not None and (new_status.id != bug.status_id or note.strip()):
            case_updated = change_status(bug, new_status, request.user, note)
        bug = bug_queryset(project).get(pk=bug.pk)
        return Response({**self._detail(project, bug, request.user), "case_updated": case_updated})

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, bug_id):
        project = get_qa_project(slug, project_id)
        bug = self._bug(project, bug_id)
        is_admin = ProjectMember.objects.filter(
            project=project, member=request.user, role=ROLE.ADMIN.value, is_active=True
        ).exists()
        if not is_admin and bug.created_by_id != request.user.id:
            return Response({"error": "Only a project admin or the QA who reported it can delete a bug."}, status=403)
        # the failed case is free for a new bug; the bug's evidence goes with it
        QaBug.objects.filter(pk=bug.pk).update(test_result=None, deleted_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)


class QaWorkItemDefectsEndpoint(BaseAPIView):
    """The defects raised from a work item (Add to defect), in every tracker of the project, newest first."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        project = get_qa_project(slug, project_id)
        prefix = get_qa_settings(project).case_id_prefix
        bugs = bug_queryset(project).filter(source_issue_id=issue_id).order_by("-created_at")
        return Response([serialize_bug(b, prefix, project.identifier) for b in bugs])


class QaWorkItemDefectCountsEndpoint(BaseAPIView):
    """
    The defects of each of the project's work items (only those with any): {issue_id: {"own": n, "total": m}}, own
    the ones raised from it, total with those of its sub-work items at any depth.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        from django.db.models import Count

        from plane.db.models import Issue

        project = get_qa_project(slug, project_id)
        own = {
            row["source_issue_id"]: row["count"]
            for row in bug_queryset(project)
            .filter(source_issue_id__isnull=False)
            .order_by()
            .values("source_issue_id")
            .annotate(count=Count("id"))
        }
        totals = dict(own)
        # each work item's defects count for every parent above it: a level of parents per query
        frontier = {issue_id: count for issue_id, count in own.items()}
        for _ in range(MAX_PARENT_DEPTH):
            if not frontier:
                break
            parents = Issue.issue_objects.filter(id__in=frontier, parent_id__isnull=False).values_list(
                "id", "parent_id"
            )
            following = {}
            for issue_id, parent_id in parents:
                following[parent_id] = following.get(parent_id, 0) + frontier[issue_id]
            for parent_id, count in following.items():
                totals[parent_id] = totals.get(parent_id, 0) + count
            frontier = following
        return Response(
            {str(issue_id): {"own": own.get(issue_id, 0), "total": total} for issue_id, total in totals.items()}
        )
