"""Public API states: one default per project, imports by external id, and which states can be deleted."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def setup(db, workspace, create_user):
    client = APIClient()
    client.force_authenticate(user=create_user)
    project = Project.objects.create(name="States", identifier="STA", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    return {
        "client": client,
        "project": project,
        "todo": todo,
        "url": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/states/",
    }


def defaults(project):
    return list(State.objects.filter(project=project, default=True).values_list("name", flat=True))


@pytest.mark.contract
class TestStates:
    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        client, url = setup["client"], setup["url"]
        created = client.post(url, {"name": "Doing", "color": "#123456", "group": "started"}, format="json")
        assert created.status_code == 200, created.data
        state_id = created.data["id"]
        assert "Doing" in str(client.get(url).data)
        assert client.get(f"{url}{state_id}/").data["name"] == "Doing"
        assert client.patch(f"{url}{state_id}/", {"name": "In progress"}, format="json").data["name"] == "In progress"
        assert client.delete(f"{url}{state_id}/").status_code == 204

    @pytest.mark.django_db
    def test_one_default_per_project(self, setup):
        client, url = setup["client"], setup["url"]
        created = client.post(
            url, {"name": "Next", "color": "#000000", "group": "unstarted", "default": True}, format="json"
        )
        assert created.status_code == 200
        assert defaults(setup["project"]) == ["Next"]
        moved = client.patch(f"{url}{setup['todo'].id}/", {"default": True}, format="json")
        assert moved.status_code == 200
        assert defaults(setup["project"]) == ["Todo"]

    @pytest.mark.django_db
    def test_a_refused_state_leaves_the_default_alone(self, setup):
        client, url = setup["client"], setup["url"]
        body = {
            "name": "Imported",
            "color": "#000000",
            "group": "started",
            "external_id": "J-1",
            "external_source": "jira",
        }
        assert client.post(url, body, format="json").status_code == 200
        again = client.post(url, {**body, "name": "Imported again", "default": True}, format="json")
        assert again.status_code == 409
        same_name = client.post(
            url, {"name": "Todo", "color": "#000000", "group": "started", "default": True}, format="json"
        )
        assert same_name.status_code == 409
        assert defaults(setup["project"]) == ["Todo"]

    @pytest.mark.django_db
    def test_triage_states_cant_be_made(self, setup):
        client, url = setup["client"], setup["url"]
        assert client.post(url, {"name": "T", "color": "#000000", "group": "triage"}, format="json").status_code == 400
        made = client.post(
            url, {"name": "Sneaky", "color": "#000000", "group": "backlog", "is_triage": True}, format="json"
        )
        assert made.status_code == 200
        assert not State.all_state_objects.get(pk=made.data["id"]).is_triage

    @pytest.mark.django_db
    def test_what_cant_be_deleted(self, setup):
        client, url = setup["client"], setup["url"]
        assert client.delete(f"{url}{setup['todo'].id}/").status_code == 400  # the default
        busy = State.objects.create(
            name="Busy", project=setup["project"], workspace=setup["project"].workspace, group="started"
        )
        Issue.objects.create(name="Work", project=setup["project"], state=busy)
        assert client.delete(f"{url}{busy.id}/").status_code == 400  # still has work items
        assert State.objects.filter(pk=busy.pk).exists()

    @pytest.mark.django_db
    def test_external_ids_stay_unique_on_change(self, setup):
        client, url = setup["client"], setup["url"]
        base = {"color": "#000000", "group": "started", "external_source": "jira"}
        client.post(url, {**base, "name": "A", "external_id": "A-1"}, format="json")
        second = client.post(url, {**base, "name": "B", "external_id": "B-1"}, format="json").data
        clash = client.patch(f"{url}{second['id']}/", {"external_id": "A-1", "external_source": "jira"}, format="json")
        assert clash.status_code == 409
