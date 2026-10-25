"""A POST on an existing project (archive, labels, publishing) needs rights in that project, not just the workspace."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import DeployBoard, Label, Project, ProjectMember, User, WorkspaceMember


def person(workspace, role=15, project=None, project_role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"p-{uid}@eaglelionsystems.com", username=f"p_{uid}", first_name="P")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=project_role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Locked", identifier="LCK", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.mark.contract
class TestPostOnAProject:
    @pytest.mark.django_db
    def test_archiving_through_the_api(self, project, workspace):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/archive/"
        assert person(workspace).post(url).status_code == 403
        assert person(workspace, role=20).post(url).status_code == 403  # workspace admin, not in the project
        assert person(workspace, project=project, project_role=15).post(url).status_code == 403
        project.refresh_from_db()
        assert project.archived_at is None
        assert person(workspace, project=project, project_role=20).post(url).status_code == 204
        project.refresh_from_db()
        assert project.archived_at is not None

    @pytest.mark.django_db
    def test_labels_through_the_api(self, project, workspace):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/labels/"
        assert person(workspace).post(url, {"name": "intruder"}, format="json").status_code == 403
        assert not Label.objects.filter(name="intruder").exists()
        created = person(workspace, project=project).post(url, {"name": "backend"}, format="json")
        assert created.status_code == 201, created.data

    @pytest.mark.django_db
    def test_publishing(self, project, workspace):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/project-deploy-boards/"
        assert person(workspace).post(url, {}, format="json").status_code == 403
        assert person(workspace, role=20).post(url, {}, format="json").status_code == 403
        assert not DeployBoard.objects.filter(project_id=project.id).exists()
        assert person(workspace, project=project, project_role=20).post(url, {}, format="json").status_code in (
            200,
            201,
        )
        assert DeployBoard.objects.filter(project_id=project.id).exists()

    @pytest.mark.django_db
    def test_creating_projects_is_unchanged(self, workspace):
        url = f"/api/v1/workspaces/{workspace.slug}/projects/"
        body = {"name": "New one", "identifier": "NEW"}
        assert person(workspace).post(url, body, format="json").status_code == 403
        assert person(workspace, role=20).post(url, body, format="json").status_code == 201
