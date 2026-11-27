"""
Missed deadlines in the app: the Approvals page (cases waiting on me, my delays, decided by me, all cases, due date
changes), a case with its history, justifying and deciding, a work item's deadline panel, the workspace setting, the
metrics and the CSV export. See plane.utils.deadlines.
"""

# Python imports
import csv
import io

# Django imports
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    DelayDecision,
    Issue,
    OPEN_CASE_STATUSES,
    WorkItemDeadline,
    Workspace,
    WorkspaceDeadlineSetting,
)
from plane.utils.deadlines import access, cases, history, roles
from plane.utils.deadlines.metrics import deadline_metrics, organization_overview
from plane.utils.deadlines.serialize import CATEGORY_OPTIONS, serialize_case
from plane.utils.deadlines.settings import setting_for

from .. import BaseAPIView

MEMBERS = [ROLE.ADMIN, ROLE.MEMBER]
PAGE_SIZE = 200


def _setting_data(setting):
    return {
        "enabled": setting.enabled,
        "enabled_at": setting.enabled_at,
        "grace_days": setting.grace_days,
        "step_days": setting.step_days,
    }


class DeadlineSettingEndpoint(BaseAPIView):
    """Deadline approvals for the workspace: everyone reads it (the app hides what's off); admins change it."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(_setting_data(setting_for(workspace.id)), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        setting, _ = WorkspaceDeadlineSetting.objects.get_or_create(workspace=workspace)
        data = request.data
        if "enabled" in data:
            if not isinstance(data["enabled"], bool):
                return Response({"error": "enabled must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
            if data["enabled"] and not setting.enabled:
                # only deadlines missed from now on open cases
                setting.enabled_at = timezone.now()
            setting.enabled = data["enabled"]
        for field, low, high in (("grace_days", 0, 30), ("step_days", 1, 30)):
            if field in data:
                value = data[field]
                if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                    return Response(
                        {"error": f"{field} must be a whole number from {low} to {high}."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                setattr(setting, field, value)
        setting.save()
        return Response(_setting_data(setting), status=status.HTTP_200_OK)


class ApprovalsSummaryEndpoint(BaseAPIView):
    """Whether to show Approvals in the sidebar, and its counts."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        setting = setting_for(workspace.id)
        user_id = request.user.id
        has_cases = DelayCase.objects.filter(workspace=workspace, developer_id=user_id).exists()
        is_admin = roles.is_workspace_admin(workspace.id, user_id)
        approver = access.holds_approver_role(workspace.id, user_id)
        waiting = access.waiting_on(workspace.id, user_id).count()
        to_justify = DelayCase.objects.filter(
            workspace=workspace, developer_id=user_id, status="awaiting_justification"
        ).count()
        changes = len(access.pending_changes_for(workspace.id, user_id)) if approver else 0
        return Response(
            {
                "enabled": setting.enabled,
                # workspace admins always (they switch it on); while off, nobody else unless they have a case
                "show": has_cases or (setting.enabled and approver) or is_admin,
                "is_admin": is_admin,
                "waiting_on_me": waiting,
                "to_justify": to_justify,
                "deadline_changes": changes,
                "badge": waiting + to_justify + changes,
                "can_see_all": access.can_see_all(workspace.id, user_id),
                "is_approver": approver,
                "categories": CATEGORY_OPTIONS,
            },
            status=status.HTTP_200_OK,
        )


class DelayCaseListEndpoint(BaseAPIView):
    """The Approvals page's tabs: waiting (on me), mine, decided (by me), all."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        user_id = request.user.id
        tab = request.query_params.get("tab", "waiting")
        if tab == "waiting":
            queryset = access.waiting_on(workspace.id, user_id).order_by("step_started_at")
        elif tab == "mine":
            queryset = DelayCase.objects.filter(workspace=workspace, developer_id=user_id).order_by("-created_at")
        elif tab == "decided":
            queryset = access.decided_by(workspace.id, user_id).filter(workspace=workspace).order_by("-updated_at")
        elif tab == "all":
            if not access.can_see_all(workspace.id, user_id):
                return Response({"error": "Only admins, directors and CTOs see all cases."}, status=403)
            queryset = access.visible_cases(workspace.id, user_id).order_by("-created_at")
            params = request.query_params
            if params.get("project_id"):
                queryset = queryset.filter(project_id=params["project_id"])
            if params.get("developer_id"):
                queryset = queryset.filter(developer_id=params["developer_id"])
            if params.get("status") == "open":
                queryset = queryset.filter(status__in=OPEN_CASE_STATUSES)
            elif params.get("status"):
                queryset = queryset.filter(status=params["status"])
            if params.get("from"):
                queryset = queryset.filter(missed_date__gte=params["from"])
            if params.get("to"):
                queryset = queryset.filter(missed_date__lte=params["to"])
        else:
            return Response({"error": "Unknown tab."}, status=status.HTTP_400_BAD_REQUEST)
        rows = [serialize_case(case, request.user) for case in queryset[:PAGE_SIZE]]
        return Response({"cases": rows}, status=status.HTTP_200_OK)


def _visible_case(workspace, user, case_id):
    return access.visible_cases(workspace.id, user.id).filter(pk=case_id).first()


class DelayCaseDetailEndpoint(BaseAPIView):
    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug, case_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        case = _visible_case(workspace, request.user, case_id)
        if case is None:
            return Response({"error": "Case not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(serialize_case(case, request.user, with_history=True), status=status.HTTP_200_OK)


class DelayCaseSubmitEndpoint(BaseAPIView):
    @allow_permission(MEMBERS, level="WORKSPACE")
    def post(self, request, slug, case_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        case = _visible_case(workspace, request.user, case_id)
        if case is None:
            return Response({"error": "Case not found."}, status=status.HTTP_404_NOT_FOUND)
        error = cases.submit(case, request.user, request.data.get("justification"), request.data.get("category"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        case.refresh_from_db()
        return Response(serialize_case(case, request.user, with_history=True), status=status.HTTP_200_OK)


class DelayCaseDecideEndpoint(BaseAPIView):
    @allow_permission(MEMBERS, level="WORKSPACE")
    def post(self, request, slug, case_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        case = _visible_case(workspace, request.user, case_id)
        if case is None:
            return Response({"error": "Case not found."}, status=status.HTTP_404_NOT_FOUND)
        error = cases.decide(case, request.user, request.data.get("decision"), request.data.get("comment"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        case.refresh_from_db()
        return Response(serialize_case(case, request.user, with_history=True), status=status.HTTP_200_OK)


class DeadlineChangeListEndpoint(BaseAPIView):
    """Due date changes waiting for the person's approval."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        changes = access.pending_changes_for(workspace.id, request.user.id)
        return Response(
            {"changes": [history.serialize_change(change) for change in changes[:PAGE_SIZE]]},
            status=status.HTTP_200_OK,
        )


class DeadlineChangeDecideEndpoint(BaseAPIView):
    @allow_permission(MEMBERS, level="WORKSPACE")
    def post(self, request, slug, change_id):
        workspace = get_object_or_404(Workspace, slug=slug)
        change = get_object_or_404(WorkItemDeadline, pk=change_id, workspace=workspace)
        decision = request.data.get("decision")
        if decision not in ("approve", "reject"):
            return Response({"error": "Choose approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        if str(change.requested_by_id) == str(request.user.id):
            return Response({"error": "Nobody approves their own due date change."}, status=400)
        error = history.decide_deadline_change(change, request.user, decision == "approve", request.data.get("comment"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        change.refresh_from_db()
        return Response(history.serialize_change(change), status=status.HTTP_200_OK)


class WorkItemDeadlineEndpoint(BaseAPIView):
    """A work item's deadline panel: its approved deadline, the due date history and its delay cases."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        issue = get_object_or_404(Issue.all_objects, pk=issue_id, project_id=project_id, workspace__slug=slug)
        setting = setting_for(issue.workspace_id)
        changes = (
            WorkItemDeadline.objects.filter(issue=issue)
            .select_related("requested_by", "decided_by")
            .order_by("created_at")
        )
        visible = access.visible_cases(issue.workspace_id, request.user.id).filter(issue=issue).order_by("-created_at")
        can_approve = roles.can_approve_deadlines(issue.workspace_id, issue.project_id, request.user.id)
        return Response(
            {
                "enabled": setting.enabled,
                "approved_deadline": history.approved_deadline(issue),
                "target_date": issue.target_date,
                "can_approve_deadlines": can_approve,
                "changes": [
                    {
                        **history.serialize_change(change),
                        "can_decide": can_approve
                        and change.status == DeadlineChangeStatus.PENDING
                        and str(change.requested_by_id) != str(request.user.id),
                    }
                    for change in changes
                ],
                "cases": [serialize_case(case, request.user, with_history=True) for case in visible],
                "categories": CATEGORY_OPTIONS,
            },
            status=status.HTTP_200_OK,
        )


class DeadlineMetricsEndpoint(BaseAPIView):
    """The dashboard's deadline metrics and organisation cards."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        user_id = request.user.id
        if not access.can_see_all(workspace.id, user_id):
            return Response({"error": "Only admins, directors and CTOs see these metrics."}, status=403)
        project_ids = None
        if not access.oversees_everything(workspace.id, user_id):
            project_ids = access.overseen_project_ids(workspace.id, user_id)
        return Response(
            {
                "enabled": setting_for(workspace.id).enabled,
                "metrics": deadline_metrics(workspace.id, project_ids),
                "organization": organization_overview(workspace.id),
            },
            status=status.HTTP_200_OK,
        )


class DelayCaseExportEndpoint(BaseAPIView):
    """Every visible case and every decision on it, as CSV (for audits)."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not access.can_see_all(workspace.id, request.user.id):
            return Response({"error": "Only admins, directors and CTOs export cases."}, status=403)
        visible = access.visible_cases(workspace.id, request.user.id)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "Case",
                "Work item",
                "Title",
                "Developer",
                "Missed deadline",
                "Case status",
                "Days late",
                "When",
                "Step",
                "Decision",
                "By",
                "Acting as",
                "Comment",
                "Justification",
                "Category",
            ]
        )
        decisions = (
            DelayDecision.objects.filter(case__in=visible)
            .select_related("case")
            .order_by("case__created_at", "created_at")
        )
        for row in decisions.iterator(chunk_size=500):
            case = row.case
            writer.writerow(
                [
                    str(case.id),
                    case.issue_identifier,
                    case.issue_name,
                    case.developer_name,
                    case.missed_date.isoformat(),
                    case.status,
                    case.days_late,
                    timezone.localtime(row.created_at).strftime("%Y-%m-%d %H:%M"),
                    roles.ROLE_LABELS.get(row.step, row.step),
                    row.decision,
                    row.actor_name,
                    roles.ROLE_LABELS.get(row.acting_as, row.acting_as),
                    row.comment,
                    row.justification,
                    row.category,
                ]
            )
        response = HttpResponse(buffer.getvalue(), content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="delay-cases-{timezone.localdate().isoformat()}.csv"'
        return response
