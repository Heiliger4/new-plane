"""Favorites show only what you can open; saved views are private to whoever made them."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    Issue,
    IssueView,
    Page,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    User,
    UserFavorite,
    Workspace,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with (
        mock.patch("plane.app.views.view.base.recent_visited_task.delay"),
    ):
        yield
    cache.clear()


def person(workspace, role=15, project=None):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"fv-{uid}@eaglelionsystems.com", username=f"fv_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    mine = Project.objects.create(name="Mine", identifier="MIN", workspace=workspace)
    hidden = Project.objects.create(name="Board pay", identifier="BRD", workspace=workspace)
    ProjectMember.objects.create(project=mine, member=create_user, role=20, is_active=True)
    dawit, dawit_client = person(workspace, project=mine)
    ProjectMember.objects.create(project=hidden, member=create_user, role=20, is_active=True)
    elsewhere = Workspace.objects.create(name="Rival", slug=f"rival-{uuid4().hex[:6]}", owner=create_user)
    rival_project = Project.objects.create(name="Rival secret", identifier="RIV", workspace=elsewhere)
    return {
        "workspace": workspace,
        "mine": mine,
        "hidden": hidden,
        "rival_project": rival_project,
        "admin": create_user,
        "dawit": dawit,
        "client": dawit_client,
        "url": f"/api/workspaces/{workspace.slug}/user-favorites/",
    }


@pytest.mark.contract
class TestFavorites:
    @pytest.mark.django_db
    def test_my_things(self, setup):
        client, url, mine = setup["client"], setup["url"], setup["mine"]
        cycle = Cycle.objects.create(name="Sprint 1", project=mine, owned_by=setup["dawit"])
        page = Page.objects.create(name="Plan", workspace=setup["workspace"], owned_by=setup["dawit"])
        ProjectPage.objects.create(page=page, project=mine, workspace=setup["workspace"])
        view = IssueView.objects.create(
            name="My urgent", project=mine, workspace=setup["workspace"], owned_by=setup["dawit"]
        )
        for entity_type, entity in (("project", mine), ("cycle", cycle), ("page", page), ("view", view)):
            body = {"entity_type": entity_type, "entity_identifier": str(entity.id), "project_id": str(mine.id)}
            assert client.post(url, body, format="json").status_code == 200, entity_type
        folder = client.post(url, {"entity_type": "folder", "is_folder": True, "name": "Work"}, format="json")
        assert folder.status_code == 200
        listed = str(client.get(url).data)
        assert all(name in listed for name in ("Mine", "Sprint 1", "Plan", "My urgent"))

    @pytest.mark.django_db
    def test_nothing_i_cant_open(self, setup):
        client, url, ws = setup["client"], setup["url"], setup["workspace"]
        private_page = Page.objects.create(name="Layoffs", workspace=ws, owned_by=setup["admin"], access=1)
        ProjectPage.objects.create(page=private_page, project=setup["mine"], workspace=ws)
        their_view = IssueView.objects.create(
            name="Admin's view", project=setup["mine"], workspace=ws, owned_by=setup["admin"]
        )
        for entity_type, entity in (
            ("project", setup["rival_project"]),
            ("project", setup["hidden"]),
            ("page", private_page),
            ("view", their_view),
        ):
            body = {"entity_type": entity_type, "entity_identifier": str(entity.id)}
            assert client.post(url, body, format="json").status_code == 404, entity.name
        # a favorite stored before this rule shows no name
        UserFavorite.objects.create(
            user=setup["dawit"], workspace=ws, entity_type="project", entity_identifier=setup["rival_project"].id
        )
        assert "Rival secret" not in str(client.get(url).data)


@pytest.mark.contract
class TestSavedViews:
    @pytest.mark.django_db
    def test_workspace_views_are_private(self, setup):
        base = f"/api/workspaces/{setup['workspace'].slug}/views/"
        admin = APIClient()
        admin.force_authenticate(user=setup["admin"])
        created = setup["client"].post(base, {"name": "Due soon", "filters": {}}, format="json")
        assert created.status_code == 201, created.data
        view_id = created.data["id"]
        assert setup["client"].get(f"{base}{view_id}/").status_code == 200
        assert admin.get(f"{base}{view_id}/").status_code == 404
        assert admin.patch(f"{base}{view_id}/", {"name": "x"}, format="json").status_code in (403, 404)
        assert "Due soon" not in str(admin.get(base).data)
        IssueView.objects.filter(pk=view_id).update(is_locked=True)
        assert setup["client"].patch(f"{base}{view_id}/", {"name": "x"}, format="json").status_code == 400
        IssueView.objects.filter(pk=view_id).update(is_locked=False)
        assert setup["client"].patch(f"{base}{view_id}/", {"name": "Due this week"}, format="json").status_code == 200
        assert admin.delete(f"{base}{view_id}/").status_code in (403, 404)
        assert setup["client"].delete(f"{base}{view_id}/").status_code == 204

    @pytest.mark.django_db
    def test_project_views(self, setup):
        mine = setup["mine"]
        base = f"/api/workspaces/{setup['workspace'].slug}/projects/{mine.id}/views/"
        created = setup["client"].post(base, {"name": "Bugs"}, format="json")
        assert created.status_code == 201, created.data
        view_id = created.data["id"]
        assert setup["client"].get(base).status_code == 200
        assert setup["client"].get(f"{base}{view_id}/").data["name"] == "Bugs"
        their = IssueView.objects.create(
            name="Theirs", project=mine, workspace=setup["workspace"], owned_by=setup["admin"]
        )
        assert setup["client"].get(f"{base}{their.id}/").status_code == 404
        IssueView.objects.filter(pk=view_id).update(is_locked=True)
        assert setup["client"].patch(f"{base}{view_id}/", {"name": "x"}, format="json").status_code == 400
        favorites = f"/api/workspaces/{setup['workspace'].slug}/projects/{mine.id}/user-favorite-views/"
        assert setup["client"].post(favorites, {"view": view_id}, format="json").status_code == 204
        assert setup["client"].delete(f"{favorites}{view_id}/").status_code == 204

    @pytest.mark.django_db
    def test_workspace_wide_work_items(self, setup):
        state = State.objects.create(name="T", project=setup["mine"], workspace=setup["workspace"], group="started")
        Issue.objects.create(name="Visible to Dawit", project=setup["mine"], state=state)
        hidden_state = State.objects.create(
            name="T", project=setup["hidden"], workspace=setup["workspace"], group="started"
        )
        Issue.objects.create(name="Board only", project=setup["hidden"], state=hidden_state)
        response = setup["client"].get(f"/api/workspaces/{setup['workspace'].slug}/issues/")
        assert response.status_code == 200
        assert "Visible to Dawit" in str(response.data) and "Board only" not in str(response.data)


@pytest.mark.contract
class TestFavoriteFolders:
    @pytest.mark.django_db
    def test_folders_rename_move_and_remove(self, setup):
        client, url, mine = setup["client"], setup["url"], setup["mine"]
        folder = client.post(url, {"entity_type": "folder", "is_folder": True, "name": "Work"}, format="json").data
        body = {"entity_type": "project", "entity_identifier": str(mine.id), "project_id": str(mine.id)}
        first = client.post(url, body, format="json")
        again = client.post(url, body, format="json")
        assert again.status_code == 200 and again.data["id"] == first.data["id"]  # already a favorite
        moved = client.patch(f"{url}{first.data['id']}/", {"parent": folder["id"]}, format="json")
        assert moved.status_code == 200
        grouped = client.get(f"{url}{folder['id']}/group/")
        assert [item["id"] for item in grouped.data] == [first.data["id"]]
        assert client.patch(f"{url}{folder['id']}/", {"sequence": "first"}, format="json").status_code == 400
        assert client.delete(f"{url}{first.data['id']}/").status_code == 204
        assert not UserFavorite.objects.filter(pk=first.data["id"]).exists()
        assert client.post(url, {"entity_type": "folder", "is_folder": "maybe"}, format="json").status_code == 400


@pytest.mark.contract
class TestSidebarPreferences:
    @pytest.mark.django_db
    def test_pins_and_order(self, setup):
        client = setup["client"]
        url = f"/api/workspaces/{setup['workspace'].slug}/sidebar-preferences/"
        preferences = client.get(url)
        assert preferences.status_code == 200 and preferences.data
        key = next(iter(preferences.data))
        changed = client.patch(
            url, [{"key": key, "is_pinned": True, "sort_order": 5}, {"is_pinned": True}, {"key": "nope"}], format="json"
        )
        assert changed.status_code == 200
        assert client.get(url).data[key] == {"is_pinned": True, "sort_order": 5}
