"""
Missed deadlines in the app: the Approvals page (cases waiting on me, my delays, decided by me, all cases, due date
changes), a case with its history, justifying and deciding, a work item's deadline panel, the workspace setting, the
metrics and the CSV export. See plane.utils.deadlines.
"""

# Python imports
from datetime import datetime

# Django imports

from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    DelayCaseStatus,
    DeadlineChangeStatus,
    DelayCase,
    Issue,
    OPEN_CASE_STATUSES,
    WorkItemDeadline,
    Workspace,
)
from plane.utils.deadlines import access, cases, export, history, roles
from plane.utils.deadlines.metrics import deadline_metrics, organization_overview
from plane.utils.deadlines.handoff import awaiting_dates, can_set_dates, send_back_target, stretch_summary
from plane.utils.deadlines.on_hold import deadline_after_holds, is_on_hold
from plane.utils.deadlines.serialize import CATEGORY_OPTIONS, serialize_case
from plane.utils.deadlines.settings import setting_for

from .. import BaseAPIView

MEMBERS = [ROLE.ADMIN, ROLE.MEMBER]
PAGE_SIZE = 200
# the Approvals list comes a page at a time
CASES_PER_PAGE = 25
MAX_CASES_PER_PAGE = 100


def _setting_data(setting):
    # always on: enabled_at is when this workspace's deadlines started to count
    return {
        "enabled": True,
        "enabled_at": setting.enabled_at,
        "step_days": setting.step_days,
        "rework_days": setting.rework_days,
        "others_can_send_back": setting.others_can_send_back,
        "days_off": setting.days_off or [],
        "default_due_time": setting.default_due_time.strftime("%H:%M") if setting.default_due_time else None,
        "idle_alert_time": setting.idle_alert_time.strftime("%H:%M") if setting.idle_alert_time else None,
    }


# how many days off a workspace keeps, and how long one range may be
MAX_DAYS_OFF = 200
MAX_DAYS_OFF_RANGE = 366


def _clean_days_off(value):
    """The days off sent, as sorted {from, to} entries (to is from for a single day): (list, None) or (None, error)."""
    if not isinstance(value, list) or len(value) > MAX_DAYS_OFF:
        return None, f"days_off must be a list of at most {MAX_DAYS_OFF} days or ranges."
    cleaned = {}
    for entry in value:
        if not isinstance(entry, dict):
            return None, "Each day off is {from, to}."
        first = history._as_date(entry.get("from"))
        last = history._as_date(entry.get("to") or entry.get("from"))
        if first is None or last is None:
            return None, "Each day off needs a date."
        if last < first:
            return None, "A range of days off ends after it starts."
        if (last - first).days >= MAX_DAYS_OFF_RANGE:
            return None, f"A range of days off is at most {MAX_DAYS_OFF_RANGE} days."
        cleaned[(first, last)] = {"from": first.isoformat(), "to": last.isoformat()}
    return [cleaned[key] for key in sorted(cleaned)], None


class DeadlineSettingEndpoint(BaseAPIView):
    """Deadline approvals for the workspace (always on): everyone reads it; admins set each step's time."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        return Response(_setting_data(setting_for(workspace.id)), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        setting = setting_for(workspace.id)
        data = request.data
        if "others_can_send_back" in data:
            if not isinstance(data["others_can_send_back"], bool):
                return Response(
                    {"error": "others_can_send_back must be true or false."}, status=status.HTTP_400_BAD_REQUEST
                )
            setting.others_can_send_back = data["others_can_send_back"]
        if "default_due_time" in data:
            try:
                setting.default_due_time = datetime.strptime(str(data["default_due_time"])[:5], "%H:%M").time()
            except ValueError:
                return Response({"error": "The default due time is HH:MM."}, status=status.HTTP_400_BAD_REQUEST)
        if "idle_alert_time" in data:
            try:
                setting.idle_alert_time = datetime.strptime(str(data["idle_alert_time"])[:5], "%H:%M").time()
            except ValueError:
                return Response({"error": "The idle alert time is HH:MM."}, status=status.HTTP_400_BAD_REQUEST)
        if "days_off" in data:
            days_off, error = _clean_days_off(data["days_off"])
            if error:
                return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
            setting.days_off = days_off
        for field, low, high in (("step_days", 1, 30), ("rework_days", 1, 30)):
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
        user_id = request.user.id
        has_cases = access.on_live_work(DelayCase.objects.filter(workspace=workspace, developer_id=user_id)).exists()
        is_admin = roles.is_workspace_admin(workspace.id, user_id)
        approver = access.holds_approver_role(workspace.id, user_id)
        # the ids too: the app hides a tab's count once its person has seen those items
        waiting_ids = [str(pk) for pk in access.waiting_on(workspace.id, user_id).values_list("id", flat=True)]
        to_justify_ids = [
            str(pk)
            for pk in access.on_live_work(
                DelayCase.objects.filter(workspace=workspace, developer_id=user_id, status="awaiting_justification")
            ).values_list("id", flat=True)
        ]
        # every open delay of theirs, whoever it waits on (the My delays tab's count)
        my_open = access.on_live_work(
            DelayCase.objects.filter(workspace=workspace, developer_id=user_id, status__in=OPEN_CASE_STATUSES)
        ).count()
        # due date changes are part of the cases now (a date is proposed in the justification)
        change_ids = []
        waiting, to_justify, changes = len(waiting_ids), len(to_justify_ids), len(change_ids)
        return Response(
            {
                "enabled": True,
                # the people with a case, those who approve, and workspace admins
                "show": has_cases or approver or is_admin,
                "is_admin": is_admin,
                "waiting_on_me": waiting,
                "to_justify": to_justify,
                "my_open": my_open,
                "deadline_changes": changes,
                "badge": waiting + to_justify + changes,
                "waiting_on_me_ids": waiting_ids,
                "to_justify_ids": to_justify_ids,
                "deadline_change_ids": change_ids,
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
        params = request.query_params
        if tab == "waiting":
            queryset = access.waiting_on(workspace.id, user_id).order_by("step_started_at")
        elif tab == "mine":
            queryset = access.on_live_work(
                DelayCase.objects.filter(workspace=workspace, developer_id=user_id)
            ).order_by("-created_at")
        elif tab == "decided":
            queryset = access.decided_by(workspace.id, user_id).filter(workspace=workspace).order_by("-updated_at")
        elif tab == "all":
            if not access.can_see_all(workspace.id, user_id):
                return Response({"error": "Only admins, directors and CTOs see all cases."}, status=403)
            queryset = access.visible_cases(workspace.id, user_id).order_by("-created_at")
        else:
            return Response({"error": "Unknown tab."}, status=status.HTTP_400_BAD_REQUEST)
        # every tab, each a comma separated list (any of them): projects, developers, statuses ("open" for every step
        # still open), the time limit (past or within), and a range of missed due dates
        try:
            project_ids = _uuid_list(params.get("project_id"))
            developer_ids = _uuid_list(params.get("developer_id"))
        except ValueError:
            return Response({"error": "Filter by ids."}, status=status.HTTP_400_BAD_REQUEST)
        if project_ids:
            queryset = queryset.filter(project_id__in=project_ids)
        if developer_ids:
            queryset = queryset.filter(developer_id__in=developer_ids)
        wanted = set(_list(params.get("status")))
        if wanted:
            statuses = {value for value in wanted if value in DelayCaseStatus.values}
            if "open" in wanted:
                statuses |= set(OPEN_CASE_STATUSES)
            # "any" (or nothing known) is every status
            if statuses:
                queryset = queryset.filter(status__in=statuses)
        limits = set(_list(params.get("time_limit")))
        if limits and limits != {"past", "within"}:
            past = Q(status__in=OPEN_CASE_STATUSES, step_due_at__lt=timezone.now())
            queryset = (
                queryset.filter(past)
                if "past" in limits
                else queryset.filter(status__in=OPEN_CASE_STATUSES).exclude(past)
            )
        for field, lookup in (("from", "missed_date__gte"), ("to", "missed_date__lte")):
            value = history._as_date(params.get(field)) if params.get(field) else None
            if value is not None:
                queryset = queryset.filter(**{lookup: value})
        per_page = _positive_int(params.get("per_page"), CASES_PER_PAGE, MAX_CASES_PER_PAGE)
        total = queryset.count()
        pages = max(1, -(-total // per_page))
        # a page past the end (the list shrank since) shows the last one
        page = min(_positive_int(params.get("page"), 1), pages)
        start = (page - 1) * per_page
        rows = [serialize_case(case, request.user) for case in queryset[start : start + per_page]]
        return Response(
            {"cases": rows, "total": total, "page": page, "per_page": per_page, "pages": pages},
            status=status.HTTP_200_OK,
        )


def _list(value):
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _uuid_list(value):
    from uuid import UUID

    return [str(UUID(item)) for item in _list(value)]


def _positive_int(value, default, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if number < 1:
        return default
    return min(number, maximum) if maximum else number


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
        error = cases.submit(
            case,
            request.user,
            request.data.get("justification"),
            request.data.get("category"),
            request.data.get("requested_date"),
        )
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
        error = cases.decide(
            case, request.user, request.data.get("decision"), request.data.get("comment"), request.data.get("date")
        )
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
        lock = history.current_lock(issue.pk)
        return Response(
            {
                "enabled": True,
                "is_overdue": _overdue_deadline(issue, setting) is not None,
                # its state can't move for this person until Approvals decides its delay
                "state_locked": roles.level_of(issue.workspace_id, issue.project_id, request.user.id)
                < roles.LEVEL_DIRECTOR
                and history.late_and_undecided(issue),
                # who set the current due date, when only their rank (or above) may change it
                "locked_by": (
                    {
                        "id": str((lock.decided_by_id or lock.requested_by_id) or ""),
                        "name": roles.display_name(lock.decided_by or lock.requested_by),
                        "rank": roles.LEVEL_LABELS[lock.level],
                        "can_change": roles.level_of(issue.workspace_id, issue.project_id, request.user.id)
                        >= lock.level,
                    }
                    if lock is not None and lock.level > roles.LEVEL_MEMBER
                    else None
                ),
                # the person can ask for a new date now (an overdue work item of theirs without an open case)
                "can_request": _request_refusal(issue, request.user, setting) is None,
                "approved_deadline": history.approved_deadline(issue),
                # the approved deadline moved on by the days the work item was on hold
                "deadline_after_holds": deadline_after_holds(issue, history.approved_deadline(issue)),
                "is_on_hold": is_on_hold(issue),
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
                # its hand-overs, send-backs and resumes, and how many times it was sent back
                **stretch_summary(issue),
                # the state the viewer can send it back to (its last hand-over's), for the Send back button
                "send_back_to": send_back_target(request.user, issue),
                # sent back: its start and due date wait for the people reworking it
                "dates_needed": awaiting_dates(issue),
                "can_set_dates": awaiting_dates(issue) and can_set_dates(request.user, issue),
                # the item's open case anyone may look at (to open it from the overdue banner)
                "open_case_id": next(
                    (
                        str(case_id)
                        for case_id in visible.filter(status__in=OPEN_CASE_STATUSES).values_list("id", flat=True)
                    ),
                    None,
                ),
                "categories": CATEGORY_OPTIONS,
            },
            status=status.HTTP_200_OK,
        )


def _overdue_deadline(issue, setting):
    """The approved deadline an open work item is past (the day after it, or once its due time is past), or None."""
    if issue.state_id and issue.state.group in ("completed", "cancelled"):
        return None
    # on hold it isn't late; the days it was on hold move its deadline on
    if is_on_hold(issue):
        return None
    deadline = deadline_after_holds(issue, history.approved_deadline(issue))
    # late the day after it, or on the day once its due time is past
    if not history.past_due(issue, deadline):
        return None
    return deadline


def _request_refusal(issue, user, setting):
    """Why the person can't ask for a new date on this work item now, or None when they can."""
    # its assignees ask; a work item nobody is assigned to, its creator
    assigned = issue.assignees.filter(issue_assignee__deleted_at__isnull=True)
    if not assigned.filter(pk=user.pk).exists() and (assigned.exists() or issue.created_by_id != user.pk):
        return "Only its assignees (or its creator, when nobody is assigned) ask for a new date."
    if _overdue_deadline(issue, setting) is None:
        return "This work item isn't overdue."
    if DelayCase.objects.filter(
        issue=issue, developer=user, status__in=(*OPEN_CASE_STATUSES, DelayCaseStatus.REJECTED)
    ).exists():
        # an open case, or a rejected one they resubmit instead of starting over
        return "You already have a case for it."
    return None


class WorkItemDeadlineRequestEndpoint(BaseAPIView):
    """An assignee of an overdue work item opens their case now (instead of waiting for the daily check)."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        issue = get_object_or_404(
            Issue.issue_objects.select_related("state", "project"),
            pk=issue_id,
            project_id=project_id,
            workspace__slug=slug,
        )
        setting = setting_for(issue.workspace_id)
        open_case = DelayCase.objects.filter(
            issue=issue, developer=request.user, status__in=(*OPEN_CASE_STATUSES, DelayCaseStatus.REJECTED)
        ).first()
        if open_case is not None:
            return Response({"case_id": str(open_case.id)}, status=status.HTTP_200_OK)
        refusal = _request_refusal(issue, request.user, setting)
        if refusal:
            return Response({"error": refusal}, status=status.HTTP_400_BAD_REQUEST)
        case, _ = cases.open_case(issue, request.user, _overdue_deadline(issue, setting), setting)
        return Response({"case_id": str(case.id)}, status=status.HTTP_201_CREATED)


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
                "enabled": True,
                "metrics": deadline_metrics(workspace.id, project_ids),
                "organization": organization_overview(workspace.id),
            },
            status=status.HTTP_200_OK,
        )


class DelayCaseExportEndpoint(BaseAPIView):
    """Every visible case and its history for audits: CSV (one row per decision) or Excel (?file=xlsx)."""

    @allow_permission(MEMBERS, level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        if not access.can_see_all(workspace.id, request.user.id):
            return Response({"error": "Only admins, directors and CTOs export cases."}, status=403)
        visible = access.visible_cases(workspace.id, request.user.id)
        name = f"delay-cases-{timezone.localdate().isoformat()}"
        # not ?format=: DRF reads that as the renderer to use
        if request.query_params.get("file") == "xlsx":
            response = HttpResponse(
                export.to_xlsx(visible, f"{workspace.name} delay cases"),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            response["Content-Disposition"] = f'attachment; filename="{name}.xlsx"'
            return response
        response = HttpResponse(export.to_csv(visible), content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
        return response
