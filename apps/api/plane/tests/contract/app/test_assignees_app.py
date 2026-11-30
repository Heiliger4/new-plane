"""Anyone in the workspace but guests can be assigned a work item, management included, not only project members."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", group="unstarted", project=project, workspace=workspace, default=True)
    return project


def person(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.test", username=f"{prefix}_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def item_url(project, pk):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{pk}/"


def assignees(item):
    return set(IssueAssignee.objects.filter(issue=item).values_list("assignee_id", flat=True))


@pytest.mark.contract
class TestAssigningAnyone:
    @pytest.mark.django_db
    def test_someone_outside_the_project_is_assigned_and_joins_it(self, session_client, workspace, project):
        manager = person(workspace, "cto", role=20)
        item = Issue.objects.create(name="Card limits", project=project, workspace=workspace)
        response = session_client.patch(item_url(project, item.id), {"assignee_ids": [str(manager.id)]}, format="json")
        assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
        assert assignees(item) == {manager.id}
        # they can open what they were given
        assert ProjectMember.objects.filter(project=project, member=manager, is_active=True).exists()

    @pytest.mark.django_db
    def test_a_hidden_see_all_membership_is_kept_as_it_is(self, session_client, workspace, project):
        director = person(workspace, "director", role=20)
        ProjectMember.objects.create(project=project, member=director, role=20, director_access=True)
        item = Issue.objects.create(name="Card limits", project=project, workspace=workspace)
        session_client.patch(item_url(project, item.id), {"assignee_ids": [str(director.id)]}, format="json")
        assert assignees(item) == {director.id}
        membership = ProjectMember.objects.get(project=project, member=director)
        assert membership.director_access is True

    @pytest.mark.django_db
    def test_guests_and_strangers_are_left_out(self, session_client, workspace, project):
        guest = person(workspace, "guest", role=5)
        stranger = User.objects.create(email=f"x-{uuid4().hex[:6]}@example.test", username=uuid4().hex)
        item = Issue.objects.create(name="Card limits", project=project, workspace=workspace)
        session_client.patch(
            item_url(project, item.id), {"assignee_ids": [str(guest.id), str(stranger.id)]}, format="json"
        )
        assert assignees(item) == set()
        assert not ProjectMember.objects.filter(project=project, member__in=[guest, stranger]).exists()
