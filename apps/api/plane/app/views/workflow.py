"""
The workflow's API: the project's steps and team labels (Settings › Workflows), a feature's steps, adding them, and
sending work back.

Who may do what: project members read; project admins change the steps and labels; members add steps to a feature;
the step item's assignees, its teamspace's members and project admins send it back.
"""

# Django imports
from django.db import transaction
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    Issue,
    IssueAssignee,
    Project,
    ProjectTeam,
    ProjectTeamMember,
    State,
    WorkflowStep,
    WorkflowStepItem,
    WorkflowTeamLabel,
)
from plane.utils.permissions.work_items import is_project_admin
from plane.utils.workflow import engine
from plane.utils.workflow.serialize import board_data, feature_data, settings_data

from .base import BaseAPIView

DISABLED = "Workflows are not turned on for this project."


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _project(slug, project_id):
    return get_object_or_404(Project, pk=project_id, workspace__slug=slug, archived_at__isnull=True)


def _issue(project, issue_id):
    return get_object_or_404(Issue.issue_objects, pk=issue_id, project=project)


def _has_cycle(after):
    """after: key -> set of keys it comes after."""
    seen, done = set(), set()

    def visit(key):
        if key in done:
            return False
        if key in seen:
            return True
        seen.add(key)
        if any(visit(other) for other in after.get(key, ())):
            return True
        done.add(key)
        return False

    return any(visit(key) for key in after)


class WorkflowSettingsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return Response(settings_data(_project(slug, project_id)))

    @allow_permission([ROLE.ADMIN])
    def put(self, request, slug, project_id):
        project = _project(slug, project_id)
        rows = request.data.get("steps")
        labels = request.data.get("labels", [])
        if not isinstance(rows, list) or not isinstance(labels, list):
            return _error("Send the steps and the labels as lists.")

        team_ids = {
            str(team_id) for team_id in ProjectTeam.objects.filter(project=project).values_list("id", flat=True)
        }
        state_ids = {
            str(state_id)
            for state_id in State.objects.filter(project=project, is_triage=False).values_list("id", flat=True)
        }
        existing = {str(step.id): step for step in WorkflowStep.objects.filter(project=project)}

        keys = []
        for row in rows:
            key = str(row.get("id") or "")
            name = str(row.get("name") or "").strip()
            if not key or key in keys:
                return _error("Each step needs its own id.")
            if not name:
                return _error("Each step needs a name.")
            if len(name) > 255:
                return _error("Keep step names under 255 characters.")
            if any(str(team_id) not in team_ids for team_id in row.get("team_ids") or []):
                return _error("Pick teamspaces of this project.")
            if any(str(state_id) not in state_ids for state_id in row.get("state_ids") or []):
                return _error("Pick states of this project.")
            keys.append(key)
        grouped = [str(state_id) for row in rows for state_id in row.get("state_ids") or []]
        if len(grouped) != len(set(grouped)):
            return _error("A state can be in one step only.")
        after = {}
        for row in rows:
            key = str(row["id"])
            for field in ("after", "send_back_to"):
                refs = [str(ref) for ref in row.get(field) or []]
                if any(ref not in keys for ref in refs):
                    return _error("A step refers to a step that isn't in the list.")
                if key in refs:
                    return _error("A step can't come after, or send back to, itself.")
            after[key] = {str(ref) for ref in row.get("after") or []}
        if _has_cycle(after):
            return _error("The steps go round in a circle. Check what each step comes after.")

        clean_labels = []
        for row in labels:
            team_id, state_id = str(row.get("team_id") or ""), str(row.get("state_id") or "")
            text = str(row.get("label") or "").strip()
            if not text:
                continue
            if team_id not in team_ids or state_id not in state_ids:
                return _error("Labels need a teamspace and a state of this project.")
            if len(text) > 80:
                return _error("Keep labels under 80 characters.")
            clean_labels.append((team_id, state_id, text))
        if len({(team_id, state_id) for team_id, state_id, _ in clean_labels}) != len(clean_labels):
            return _error("A teamspace can have one label per state.")

        with transaction.atomic():
            saved = {}
            for index, row in enumerate(rows):
                key = str(row["id"])
                step = existing.get(key) or WorkflowStep(project=project)
                step.name = str(row["name"]).strip()
                step.sequence = (index + 1) * 1000
                step.send_back_needs_bug = bool(row.get("send_back_needs_bug"))
                step.save()
                step.teams.set(row.get("team_ids") or [])
                # sent without its states (an older page): they stay as they are
                if "state_ids" in row:
                    step.states.set(row.get("state_ids") or [])
                saved[key] = step
            for row in rows:
                step = saved[str(row["id"])]
                step.after.set([saved[str(ref)] for ref in row.get("after") or []])
                step.send_back_to.set([saved[str(ref)] for ref in row.get("send_back_to") or []])
            kept = {step.id for step in saved.values()}
            WorkflowStep.objects.filter(project=project).exclude(id__in=kept).delete()

            WorkflowTeamLabel.objects.filter(project=project).delete()
            for team_id, state_id, text in clean_labels:
                WorkflowTeamLabel.objects.create(project=project, team_id=team_id, state_id=state_id, label=text)
        return Response(settings_data(project))


class WorkflowBoardEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return Response(board_data(_project(slug, project_id)))


class IssueWorkflowEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        project = _project(slug, project_id)
        return Response(feature_data(project, _issue(project, issue_id)))


class IssueWorkflowStepsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        project = _project(slug, project_id)
        if not project.workflow_view:
            return _error(DISABLED, status.HTTP_403_FORBIDDEN)
        issue = _issue(project, issue_id)
        try:
            engine.add_steps(issue, request.user.id)
        except engine.WorkflowError as e:
            return _error(str(e))
        return Response(feature_data(project, issue), status=status.HTTP_201_CREATED)


class IssueWorkflowSendBackEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id):
        project = _project(slug, project_id)
        if not project.workflow_view:
            return _error(DISABLED, status.HTTP_403_FORBIDDEN)
        issue = _issue(project, issue_id)
        item = (
            WorkflowStepItem.objects.filter(issue=issue, step__deleted_at__isnull=True)
            .select_related("step", "team")
            .first()
        )
        if not item:
            return _error("Only a feature's step can be sent back.")
        allowed = (
            IssueAssignee.objects.filter(issue=issue, assignee=request.user).exists()
            or (item.team_id and ProjectTeamMember.objects.filter(team_id=item.team_id, member=request.user).exists())
            or is_project_admin(request.user, slug, project.id)
        )
        if not allowed:
            return _error(
                "Only its assignees, its teamspace and project admins send this back.", status.HTTP_403_FORBIDDEN
            )
        try:
            engine.send_back(
                item,
                request.data.get("to") or [],
                request.data.get("reason"),
                request.user.id,
                bug_id=request.data.get("bug_id") or None,
                bug_name=request.data.get("bug_name") or None,
            )
        except engine.WorkflowError as e:
            return _error(str(e))
        return Response(feature_data(project, issue))
