# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.serializers.performance import (
    IssueTimeTrackingLogSerializer,
    IssueTimeTrackingSerializer,
    StateTimerConfigSerializer,
    TimeOverrideSerializer,
)
from plane.bgtasks.time_tracking_signals import enqueue
from plane.db.models import Issue, IssueActivity, IssueTimeTracking, IssueTimeTrackingLog, State, StateTimerConfig
from plane.utils.performance.access import is_project_lead_or_admin

from .. import BaseAPIView
from .helpers import get_project_for_member, require_project_lead_or_admin


def serialize_project_timers(project_id):
    configs = {config.state_id: config for config in StateTimerConfig.objects.filter(project_id=project_id)}
    return [
        {
            "state_id": str(state.id),
            "is_timer_start": bool(configs.get(state.id) and configs[state.id].is_timer_start),
            "is_timer_stop": bool(configs.get(state.id) and configs[state.id].is_timer_stop),
        }
        for state in State.objects.filter(project_id=project_id)
    ]


class StateTimerConfigEndpoint(BaseAPIView):
    """Start/stop timer flags of a project's workflow states."""

    def get(self, request, slug, project_id):
        get_project_for_member(request.user, slug, project_id)
        return Response(
            {
                "states": serialize_project_timers(project_id),
                "can_edit": is_project_lead_or_admin(request.user, slug, project_id),
            },
            status=status.HTTP_200_OK,
        )

    def patch(self, request, slug, project_id, state_id):
        get_project_for_member(request.user, slug, project_id)
        require_project_lead_or_admin(request.user, slug, project_id)
        state = get_object_or_404(State, pk=state_id, project_id=project_id, workspace__slug=slug)

        config = StateTimerConfig.objects.filter(state=state).first() or StateTimerConfig(
            state=state, project_id=project_id
        )
        serializer = StateTimerConfigSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"states": serialize_project_timers(project_id)}, status=status.HTTP_200_OK)


class IssueTimeTrackingEndpoint(BaseAPIView):
    """Automatic, manual and effective time of a work item. Only leads and admins may write."""

    def get_issue(self, slug, project_id, issue_id):
        return get_object_or_404(Issue.issue_objects, pk=issue_id, project_id=project_id, workspace__slug=slug)

    def payload(self, request, slug, project_id, issue):
        tracking = IssueTimeTracking.objects.filter(issue_id=issue.id).first()
        return {
            "issue_id": str(issue.id),
            "tracking": IssueTimeTrackingSerializer(tracking).data if tracking else None,
            "can_override": is_project_lead_or_admin(request.user, slug, project_id),
        }

    def get(self, request, slug, project_id, issue_id):
        get_project_for_member(request.user, slug, project_id)
        issue = self.get_issue(slug, project_id, issue_id)
        return Response(self.payload(request, slug, project_id, issue), status=status.HTTP_200_OK)

    def patch(self, request, slug, project_id, issue_id):
        get_project_for_member(request.user, slug, project_id)
        require_project_lead_or_admin(request.user, slug, project_id)
        issue = self.get_issue(slug, project_id, issue_id)

        serializer = TimeOverrideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        now = timezone.now()

        with transaction.atomic():
            tracking, _ = IssueTimeTracking.objects.select_for_update().get_or_create(
                issue_id=issue.id, defaults={"project_id": issue.project_id, "workspace_id": issue.workspace_id}
            )
            logs = []
            activity = None
            if "manual_duration_seconds" in data:
                previous = tracking.manual_duration_seconds
                previous_effective = tracking.effective_duration_seconds
                value = data["manual_duration_seconds"]
                reason = data.get("manual_reason") or None
                # the work item's activity shows that the automatic time (which the KPI score uses) was overridden
                if value != previous:
                    activity = IssueActivity(
                        issue_id=issue.id,
                        project_id=issue.project_id,
                        workspace_id=issue.workspace_id,
                        actor=request.user,
                        field="time_override",
                        verb="updated" if value is not None else "deleted",
                        # seconds: the time that counted before, and the one that counts now
                        old_value=str(previous_effective),
                        new_value=str(value if value is not None else tracking.automatic_duration_seconds),
                        comment=reason or "",
                        epoch=int(now.timestamp()),
                    )
                tracking.manual_duration_seconds = value
                tracking.manual_reason = reason if value is not None else None
                tracking.manual_set_by = request.user if value is not None else None
                tracking.manual_set_at = now if value is not None else None
                logs.append(
                    IssueTimeTrackingLog(
                        event=IssueTimeTrackingLog.Event.MANUAL_SET
                        if value is not None
                        else IssueTimeTrackingLog.Event.MANUAL_CLEARED,
                        old_value=previous,
                        new_value=value,
                        reason=reason,
                    )
                )
            elif "manual_reason" in data and tracking.manual_duration_seconds is not None:
                tracking.manual_reason = data["manual_reason"] or None

            if "target_duration_seconds" in data:
                previous = tracking.target_duration_seconds
                tracking.target_duration_seconds = data["target_duration_seconds"] or None
                logs.append(
                    IssueTimeTrackingLog(
                        event=IssueTimeTrackingLog.Event.TARGET_SET,
                        old_value=previous,
                        new_value=tracking.target_duration_seconds,
                    )
                )

            # automatic_duration_seconds is never written here
            tracking.save(
                update_fields=[
                    "manual_duration_seconds",
                    "manual_reason",
                    "manual_set_by",
                    "manual_set_at",
                    "target_duration_seconds",
                    "updated_at",
                    "updated_by",
                ]
            )
            for log in logs:
                log.tracking = tracking
                log.issue_id = issue.id
                log.project_id = issue.project_id
                log.workspace_id = issue.workspace_id
                log.actor = request.user
                log.occurred_at = now
                log.save()
            if activity:
                activity.save()

        if issue.completed_at:
            from plane.bgtasks.kpi_evaluation_task import evaluate_issue_kpis

            issue_id = str(issue.id)
            transaction.on_commit(lambda: enqueue(evaluate_issue_kpis, issue_id))

        return Response(self.payload(request, slug, project_id, issue), status=status.HTTP_200_OK)


class IssueTimeTrackingLogEndpoint(BaseAPIView):
    def get(self, request, slug, project_id, issue_id):
        get_project_for_member(request.user, slug, project_id)
        logs = IssueTimeTrackingLog.objects.filter(
            issue_id=issue_id, project_id=project_id, workspace__slug=slug
        ).order_by("-occurred_at")[:100]
        return Response(IssueTimeTrackingLogSerializer(logs, many=True).data, status=status.HTTP_200_OK)
