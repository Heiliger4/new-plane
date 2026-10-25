"""Who can edit a saved view: only its owner. Views are private, like stickies: admins can't see or edit them."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import IssueView, Project, ProjectMember, User, WorkspaceMember


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}")


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def people(db, workspace):
    result = {}
    for key in ("owner", "member"):
        user = make_user(key)
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        result[key] = user
    return result


@pytest.mark.contract
class TestViewEditing:
    @pytest.mark.django_db
    def test_only_the_owner_edits_a_workspace_view(self, session_client, workspace, people):
        view = IssueView.objects.create(
            workspace=workspace, name="Mine", owned_by=people["owner"], created_by=people["owner"], access=1
        )
        # created_by is set from the request user on save, so set it as the API would have
        IssueView.objects.filter(pk=view.pk).update(created_by=people["owner"])
        url = f"/api/workspaces/{workspace.slug}/views/{view.id}/"
        # a member who doesn't own it can't
        assert client_for(people["member"]).patch(url, {"name": "Nope"}, format="json").status_code == 403
        # the owner can
        assert client_for(people["owner"]).patch(url, {"name": "Owner"}, format="json").status_code == 200
        # a workspace admin (the session user) can't: the view is private to its owner
        assert session_client.patch(url, {"name": "Admin"}, format="json").status_code in (403, 404)
        view.refresh_from_db()
        assert view.name == "Owner"

    @pytest.mark.django_db
    def test_only_the_owner_edits_a_project_view(self, session_client, workspace, people, create_user):
        project = Project.objects.create(name="P", identifier="PV", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        for key in ("owner", "member"):
            ProjectMember.objects.create(project=project, member=people[key], role=15, is_active=True)
        view = IssueView.objects.create(
            workspace=workspace,
            project=project,
            name="Bugs",
            owned_by=people["owner"],
            created_by=people["owner"],
            access=1,
        )
        IssueView.objects.filter(pk=view.pk).update(created_by=people["owner"])
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/views/{view.id}/"
        assert client_for(people["member"]).patch(url, {"name": "Nope"}, format="json").status_code == 403
        # a project admin can't either; the owner can
        assert session_client.patch(url, {"name": "Admin edit"}, format="json").status_code in (403, 404)
        assert client_for(people["owner"]).patch(url, {"name": "Owner edit"}, format="json").status_code == 200
        view.refresh_from_db()
        assert view.name == "Owner edit"
