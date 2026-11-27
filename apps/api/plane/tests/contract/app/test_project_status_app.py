"""A project's status (active or on hold): set by its admins, listed with the projects."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


def url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/"


@pytest.mark.contract
class TestProjectStatus:
    @pytest.mark.django_db
    def test_new_projects_are_active_and_admins_put_them_on_hold(self, session_client, workspace, project):
        assert project.status == "active"
        saved = session_client.patch(url(project), {"status": "on_hold"}, format="json")
        assert saved.status_code == 200, saved.data
        project.refresh_from_db()
        assert project.status == "on_hold"
        listed = session_client.get(f"/api/workspaces/{workspace.slug}/projects/")
        rows = listed.data if isinstance(listed.data, list) else listed.data.get("results", [])
        assert next(row for row in rows if str(row["id"]) == str(project.id))["status"] == "on_hold"

    @pytest.mark.django_db
    def test_only_known_statuses(self, session_client, project):
        assert session_client.patch(url(project), {"status": "frozen"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_members_cannot_change_it(self, workspace, project):
        uid = uuid4().hex[:8]
        member = User.objects.create(email=f"m-{uid}@example.test", username=f"m_{uid}")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
        ProjectMember.objects.create(project=project, member=member, role=15)
        client = APIClient()
        client.force_authenticate(user=member)
        assert client.patch(url(project), {"status": "on_hold"}, format="json").status_code == 403
        project.refresh_from_db()
        assert project.status == "active"


@pytest.mark.contract
class TestOnHoldFreezesTheProject:
    @pytest.fixture
    def frozen(self, workspace, project):
        from plane.db.models import Issue, State

        state = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        Project.objects.filter(pk=project.pk).update(status="on_hold")
        return {"issue": issue, "state": state}

    @pytest.mark.django_db
    def test_nothing_inside_it_changes(self, session_client, workspace, project, frozen):
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}"
        issue = frozen["issue"]
        for method, path, body in (
            ("post", f"{base}/issues/", {"name": "New"}),
            ("patch", f"{base}/issues/{issue.id}/", {"name": "Renamed"}),
            ("delete", f"{base}/issues/{issue.id}/", None),
            ("post", f"{base}/issues/{issue.id}/comments/", {"comment_html": "<p>hi</p>"}),
            ("post", f"{base}/states/", {"name": "Doing", "group": "started", "color": "#000000"}),
        ):
            response = getattr(session_client, method)(path, body, format="json")
            assert response.status_code == 423, (method, path, response.status_code)
            assert "on hold" in response.data["error"]
        issue.refresh_from_db()
        assert issue.name == "Task" and issue.deleted_at is None
        # reading still works, and so do a person's own layout settings
        assert session_client.get(f"{base}/issues/{issue.id}/").status_code == 200
        assert (
            session_client.patch(f"{base}/user-properties/", {"display_filters": {}}, format="json").status_code == 200
        )

    @pytest.mark.django_db
    def test_its_admin_makes_it_active_again(self, session_client, project, frozen):
        assert session_client.patch(url(project), {"status": "active"}, format="json").status_code == 200
        project.refresh_from_db()
        assert project.status == "active"
