"""The public REST API (/api/v1/, X-API-Key): work items and what hangs off them, modules, sprints, intake."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    Cycle,
    CycleIssue,
    Intake,
    Issue,
    IssueComment,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """The API key's rate limit (60/min) is counted in the cache; these tests make many calls with one key."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="API Project",
        identifier="API",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
        module_view=True,
        cycle_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(
            name=group.title(), project=project, workspace=project.workspace, group=group, default=group == "backlog"
        )
        for group in ("backlog", "started", "completed")
    }


@pytest.fixture
def issue(project, states, create_user):
    return Issue.objects.create(name="API item", project=project, state=states["backlog"], created_by=create_user)


@pytest.fixture
def outsider_client(db, workspace):
    """An API key of a workspace member who isn't in the project."""
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"out-{uid}@eaglelionsystems.com", username=f"out_{uid}", first_name="Out")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    token = APIToken.objects.create(user=user, label="outsider")
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token.plain_token)
    return client


def v1(workspace, project=None, path=""):
    if project is None:
        return f"/api/v1/workspaces/{workspace.slug}/{path}"
    return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/{path}"


@pytest.mark.contract
class TestKeys:
    @pytest.mark.django_db
    def test_no_key_or_a_wrong_key(self, workspace, project):
        refused = (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        assert APIClient().get(v1(workspace, project, "work-items/")).status_code in refused
        client = APIClient()
        client.credentials(HTTP_X_API_KEY="plane_api_wrong")
        assert client.get(v1(workspace, project, "work-items/")).status_code in refused

    @pytest.mark.django_db
    def test_an_expired_or_revoked_key(self, workspace, project, create_user):
        token = APIToken.objects.create(user=create_user, label="old", is_active=False)
        client = APIClient()
        client.credentials(HTTP_X_API_KEY=token.plain_token)
        refused = (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
        assert client.get(v1(workspace, project, "work-items/")).status_code in refused

    @pytest.mark.django_db
    def test_outsiders_cant_reach_the_project(self, workspace, project, issue, outsider_client):
        assert outsider_client.get(v1(workspace, project, "work-items/")).status_code == status.HTTP_403_FORBIDDEN
        response = outsider_client.post(v1(workspace, project, "work-items/"), {"name": "x"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestWorkItems:
    @pytest.mark.django_db
    def test_create_read_update_delete(self, api_key_client, workspace, project, states):
        url = v1(workspace, project, "work-items/")
        response = api_key_client.post(
            url, {"name": "Created by script", "priority": "high", "state": str(states["started"].id)}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        item = response.data["id"]
        assert api_key_client.get(f"{url}{item}/").data["name"] == "Created by script"
        response = api_key_client.patch(f"{url}{item}/", {"priority": "low"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert Issue.objects.get(pk=item).priority == "low"
        assert api_key_client.delete(f"{url}{item}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_external_ids_are_unique(self, api_key_client, workspace, project):
        url = v1(workspace, project, "work-items/")
        body = {"name": "Imported", "external_id": "JIRA-1", "external_source": "jira"}
        assert api_key_client.post(url, body, format="json").status_code == status.HTTP_201_CREATED
        assert api_key_client.post(url, body, format="json").status_code == status.HTTP_409_CONFLICT

    @pytest.mark.django_db
    def test_bad_input(self, api_key_client, workspace, project):
        url = v1(workspace, project, "work-items/")
        assert api_key_client.post(url, {"name": ""}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        assert api_key_client.post(url, {"name": "x", "priority": "panic"}, format="json").status_code == 400

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "params",
        [
            {},
            {"order_by": "priority"},
            {"order_by": "-state__group"},
            {"order_by": "labels__name"},
            {"order_by": "-assignees__first_name"},
            {"expand": "assignees,labels,state"},
            {"fields": "id,name"},
            {"per_page": 1},
        ],
    )
    def test_list(self, api_key_client, workspace, project, issue, params):
        response = api_key_client.get(v1(workspace, project, "work-items/"), params)
        assert response.status_code == status.HTTP_200_OK, response.data

    @pytest.mark.django_db
    def test_identifier_and_search(self, api_key_client, workspace, project, issue):
        response = api_key_client.get(v1(workspace, path=f"work-items/{project.identifier}-{issue.sequence_id}/"))
        assert response.status_code == status.HTTP_200_OK and str(response.data["id"]) == str(issue.id)
        response = api_key_client.get(v1(workspace, path="work-items/search/"), {"search": "API"})
        assert response.status_code == status.HTTP_200_OK
        assert any(str(issue.id) == str(item["id"]) for item in response.data["issues"])

    @pytest.mark.django_db
    def test_legacy_issue_paths_still_work(self, api_key_client, workspace, project, issue):
        assert api_key_client.get(v1(workspace, project, "issues/")).status_code == status.HTTP_200_OK
        assert api_key_client.get(v1(workspace, project, f"issues/{issue.id}/")).status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestAroundAWorkItem:
    @pytest.mark.django_db
    def test_comments(self, api_key_client, workspace, project, issue):
        url = v1(workspace, project, f"work-items/{issue.id}/comments/")
        response = api_key_client.post(url, {"comment_html": "<p>From a script</p>"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        comment = response.data["id"]
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        assert api_key_client.get(f"{url}{comment}/").status_code == status.HTTP_200_OK
        response = api_key_client.patch(f"{url}{comment}/", {"comment_html": "<p>Edited</p>"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert api_key_client.delete(f"{url}{comment}/").status_code == status.HTTP_204_NO_CONTENT
        assert not IssueComment.objects.filter(pk=comment).exists()

    @pytest.mark.django_db
    def test_links(self, api_key_client, workspace, project, issue):
        url = v1(workspace, project, f"work-items/{issue.id}/links/")
        response = api_key_client.post(url, {"url": "https://example.com/spec"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        link = response.data["id"]
        # the same link twice is refused
        assert api_key_client.post(url, {"url": "https://example.com/spec"}, format="json").status_code == 400
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        assert api_key_client.get(f"{url}{link}/").status_code == status.HTTP_200_OK
        assert api_key_client.patch(f"{url}{link}/", {"title": "Spec"}, format="json").status_code == 200
        assert api_key_client.delete(f"{url}{link}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_activities(self, api_key_client, workspace, project, issue):
        url = v1(workspace, project, f"work-items/{issue.id}/activities/")
        assert api_key_client.get(url).status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_relations(self, api_key_client, workspace, project, issue, states):
        other = Issue.objects.create(name="Other", project=project, state=states["backlog"])
        url = v1(workspace, project, f"work-items/{issue.id}/relations/")
        response = api_key_client.post(url, {"relation_type": "blocking", "issues": [str(other.id)]}, format="json")
        assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), response.data
        assert api_key_client.get(url).status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_attachment_upload_flow(self, api_key_client, workspace, project, issue):
        url = v1(workspace, project, f"work-items/{issue.id}/attachments/")
        response = api_key_client.post(
            url, {"name": "spec.pdf", "type": "application/pdf", "size": 1000}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        attachment = response.data["asset_id"]
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        with mock.patch("plane.api.views.issue.get_asset_object_metadata.delay"):
            assert api_key_client.patch(f"{url}{attachment}/", {}, format="json").status_code == 204
        assert api_key_client.get(f"{url}{attachment}/").status_code == status.HTTP_302_FOUND
        assert api_key_client.delete(f"{url}{attachment}/").status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.contract
class TestProjectsStatesLabelsMembers:
    @pytest.mark.django_db
    def test_states(self, api_key_client, workspace, project, states):
        url = v1(workspace, project, "states/")
        response = api_key_client.post(url, {"name": "Review", "color": "#7d1530", "group": "started"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        state = response.data["id"]
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        assert api_key_client.patch(f"{url}{state}/", {"name": "In review"}, format="json").status_code == 200
        assert api_key_client.delete(f"{url}{state}/").status_code == status.HTTP_204_NO_CONTENT
        # a state with work items can't go
        busy = api_key_client.delete(f"{url}{states['backlog'].id}/")
        assert busy.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_project_details(self, api_key_client, workspace, project, issue):
        assert api_key_client.get(v1(workspace, project)).status_code == status.HTTP_200_OK
        assert api_key_client.get(v1(workspace, project, "summary/")).status_code == status.HTTP_200_OK
        response = api_key_client.patch(v1(workspace, project), {"description": "Updated"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert api_key_client.post(v1(workspace, project, "archive/")).status_code == status.HTTP_204_NO_CONTENT
        assert api_key_client.delete(v1(workspace, project, "archive/")).status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_members(self, api_key_client, workspace, project):
        assert api_key_client.get(v1(workspace, project, "members/")).status_code == status.HTTP_200_OK
        assert api_key_client.get(v1(workspace, project, "project-members/")).status_code == status.HTTP_200_OK
        assert api_key_client.get(v1(workspace, path="members/")).status_code == status.HTTP_200_OK


@pytest.mark.contract
class TestModulesAndSprints:
    @pytest.mark.django_db
    def test_module_life_cycle(self, api_key_client, workspace, project, issue):
        url = v1(workspace, project, "modules/")
        response = api_key_client.post(url, {"name": "Payments"}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        module = response.data["id"]
        # a second module with the same name is refused
        assert api_key_client.post(url, {"name": "Payments"}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        assert api_key_client.patch(f"{url}{module}/", {"description": "x"}, format="json").status_code == 200

        items = f"{url}{module}/module-issues/"
        response = api_key_client.post(items, {"issues": [str(issue.id)]}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert ModuleIssue.objects.filter(module_id=module, issue=issue).exists()
        assert api_key_client.get(items).status_code == status.HTTP_200_OK
        assert api_key_client.delete(f"{items}{issue.id}/").status_code == status.HTTP_204_NO_CONTENT

        Module.objects.filter(pk=module).update(status="completed")
        assert api_key_client.post(f"{url}{module}/archive/").status_code == status.HTTP_204_NO_CONTENT
        assert api_key_client.get(v1(workspace, project, "archived-modules/")).status_code == status.HTTP_200_OK
        unarchive = v1(workspace, project, f"archived-modules/{module}/unarchive/")
        assert api_key_client.delete(unarchive).status_code == status.HTTP_204_NO_CONTENT
        assert api_key_client.delete(f"{url}{module}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_sprint_items_and_transfer(self, api_key_client, workspace, project, issue, create_user):
        first = Cycle.objects.create(name="Sprint 1", project=project, workspace=workspace, owned_by=create_user)
        second = Cycle.objects.create(name="Sprint 2", project=project, workspace=workspace, owned_by=create_user)
        items = v1(workspace, project, f"cycles/{first.id}/cycle-issues/")
        response = api_key_client.post(items, {"issues": [str(issue.id)]}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert api_key_client.get(items).status_code == status.HTTP_200_OK
        transfer = v1(workspace, project, f"cycles/{first.id}/transfer-issues/")
        response = api_key_client.post(transfer, {"new_cycle_id": str(second.id)}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert CycleIssue.objects.filter(cycle=second, issue=issue).exists()
        assert (
            api_key_client.delete(v1(workspace, project, f"cycles/{second.id}/cycle-issues/{issue.id}/")).status_code
            == 204
        )


@pytest.mark.contract
class TestIntake:
    @pytest.mark.django_db
    def test_submit_list_update_and_delete(self, api_key_client, workspace, project):
        Intake.objects.create(name="Requests", project=project, workspace=workspace, is_default=True)
        url = v1(workspace, project, "intake-issues/")
        assert api_key_client.post(url, {"issue": {}}, format="json").status_code == status.HTTP_400_BAD_REQUEST
        assert api_key_client.post(url, {"issue": {"name": "x", "priority": "panic"}}, format="json").status_code == 400
        response = api_key_client.post(url, {"issue": {"name": "Login broken", "priority": "high"}}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        issue_id = response.data["issue"]
        assert api_key_client.get(url).status_code == status.HTTP_200_OK
        assert api_key_client.get(f"{url}{issue_id}/").status_code == status.HTTP_200_OK
        response = api_key_client.patch(f"{url}{issue_id}/", {"issue": {"name": "Login fails"}}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert api_key_client.delete(f"{url}{issue_id}/").status_code == status.HTTP_204_NO_CONTENT

    @pytest.mark.django_db
    def test_intake_switched_off(self, api_key_client, workspace, project):
        Project.objects.filter(pk=project.pk).update(intake_view=False)
        url = v1(workspace, project, "intake-issues/")
        response = api_key_client.post(url, {"issue": {"name": "x"}}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
