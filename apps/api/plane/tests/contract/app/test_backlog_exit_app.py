"""A work item leaves Backlog only with a start date, a due date and an assignee (cancelling needs none of them)."""

from datetime import date

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, Project, ProjectMember, State


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(db, project):
    made = {}
    for name, group in (
        ("Backlog", "backlog"),
        ("Todo", "unstarted"),
        ("In Progress", "started"),
        ("Done", "completed"),
        ("Cancelled", "cancelled"),
    ):
        made[name] = State.objects.create(
            name=name, group=group, project=project, workspace=project.workspace, default=name == "Backlog"
        )
    return made


def backlog_item(project, states, **fields):
    return Issue.objects.create(
        name="Card limits", project=project, workspace=project.workspace, state=states["Backlog"], **fields
    )


def app_url(project, pk):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{pk}/"


def api_url(project, pk):
    return f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/work-items/{pk}/"


@pytest.mark.contract
class TestLeavingBacklog:
    @pytest.mark.django_db
    def test_an_unplanned_item_is_refused_with_what_it_misses(self, session_client, project, states):
        item = backlog_item(project, states)
        refused = session_client.patch(app_url(project, item.id), {"state_id": str(states["Todo"].id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert refused.data["code"] == "backlog_exit_incomplete"
        assert refused.data["missing"] == ["start_date", "target_date", "assignees"]
        assert "WAL-1 needs a start date, a due date and an assignee before it leaves Backlog." == refused.data["error"]
        item.refresh_from_db()
        assert item.state_id == states["Backlog"].id

    @pytest.mark.django_db
    def test_only_what_is_still_missing_is_asked_for(self, session_client, project, states, create_user):
        item = backlog_item(project, states, start_date=date(2026, 12, 1))
        IssueAssignee.objects.create(issue=item, assignee=create_user, project=project, workspace=project.workspace)
        refused = session_client.patch(
            app_url(project, item.id), {"state_id": str(states["In Progress"].id)}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert refused.data["missing"] == ["target_date"]

    @pytest.mark.django_db
    def test_planning_and_moving_in_one_update_goes_through(self, session_client, project, states, create_user):
        item = backlog_item(project, states)
        moved = session_client.patch(
            app_url(project, item.id),
            {
                "state_id": str(states["Todo"].id),
                "start_date": "2026-12-01",
                "target_date": "2026-12-10",
                "assignee_ids": [str(create_user.id)],
            },
            format="json",
        )
        assert moved.status_code == status.HTTP_204_NO_CONTENT
        item.refresh_from_db()
        assert item.state_id == states["Todo"].id and str(item.target_date) == "2026-12-10"

    @pytest.mark.django_db
    def test_an_already_planned_item_moves_freely(self, session_client, project, states, create_user):
        item = backlog_item(project, states, start_date=date(2026, 12, 1), target_date=date(2026, 12, 10))
        IssueAssignee.objects.create(issue=item, assignee=create_user, project=project, workspace=project.workspace)
        moved = session_client.patch(app_url(project, item.id), {"state_id": str(states["Done"].id)}, format="json")
        assert moved.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_removing_the_assignees_while_leaving_is_refused(self, session_client, project, states, create_user):
        item = backlog_item(project, states, start_date=date(2026, 12, 1), target_date=date(2026, 12, 10))
        IssueAssignee.objects.create(issue=item, assignee=create_user, project=project, workspace=project.workspace)
        refused = session_client.patch(
            app_url(project, item.id), {"state_id": str(states["Todo"].id), "assignee_ids": []}, format="json"
        )
        assert refused.status_code == status.HTTP_400_BAD_REQUEST and refused.data["missing"] == ["assignees"]

    @pytest.mark.django_db
    def test_cancelling_and_other_changes_need_nothing(self, session_client, project, states):
        item = backlog_item(project, states)
        # anything but a move out of Backlog is untouched
        renamed = session_client.patch(app_url(project, item.id), {"name": "Card limits v2"}, format="json")
        assert renamed.status_code == status.HTTP_204_NO_CONTENT
        cancelled = session_client.patch(
            app_url(project, item.id), {"state_id": str(states["Cancelled"].id)}, format="json"
        )
        assert cancelled.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_items_outside_backlog_are_not_affected(self, session_client, project, states):
        item = Issue.objects.create(name="Old one", project=project, workspace=project.workspace, state=states["Todo"])
        moved = session_client.patch(
            app_url(project, item.id), {"state_id": str(states["In Progress"].id)}, format="json"
        )
        assert moved.status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_the_public_api_follows_the_same_rule(self, api_key_client, project, states):
        item = backlog_item(project, states)
        refused = api_key_client.patch(api_url(project, item.id), {"state": str(states["Todo"].id)}, format="json")
        assert refused.status_code == status.HTTP_400_BAD_REQUEST
        assert refused.data["code"] == "backlog_exit_incomplete"
