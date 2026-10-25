"""The workspace pulse on the analytics page."""

from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


def finish(issue, day):
    moment = datetime.combine(day, time(12), tzinfo=dt_timezone.utc)
    Issue.objects.filter(pk=issue.pk).update(completed_at=moment)


@pytest.mark.contract
class TestWorkspacePulse:
    @pytest.mark.django_db
    def test_pulse_counts_streaks_and_stays_in_scope(self, session_client, workspace, create_user):
        project = Project.objects.create(name="Mine", identifier="MIN", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        hidden = Project.objects.create(name="Hidden", identifier="HID", workspace=workspace, created_by=create_user)
        done = State.objects.create(name="Done", project=project, workspace=workspace, group="completed")
        todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
        hidden_done = State.objects.create(name="Done", project=hidden, workspace=workspace, group="completed")
        today = timezone.localdate()

        # finished today and the two days before: a three day streak
        for offset in range(3):
            item = Issue.objects.create(name=f"Done {offset}", project=project, state=done)
            IssueAssignee.objects.create(issue=item, assignee=create_user, project=project)
            finish(item, today - timedelta(days=offset))
        Issue.objects.create(
            name="Late", project=project, state=todo, priority="urgent", target_date=today - timedelta(days=1)
        )
        # work in a project the viewer isn't in is not counted
        finish(Issue.objects.create(name="Elsewhere", project=hidden, state=hidden_done), today)

        data = session_client.get(f"/api/workspaces/{workspace.slug}/analytics/pulse/").data
        assert data["totals"]["total"] == 4 and data["totals"]["completed"] == 3
        assert data["totals"]["overdue"] == 1
        assert data["streak"] == 3
        assert data["daily"][-1] == {"date": today.isoformat(), "completed": 1, "created": 4}
        assert len(data["daily"]) == 365
        assert {row["priority"]: row["count"] for row in data["open_by_priority"]}["urgent"] == 1
        assert data["top_finishers"] == [{"member_id": str(create_user.id), "completed": 3}]
        assert data["completed_last_7_days"] == 3

        # narrowing to a project only narrows
        other = str(uuid4())
        data = session_client.get(f"/api/workspaces/{workspace.slug}/analytics/pulse/?project_ids={other}").data
        assert data["totals"]["total"] == 0

    @pytest.mark.django_db
    def test_guests_cannot_see_the_pulse(self, workspace, api_client):
        from plane.db.models import User, WorkspaceMember

        guest = User.objects.create(email=f"g-{uuid4().hex[:6]}@eaglelionsystems.com", username=f"g_{uuid4().hex[:6]}")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        api_client.force_authenticate(user=guest)
        response = api_client.get(f"/api/workspaces/{workspace.slug}/analytics/pulse/")
        assert response.status_code == status.HTTP_403_FORBIDDEN
