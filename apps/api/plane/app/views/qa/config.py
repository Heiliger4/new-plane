"""
What a workspace sets for QA in all its projects (Workspace settings → QA testing): its rules, result values and
defect statuses. Workspace members read them, workspace admins change them.
"""

# Python imports
import re
import uuid

# Django imports
from django.db import transaction
from django.db.models import Count
from rest_framework.exceptions import NotFound, ValidationError

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.qa import (
    QaDefectStatusSerializer,
    QaOptionSerializer,
    QaOrderSerializer,
    QaTrackerSerializer,
    QaResultValueSerializer,
    QaWorkspaceSettingsSerializer,
)
from plane.db.models import (
    GlobalTeam,
    QaBug,
    QaDefectStatus,
    QaOption,
    QaResultValue,
    QaService,
    QaTestCase,
    QaTestResult,
    QaTracker,
    Workspace,
)
from plane.qa.config import (
    ensure_defect_statuses,
    ensure_options,
    ensure_result_values,
    ensure_trackers,
    get_tracker_settings,
)
from plane.qa.access import clean_permissions
from plane.qa.workflow import clean_team_ids
from plane.qa.results import PROTECTED

from .. import BaseAPIView
from .helpers import serialize_tracker


def get_workspace(slug):
    workspace = Workspace.objects.filter(slug=slug).first()
    if workspace is None:
        raise NotFound("Workspace not found.")
    return workspace


def workspace_tracker(workspace, request):
    """The tracker a request edits: ?tracker= or the body's tracker_id (an id or a key); else the first tracker."""
    data = getattr(request, "data", None)
    wanted = request.query_params.get("tracker") or (data.get("tracker_id") if hasattr(data, "get") else None)
    trackers = ensure_trackers(workspace.id)
    if not wanted:
        return trackers[0]
    match = next((t for t in trackers if str(t.id) == str(wanted) or t.key == wanted), None)
    if match is None:
        raise NotFound("Tracker not found.")
    return match


def serialize_result_value(value, usage):
    return {
        "id": str(value.id),
        "key": value.key,
        "label": value.label,
        "description": value.description,
        "counts_as": value.counts_as,
        "tone": value.tone,
        "shortcut": value.shortcut,
        "sort_order": value.sort_order,
        # protected values cannot be deleted nor count as something else
        "protected": value.key in PROTECTED,
        "usage": usage.get(value.key, 0),
    }


def serialize_defect_status(item, usage):
    return {
        "id": str(item.id),
        "name": item.name,
        "description": item.description,
        "kind": item.kind,
        "color": item.color,
        "is_default": item.is_default,
        "sort_order": item.sort_order,
        "usage": usage.get(item.id, 0),
        # the workflow: the teamspaces it is for (who moves issues to it), and who changes issues at it
        "set_team_ids": list(item.set_team_ids or []),
        "edit_team_ids": list(item.edit_team_ids or []),
    }


def _result_usage(tracker):
    rows = QaTestResult.objects.filter(run__tracker=tracker).values("result").annotate(n=Count("id"))
    return {row["result"]: row["n"] for row in rows}


def _status_usage(tracker):
    rows = QaBug.objects.filter(tracker=tracker, status__isnull=False).values("status_id").annotate(n=Count("id"))
    return {row["status_id"]: row["n"] for row in rows}


def _result_values_response(tracker):
    usage = _result_usage(tracker)
    return [serialize_result_value(v, usage) for v in ensure_result_values(tracker)]


def _statuses_response(tracker):
    usage = _status_usage(tracker)
    return [serialize_defect_status(s, usage) for s in ensure_defect_statuses(tracker)]


def _clash(values, exclude_id, label, shortcut):
    """An error when another result value has this name or shortcut."""
    errors = {}
    for other in values:
        if other.id == exclude_id:
            continue
        if label is not None and other.label.lower() == label.lower():
            errors["label"] = [f"{other.label} already exists."]
        if shortcut and other.shortcut == shortcut:
            errors["shortcut"] = [f"{other.label} already uses the key {shortcut.upper()}."]
    return errors


def _new_key(label, taken):
    base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:24] or "result"
    key, n = base, 2
    while key in taken:
        key = f"{base[:24]}_{n}"
        n += 1
    return key


def _reorder(model, tracker, ids):
    items = {item.id: item for item in model.objects.filter(tracker=tracker)}
    if set(ids) != set(items):
        return False
    for index, item_id in enumerate(ids):
        items[item_id].sort_order = (index + 1) * 1000
    model.objects.bulk_update(items.values(), ["sort_order"])
    return True


class QaResultValueEndpoint(BaseAPIView):
    """The result values a QA can record, in order, with how many results use each one."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        return Response(_result_values_response(tracker))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        values = ensure_result_values(tracker)
        serializer = QaResultValueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        errors = _clash(values, None, data["label"], data.get("shortcut", ""))
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        QaResultValue.objects.create(
            workspace=workspace,
            tracker=tracker,
            key=_new_key(data["label"], {v.key for v in values}),
            sort_order=max((v.sort_order for v in values), default=0) + 1000,
            created_by=request.user,
            **data,
        )
        return Response(_result_values_response(tracker), status=status.HTTP_201_CREATED)


class QaResultValueDetailEndpoint(BaseAPIView):
    def _value(self, workspace, value_id):
        return QaResultValue.objects.filter(workspace=workspace, pk=value_id).first()

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, value_id):
        workspace = get_workspace(slug)
        value = self._value(workspace, value_id)
        if value is None:
            return Response({"error": "Result value not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = value.tracker
        serializer = QaResultValueSerializer(value, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if value.key in PROTECTED and data.get("counts_as", value.counts_as) != value.counts_as:
            return Response(
                {"counts_as": [f"{value.label} always counts as {value.get_counts_as_display()}."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        errors = _clash(ensure_result_values(tracker), value.id, data.get("label"), data.get("shortcut"))
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=request.user)
        return Response(_result_values_response(tracker))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, value_id):
        """
        Delete a result value. When results use it, ?replace_with=<key> names the value they change to, in every
        run of every project (closed runs too).
        """
        workspace = get_workspace(slug)
        value = self._value(workspace, value_id)
        if value is None:
            return Response({"error": "Result value not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = value.tracker
        if value.key in PROTECTED:
            return Response(
                {"error": f"{value.label} cannot be deleted: test runs rely on it. You can rename it."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        results = QaTestResult.objects.filter(run__tracker=tracker, result=value.key)
        in_use = results.count()
        replace_with = request.query_params.get("replace_with", "")
        if in_use:
            if not replace_with:
                return Response(
                    {
                        "error": f"{in_use} results use {value.label}. Choose the value they change to.",
                        "in_use": in_use,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if (
                replace_with == value.key
                or not QaResultValue.objects.filter(tracker=tracker, key=replace_with).exists()
            ):
                return Response({"replace_with": ["Choose another result value."]}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            if in_use:
                results.update(result=replace_with)
            QaResultValue.all_objects.filter(pk=value.pk).delete()
        return Response(_result_values_response(tracker))


class QaResultValueOrderEndpoint(BaseAPIView):
    """Put the result values in a new order: {"ids": [every value's id, in order]}."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        ensure_result_values(tracker)
        serializer = QaOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not _reorder(QaResultValue, tracker, serializer.validated_data["ids"]):
            return Response({"ids": ["Send every result value once."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_result_values_response(tracker))


def _workflow_fields(workspace, request):
    """The body's workflow fields (set_team_ids, edit_team_ids), checked; only those sent."""
    data = request.data if hasattr(request.data, "get") else {}
    fields = {}
    try:
        for key in ("set_team_ids", "edit_team_ids"):
            if key in data:
                fields[key] = clean_team_ids(data[key], workspace.id, key)
    except ValueError as error:
        raise ValidationError({"workflow": [str(error)]}) from None
    return fields


class QaDefectStatusEndpoint(BaseAPIView):
    """The steps of a defect's life, in order, with how many defects are at each one."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        return Response(_statuses_response(tracker))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        statuses = ensure_defect_statuses(tracker)
        serializer = QaDefectStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = {**serializer.validated_data, **_workflow_fields(workspace, request)}
        if any(s.name.lower() == data["name"].lower() for s in statuses):
            return Response({"name": [f"{data['name']} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            if data.get("is_default"):
                QaDefectStatus.objects.filter(tracker=tracker).update(is_default=False)
            QaDefectStatus.objects.create(
                workspace=workspace,
                tracker=tracker,
                sort_order=max((s.sort_order for s in statuses), default=0) + 1000,
                created_by=request.user,
                **data,
            )
        return Response(_statuses_response(tracker), status=status.HTTP_201_CREATED)


class QaDefectStatusDetailEndpoint(BaseAPIView):
    def _status(self, workspace, status_id):
        return QaDefectStatus.objects.filter(workspace=workspace, pk=status_id).first()

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, status_id):
        workspace = get_workspace(slug)
        item = self._status(workspace, status_id)
        if item is None:
            return Response({"error": "Status not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = item.tracker
        serializer = QaDefectStatusSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        name = data.get("name")
        if name and QaDefectStatus.objects.filter(tracker=tracker, name__iexact=name).exclude(pk=item.pk).exists():
            return Response({"name": [f"{name} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        if data.get("is_default") is False and item.is_default:
            return Response(
                {"is_default": ["Make another status the default instead."]}, status=status.HTTP_400_BAD_REQUEST
            )
        workflow = _workflow_fields(workspace, request)
        with transaction.atomic():
            if data.get("is_default"):
                QaDefectStatus.objects.filter(tracker=tracker).exclude(pk=item.pk).update(is_default=False)
            serializer.save(updated_by=request.user, **workflow)
        return Response(_statuses_response(tracker))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, status_id):
        """
        Delete a status. When defects are at it, ?replace_with=<status id> names the status they move to. Deleting
        the default makes the replacement (or the first status left) the default.
        """
        workspace = get_workspace(slug)
        item = self._status(workspace, status_id)
        if item is None:
            return Response({"error": "Status not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = item.tracker
        others = list(QaDefectStatus.objects.filter(tracker=tracker).exclude(pk=item.pk))
        if not others:
            return Response({"error": "Keep at least one status."}, status=status.HTTP_400_BAD_REQUEST)
        bugs = QaBug.objects.filter(tracker=tracker, status=item)
        in_use = bugs.count()
        replacement = None
        replace_with = request.query_params.get("replace_with", "")
        if replace_with:
            replacement = next((s for s in others if str(s.id) == replace_with), None)
            if replacement is None:
                return Response({"replace_with": ["Choose another status."]}, status=status.HTTP_400_BAD_REQUEST)
        elif in_use:
            return Response(
                {"error": f"{in_use} defects are {item.name}. Choose the status they move to.", "in_use": in_use},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            if replacement is not None:
                bugs.update(status=replacement)
            if item.is_default:
                new_default = replacement or others[0]
                QaDefectStatus.objects.filter(pk=new_default.pk).update(is_default=True)
            QaDefectStatus.all_objects.filter(pk=item.pk).delete()
        return Response(_statuses_response(tracker))


class QaDefectStatusOrderEndpoint(BaseAPIView):
    """Put the statuses in a new order: {"ids": [every status id, in order]}."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        ensure_defect_statuses(tracker)
        serializer = QaOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not _reorder(QaDefectStatus, tracker, serializer.validated_data["ids"]):
            return Response({"ids": ["Send every status once."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_statuses_response(tracker))


class QaWorkspaceSettingsEndpoint(BaseAPIView):
    """The workspace's QA rules: bug fields, evidence and time tracking, for all its projects."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        return Response(QaWorkspaceSettingsSerializer(get_tracker_settings(tracker)).data)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        serializer = QaWorkspaceSettingsSerializer(get_tracker_settings(tracker), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)


def serialize_option(option, usage):
    return {
        "id": str(option.id),
        "kind": option.kind,
        "key": option.key,
        "name": option.name,
        "color": option.color,
        "sort_order": option.sort_order,
        "needs_evidence": option.needs_evidence,
        "issue_priority": option.issue_priority,
        "usage": usage.get(option.key, 0),
    }


def _option_usage(tracker, kind):
    """How many cases and bugs use each key of a list (labels are copied into projects, so not counted)."""
    usage = {}
    if kind == QaOption.Kind.SEVERITY:
        for row in QaTestCase.objects.filter(service__tracker=tracker).values("category").annotate(n=Count("id")):
            usage[row["category"]] = usage.get(row["category"], 0) + row["n"]
        for row in QaBug.objects.filter(tracker=tracker).values("severity").annotate(n=Count("id")):
            usage[row["severity"]] = usage.get(row["severity"], 0) + row["n"]
    elif kind == QaOption.Kind.PRIORITY:
        for row in QaBug.objects.filter(tracker=tracker).values("priority").annotate(n=Count("id")):
            usage[row["priority"]] = row["n"]
    return usage


def _options_response(tracker, kind):
    usage = _option_usage(tracker, kind)
    return [serialize_option(o, usage) for o in ensure_options(tracker, kind)]


def _kind(value):
    return value if value in QaOption.Kind.values else None


class QaOptionEndpoint(BaseAPIView):
    """The workspace's severities, priorities or labels (?kind=severity|priority|label), in order."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        kind = _kind(request.query_params.get("kind"))
        if kind is None:
            return Response({"kind": ["Choose severity, priority or label."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_options_response(tracker, kind))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        kind = _kind(request.data.get("kind"))
        if kind is None:
            return Response({"kind": ["Choose severity, priority or label."]}, status=status.HTTP_400_BAD_REQUEST)
        options = ensure_options(tracker, kind)
        serializer = QaOptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if any(o.name.lower() == data["name"].lower() for o in options):
            return Response({"name": [f"{data['name']} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        QaOption.objects.create(
            workspace=workspace,
            tracker=tracker,
            kind=kind,
            key=_new_key(data["name"], {o.key for o in options}),
            sort_order=max((o.sort_order for o in options), default=0) + 1000,
            created_by=request.user,
            **data,
        )
        return Response(_options_response(tracker, kind), status=status.HTTP_201_CREATED)


class QaOptionDetailEndpoint(BaseAPIView):
    def _option(self, workspace, option_id):
        return QaOption.objects.filter(workspace=workspace, pk=option_id).first()

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, option_id):
        workspace = get_workspace(slug)
        option = self._option(workspace, option_id)
        if option is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = option.tracker
        serializer = QaOptionSerializer(option, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data.get("name")
        if (
            name
            and QaOption.objects.filter(tracker=tracker, kind=option.kind, name__iexact=name)
            .exclude(pk=option.pk)
            .exists()
        ):
            return Response({"name": [f"{name} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=request.user)
        return Response(_options_response(tracker, option.kind))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, option_id):
        """
        Delete a value. When cases or bugs use a severity or priority, ?replace_with=<key> names the value they
        change to. Deleting a label leaves the project labels already made from it.
        """
        workspace = get_workspace(slug)
        option = self._option(workspace, option_id)
        if option is None:
            return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        tracker = option.tracker
        in_use = _option_usage(tracker, option.kind).get(option.key, 0)
        replace_with = request.query_params.get("replace_with", "")
        if in_use:
            if not replace_with:
                return Response(
                    {"error": f"{in_use} use {option.name}. Choose what takes its place.", "in_use": in_use},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if (
                replace_with == option.key
                or not QaOption.objects.filter(tracker=tracker, kind=option.kind, key=replace_with).exists()
            ):
                return Response({"replace_with": ["Choose another value."]}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            if in_use and option.kind == QaOption.Kind.SEVERITY:
                QaTestCase.objects.filter(service__tracker=tracker, category=option.key).update(category=replace_with)
                QaBug.objects.filter(tracker=tracker, severity=option.key).update(severity=replace_with)
            elif in_use and option.kind == QaOption.Kind.PRIORITY:
                QaBug.objects.filter(tracker=tracker, priority=option.key).update(priority=replace_with)
            QaOption.all_objects.filter(pk=option.pk).delete()
        return Response(_options_response(tracker, option.kind))


class QaOptionOrderEndpoint(BaseAPIView):
    """Put one list in a new order: {"kind": ..., "ids": [every id of that list, in order]}."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        tracker = workspace_tracker(workspace, request)
        kind = _kind(request.data.get("kind"))
        if kind is None:
            return Response({"kind": ["Choose severity, priority or label."]}, status=status.HTTP_400_BAD_REQUEST)
        ensure_options(tracker, kind)
        serializer = QaOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = {o.id: o for o in QaOption.objects.filter(tracker=tracker, kind=kind)}
        ids = serializer.validated_data["ids"]
        if set(ids) != set(items):
            return Response({"ids": ["Send every value once."]}, status=status.HTTP_400_BAD_REQUEST)
        for index, item_id in enumerate(ids):
            items[item_id].sort_order = (index + 1) * 1000
        QaOption.objects.bulk_update(items.values(), ["sort_order"])
        return Response(_options_response(tracker, kind))


def _tracker_teams(workspace, request):
    """The body's team_ids as the workspace's teamspaces; None when the body has none."""
    ids = request.data.get("team_ids") if hasattr(request.data, "get") else None
    if ids is None:
        return None
    if not isinstance(ids, list):
        raise ValidationError({"team_ids": ["Send a list of teamspaces."]})
    wanted = {str(i) for i in ids}
    teams = list(GlobalTeam.objects.filter(workspace=workspace, pk__in=[i for i in wanted if _is_uuid(i)]))
    if len(teams) != len(wanted):
        raise ValidationError({"team_ids": ["Choose teamspaces of this workspace."]})
    return teams


def _is_uuid(value):
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _tracker_counts(workspace):
    issues = dict(
        QaBug.objects.filter(workspace=workspace)
        .values("tracker_id")
        .annotate(n=Count("id"))
        .values_list("tracker_id", "n")
    )
    services = dict(
        QaService.objects.filter(workspace=workspace)
        .values("tracker_id")
        .annotate(n=Count("id"))
        .values_list("tracker_id", "n")
    )
    return issues, services


def _trackers_response(workspace):
    issues, services = _tracker_counts(workspace)
    return [
        {**serialize_tracker(t), "issue_count": issues.get(t.id, 0), "service_count": services.get(t.id, 0)}
        for t in ensure_trackers(workspace.id)
    ]


class QaTrackerEndpoint(BaseAPIView):
    """The workspace's trackers (QA, Security, Call center, its own), in order. Admins add one."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        return Response(_trackers_response(get_workspace(slug)))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        trackers = ensure_trackers(workspace.id)
        serializer = QaTrackerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if any(t.name.lower() == data["name"].lower() for t in trackers):
            return Response({"name": [f"{data['name']} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        teams = _tracker_teams(workspace, request)
        tracker = QaTracker.objects.create(
            workspace=workspace,
            key=_new_key(data["name"], {t.key for t in trackers}),
            sort_order=max((t.sort_order for t in trackers), default=0) + 1000,
            created_by=request.user,
            **data,
        )
        if teams:
            tracker.teams.set(teams)
        return Response(_trackers_response(workspace), status=status.HTTP_201_CREATED)


class QaTrackerDetailEndpoint(BaseAPIView):
    def _tracker(self, workspace, tracker_id):
        tracker = QaTracker.objects.filter(workspace=workspace, pk=tracker_id).first()
        if tracker is None:
            raise NotFound("Tracker not found.")
        return tracker

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, tracker_id):
        workspace = get_workspace(slug)
        tracker = self._tracker(workspace, tracker_id)
        serializer = QaTrackerSerializer(tracker, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data.get("name")
        if name and QaTracker.objects.filter(workspace=workspace, name__iexact=name).exclude(pk=tracker.pk).exists():
            return Response({"name": [f"{name} already exists."]}, status=status.HTTP_400_BAD_REQUEST)
        teams = _tracker_teams(workspace, request)
        permissions = request.data.get("permissions") if hasattr(request.data, "get") else None
        if permissions is not None:
            team_ids = {str(t) for t in GlobalTeam.objects.filter(workspace=workspace).values_list("id", flat=True)}
            try:
                permissions = clean_permissions(permissions, team_ids)
            except ValueError as error:
                return Response({"permissions": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(updated_by=request.user)
        if teams is not None:
            tracker.teams.set(teams)
        if permissions is not None:
            tracker.permissions = permissions
            tracker.save(update_fields=["permissions", "updated_at"])
        return Response(_trackers_response(workspace))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, tracker_id):
        """A tracker goes only when it holds no issues or test cases, and is not the workspace's last one."""
        workspace = get_workspace(slug)
        tracker = self._tracker(workspace, tracker_id)
        if QaTracker.objects.filter(workspace=workspace).count() <= 1:
            return Response({"error": "Keep at least one tracker."}, status=status.HTTP_400_BAD_REQUEST)
        issues, services = _tracker_counts(workspace)
        if issues.get(tracker.id) or services.get(tracker.id):
            return Response(
                {
                    "error": f"{tracker.name} has {issues.get(tracker.id, 0)} issues and "
                    f"{services.get(tracker.id, 0)} services with test cases. Delete them first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        QaTracker.all_objects.filter(pk=tracker.pk).delete()
        return Response(_trackers_response(workspace))


class QaTrackerOrderEndpoint(BaseAPIView):
    """Put the trackers in a new order: {"ids": [every tracker id, in order]}."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_workspace(slug)
        ensure_trackers(workspace.id)
        serializer = QaOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = {t.id: t for t in QaTracker.objects.filter(workspace=workspace)}
        ids = serializer.validated_data["ids"]
        if set(ids) != set(items):
            return Response({"ids": ["Send every tracker once."]}, status=status.HTTP_400_BAD_REQUEST)
        for index, item_id in enumerate(ids):
            items[item_id].sort_order = (index + 1) * 1000
        QaTracker.objects.bulk_update(items.values(), ["sort_order"])
        return Response(_trackers_response(workspace))
