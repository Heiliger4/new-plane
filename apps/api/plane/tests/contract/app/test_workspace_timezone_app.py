"""The workspace timezone is the one timezone setting: projects and people follow it, and the server works in it."""

from datetime import date, datetime, timezone as dt_timezone
from uuid import uuid4

import pytest
from django.test import RequestFactory
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, Project, State, User, WorkspaceMember
from plane.middleware.workspace_timezone import WorkspaceTimezoneMiddleware
from plane.utils.workspace_timezone import in_workspace_timezone

TOKYO = "Asia/Tokyo"


def projects_url(workspace):
    return f"/api/workspaces/{workspace.slug}/projects/"


def new_project(workspace, **extra):
    return Project.objects.create(
        workspace=workspace, name=f"P {uuid4().hex[:4]}", identifier=uuid4().hex[:5].upper(), **extra
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestOneTimezoneSetting:
    def test_a_project_always_takes_its_workspace_timezone(self, session_client, workspace):
        workspace.timezone = TOKYO
        workspace.save()

        response = session_client.post(
            projects_url(workspace),
            {"name": "Launch", "identifier": "LCH", "timezone": "America/New_York"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        project = Project.objects.get(identifier="LCH")
        assert project.timezone == TOKYO

        session_client.patch(f"{projects_url(workspace)}{project.id}/", {"timezone": "UTC"}, format="json")
        project.refresh_from_db()
        assert project.timezone == TOKYO

    def test_a_person_cannot_set_their_own_timezone(self, session_client, create_user):
        before = create_user.user_timezone
        response = session_client.patch("/api/users/me/", {"user_timezone": "Pacific/Auckland"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        create_user.refresh_from_db()
        assert create_user.user_timezone == before

    def test_changing_the_workspace_timezone_moves_its_projects_and_people(
        self, session_client, workspace, create_user
    ):
        project = new_project(workspace)
        colleague = User.objects.create(email=f"c-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex)
        WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=15)

        response = session_client.patch(f"/api/workspaces/{workspace.slug}/", {"timezone": TOKYO}, format="json")
        assert response.status_code == status.HTTP_200_OK

        project.refresh_from_db()
        assert project.timezone == TOKYO
        for person in (create_user, colleague):
            person.refresh_from_db()
            assert person.user_timezone == TOKYO

    def test_someone_who_joins_takes_the_workspace_timezone(self, workspace):
        workspace.timezone = TOKYO
        workspace.save()
        newcomer = User.objects.create(
            email=f"n-{uuid4().hex[:6]}@eaglelionsystems.com", username=uuid4().hex, user_timezone="UTC"
        )

        WorkspaceMember.objects.create(workspace=workspace, member=newcomer, role=15)

        newcomer.refresh_from_db()
        assert newcomer.user_timezone == TOKYO

    def test_workspace_requests_run_in_the_workspace_timezone(self, workspace):
        workspace.timezone = TOKYO
        workspace.save()
        seen = {}

        def view(request):
            seen["zone"] = timezone.get_current_timezone_name()
            return None

        middleware = WorkspaceTimezoneMiddleware(view)
        middleware(RequestFactory().get(f"/api/workspaces/{workspace.slug}/kpi/leaderboard/"))
        assert seen["zone"] == TOKYO
        # other routes, and what follows the request, keep the server's timezone
        middleware(RequestFactory().get("/api/users/me/"))
        assert seen["zone"] == "UTC"
        assert timezone.get_current_timezone_name() == "UTC"

    def test_a_completion_counts_on_the_workspace_calendar(self, workspace):
        """22:30 UTC on 30 September is already 1 October in Addis Ababa: the KPI month follows the workspace."""
        workspace.timezone = "Africa/Addis_Ababa"
        workspace.save()
        project = new_project(workspace)
        done = State.objects.create(project=project, workspace=workspace, name="Done", group="completed")
        issue = Issue.objects.create(project=project, workspace=workspace, name="Ship it", state=done)
        Issue.objects.filter(pk=issue.pk).update(completed_at=datetime(2026, 9, 30, 22, 30, tzinfo=dt_timezone.utc))

        assert Issue.objects.filter(pk=issue.pk, completed_at__date=date(2026, 9, 30)).exists()
        with in_workspace_timezone(workspace_id=workspace.id):
            assert Issue.objects.filter(pk=issue.pk, completed_at__date=date(2026, 10, 1)).exists()
