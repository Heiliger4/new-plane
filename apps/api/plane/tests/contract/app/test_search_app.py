"""Search: people find what's in their own projects, and nothing from projects they aren't in."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Cycle, Issue, Module, Page, Project, ProjectMember, ProjectPage, State, User
from plane.db.models import IssueView, WorkspaceMember


def person(workspace, project=None, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"s-{uid}@eaglelionsystems.com", username=f"s_{uid}", first_name="Searcher", display_name=f"s{uid}"
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Atlas", identifier="ATL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    issue = Issue.objects.create(name="Quokka migration", project=project, state=state)
    Cycle.objects.create(name="Quokka sprint", project=project, owned_by=create_user)
    Module.objects.create(name="Quokka module", project=project)
    IssueView.objects.create(name="Quokka view", project=project, workspace=workspace, query={}, owned_by=create_user)
    page = Page.objects.create(name="Quokka notes", workspace=workspace, owned_by=create_user)
    ProjectPage.objects.create(page=page, project=project, workspace=workspace)
    _, insider = person(workspace, project)
    _, colleague = person(workspace)
    return {"workspace": workspace, "project": project, "issue": issue, "insider": insider, "colleague": colleague}


def found(response, entity):
    return [row["name"] for row in response.data["results"][entity]]


@pytest.mark.contract
class TestGlobalSearch:
    @pytest.mark.django_db
    def test_members_find_their_projects_content(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/search/"
        response = setup["insider"].get(url, {"search": "Quokka"})
        assert response.status_code == 200
        assert found(response, "issue") == ["Quokka migration"]
        assert found(response, "cycle") == ["Quokka sprint"]
        assert found(response, "module") == ["Quokka module"]
        by_id = setup["insider"].get(url, {"search": f"ATL-{setup['issue'].sequence_id}", "entities": "issue"})
        assert found(by_id, "issue") == ["Quokka migration"]
        only = setup["insider"].get(
            url, {"search": "Quokka", "entities": "issue,unknown", "project_id": str(setup["project"].id)}
        )
        assert list(only.data["results"]) == ["issue"]

    @pytest.mark.django_db
    def test_colleagues_outside_the_project_find_nothing(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/search/"
        response = setup["colleague"].get(url, {"search": "Quokka"})
        assert response.status_code == 200
        assert "Quokka" not in str(response.data)


@pytest.mark.contract
class TestMentionsAndPickers:
    @pytest.mark.django_db
    def test_entity_search_inside_a_project(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/entity-search/"
        params = {
            "query": "Quokka",
            "query_type": "issue,cycle,module,page,project,user_mention",
            "project_id": str(setup["project"].id),
            "count": 5,
        }
        response = setup["insider"].get(url, params)
        assert response.status_code == 200, response.data
        assert "Quokka migration" in str(response.data["issue"])

    @pytest.mark.django_db
    def test_entity_search_across_the_workspace(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/entity-search/"
        response = setup["insider"].get(url, {"query": "Searcher", "query_type": "user_mention,project,issue"})
        assert response.status_code == 200, response.data
        colleague = setup["colleague"].get(url, {"query": "Quokka", "query_type": "issue,cycle,module,page"})
        assert colleague.status_code == 200
        assert "Quokka" not in str(colleague.data)

    @pytest.mark.django_db
    def test_work_item_picker(self, setup):
        url = f"/api/workspaces/{setup['workspace'].slug}/projects/{setup['project'].id}/search-issues/"
        response = setup["insider"].get(url, {"search": "Quokka"})
        assert response.status_code == 200
        assert [row["name"] for row in response.data] == ["Quokka migration"]
        for flag in ("parent", "issue_relation", "sub_issue", "cycle"):
            params = {"search": "Quokka", flag: "true", "issue_id": str(setup["issue"].id)}
            assert setup["insider"].get(url, params).status_code == 200, flag
        assert setup["colleague"].get(url, {"search": "Quokka"}).data in ([], None) or "Quokka" not in str(
            setup["colleague"].get(url, {"search": "Quokka"}).data
        )
