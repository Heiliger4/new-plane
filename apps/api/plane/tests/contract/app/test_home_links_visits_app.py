"""Home screen: each person's quick links and their recently visited work items, pages and projects."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    User,
    UserRecentVisit,
    WorkspaceMember,
    WorkspaceUserLink,
)


@pytest.fixture
def setup(db, workspace, create_user):
    client = APIClient()
    client.force_authenticate(user=create_user)
    uid = uuid4().hex[:6]
    other = User.objects.create(email=f"o-{uid}@eaglelionsystems.com", username=f"o_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=other, role=15)
    other_client = APIClient()
    other_client.force_authenticate(user=other)
    return {
        "workspace": workspace,
        "user": create_user,
        "client": client,
        "other": other_client,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestQuickLinks:
    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        url, client = f"{setup['base']}/quick-links/", setup["client"]
        created = client.post(url, {"url": "docs.example.com/handbook", "title": "Handbook"}, format="json")
        assert created.status_code == 201, created.data
        assert created.data["url"] == "http://docs.example.com/handbook"
        link_id = str(created.data["id"])
        assert client.post(url, {"url": "http://docs.example.com/handbook"}, format="json").status_code == 400
        assert client.post(url, {"url": "not a url"}, format="json").status_code == 400
        assert link_id in str(client.get(url).data)
        assert client.get(f"{url}{link_id}/").status_code == 200
        renamed = client.patch(f"{url}{link_id}/", {"title": "Team handbook"}, format="json")
        assert renamed.status_code == 200 and renamed.data["title"] == "Team handbook"
        assert client.delete(f"{url}{link_id}/").status_code == 204
        assert not WorkspaceUserLink.objects.filter(pk=link_id).exists()

    @pytest.mark.django_db
    def test_links_are_personal(self, setup):
        url = f"{setup['base']}/quick-links/"
        link = setup["client"].post(url, {"url": "https://private.example.com"}, format="json").data
        assert "private.example.com" not in str(setup["other"].get(url).data)
        assert setup["other"].patch(f"{url}{link['id']}/", {"title": "x"}, format="json").status_code in (403, 404)
        assert setup["other"].delete(f"{url}{link['id']}/").status_code == 404
        assert WorkspaceUserLink.objects.filter(pk=link["id"]).exists()


@pytest.mark.contract
class TestRecentVisits:
    @pytest.mark.django_db
    def test_my_recent_work_items_pages_and_projects(self, setup):
        ws, user = setup["workspace"], setup["user"]
        project = Project.objects.create(name="Recent", identifier="REC", workspace=ws, created_by=user)
        ProjectMember.objects.create(project=project, member=user, role=20, is_active=True)
        state = State.objects.create(name="T", project=project, workspace=ws, group="unstarted")
        issue = Issue.objects.create(name="Visited item", project=project, state=state)
        page = Page.objects.create(name="Visited page", workspace=ws, owned_by=user)
        ProjectPage.objects.create(page=page, project=project, workspace=ws)
        for name, entity in (("issue", issue), ("page", page), ("project", project)):
            UserRecentVisit.objects.create(
                workspace=ws, user=user, entity_name=name, entity_identifier=entity.id, project=project
            )
        visits = setup["client"].get(f"{setup['base']}/recent-visits/")
        assert visits.status_code == 200
        text = str(visits.data)
        assert "Visited item" in text and "Visited page" in text and "Recent" in text
        only_pages = setup["client"].get(f"{setup['base']}/recent-visits/", {"entity_name": "page"})
        assert "Visited item" not in str(only_pages.data)
        # someone else's history stays theirs
        assert "Visited item" not in str(setup["other"].get(f"{setup['base']}/recent-visits/").data)

    @pytest.mark.django_db
    def test_leaving_a_project_hides_its_visits(self, setup):
        ws, user = setup["workspace"], setup["user"]
        project = Project.objects.create(name="Left", identifier="LFT", workspace=ws, created_by=user)
        membership = ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        state = State.objects.create(name="T", project=project, workspace=ws, group="unstarted")
        issue = Issue.objects.create(name="Secret plan", project=project, state=state)
        UserRecentVisit.objects.create(
            workspace=ws, user=user, entity_name="issue", entity_identifier=issue.id, project=project
        )
        url = f"{setup['base']}/recent-visits/"
        assert "Secret plan" in str(setup["client"].get(url).data)
        ProjectMember.objects.filter(pk=membership.pk).update(is_active=False)
        assert "Secret plan" not in str(setup["client"].get(url).data)
