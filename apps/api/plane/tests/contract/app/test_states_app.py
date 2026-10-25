"""Workflow states: everyone in the project reads them, only project admins change them."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State, User, WorkspaceMember


def person(workspace, project, role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"st-{uid}@eaglelionsystems.com", username=f"st_{uid}", first_name="S")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Flow", identifier="FLW", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    doing = State.objects.create(name="Doing", project=project, workspace=workspace, group="started")
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "project": project,
        "todo": todo,
        "doing": doing,
        "admin": admin,
        "member": person(workspace, project, 15),
        "guest": person(workspace, project, 5),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestStates:
    @pytest.mark.django_db
    def test_everyone_in_the_project_reads_them(self, setup):
        for who in ("admin", "member", "guest"):
            listed = setup[who].get(f"{setup['base']}/states/")
            assert listed.status_code == 200 and {s["name"] for s in listed.data} == {"Todo", "Doing"}
        grouped = setup["member"].get(f"{setup['base']}/states/", {"grouped": "true"})
        assert set(grouped.data) == {"unstarted", "started"}

    @pytest.mark.django_db
    def test_admin_creates_edits_and_deletes(self, setup):
        admin, base = setup["admin"], setup["base"]
        created = admin.post(
            f"{base}/states/", {"name": "Review", "group": "started", "color": "#123456"}, format="json"
        )
        assert created.status_code == 200, created.data
        state_id = created.data["id"]
        assert admin.patch(f"{base}/states/{state_id}/", {"name": "In review"}, format="json").status_code == 200
        assert State.objects.get(pk=state_id).name == "In review"
        assert admin.post(f"{base}/states/{state_id}/mark-default/").status_code == 204
        assert State.objects.get(pk=state_id).default and not State.objects.get(pk=setup["todo"].pk).default
        assert admin.delete(f"{base}/states/{state_id}/").status_code == 400  # it's the default now
        admin.post(f"{base}/states/{setup['todo'].id}/mark-default/")
        assert admin.delete(f"{base}/states/{state_id}/").status_code == 204

    @pytest.mark.django_db
    def test_names_are_unique_in_a_project(self, setup):
        body = {"name": "Doing", "group": "started", "color": "#123456"}
        assert setup["admin"].post(f"{setup['base']}/states/", body, format="json").status_code == 400

    @pytest.mark.django_db
    def test_states_in_use_are_kept(self, setup):
        Issue.objects.create(name="Busy", project=setup["project"], state=setup["doing"])
        assert setup["admin"].delete(f"{setup['base']}/states/{setup['doing'].id}/").status_code == 400
        assert State.objects.filter(pk=setup["doing"].pk).exists()

    @pytest.mark.django_db
    def test_members_and_guests_change_nothing(self, setup):
        base, doing = setup["base"], setup["doing"]
        for who in ("member", "guest"):
            client = setup[who]
            assert client.patch(f"{base}/states/{doing.id}/", {"name": "Hacked"}, format="json").status_code == 403
            assert client.post(f"{base}/states/", {"name": "New", "group": "started"}, format="json").status_code == 403
            assert client.post(f"{base}/states/{doing.id}/mark-default/").status_code == 403
            assert client.delete(f"{base}/states/{doing.id}/").status_code == 403
        assert State.objects.get(pk=doing.pk).name == "Doing"

    @pytest.mark.django_db
    def test_triage_state(self, setup):
        assert setup["member"].get(f"{setup['base']}/intake-state/").status_code == 404
        State.objects.create(name="Triage", project=setup["project"], group="triage", is_triage=True)
        assert setup["member"].get(f"{setup['base']}/intake-state/").status_code == 200
