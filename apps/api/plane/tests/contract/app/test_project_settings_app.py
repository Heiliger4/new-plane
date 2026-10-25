"""Projects in the app: listing for guests and pages, settings changes, identifiers, favorites, my preferences."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Intake, Project, ProjectIdentifier, ProjectMember, User, UserFavorite, WorkspaceMember


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with (
        mock.patch("plane.app.views.project.base.model_activity.delay"),
        mock.patch("plane.app.views.project.base.webhook_activity.delay"),
    ):
        yield
    cache.clear()


def person(workspace, role, project=None):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"ps-{uid}@eaglelionsystems.com", username=f"ps_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    mine = Project.objects.create(name="Ops", identifier="OPS", workspace=workspace)
    ProjectIdentifier.objects.create(name="OPS", project=mine, workspace=workspace)
    other = Project.objects.create(name="Board", identifier="BRD", workspace=workspace)
    ProjectMember.objects.create(project=mine, member=create_user, role=20, is_active=True)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "mine": mine,
        "other": other,
        "admin": admin,
        "admin_user": create_user,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestProjectListing:
    @pytest.mark.django_db
    def test_guests_see_only_their_projects_and_pages_work(self, setup):
        _, guest = person(setup["workspace"], 5, setup["mine"])
        detail = f"{setup['base']}/projects/details/"
        assert [p["name"] for p in guest.get(detail).data] == ["Ops"]
        paged = setup["admin"].get(detail, {"per_page": 1, "cursor": "1:0:0"})
        assert paged.status_code == 200 and "results" in paged.data


@pytest.mark.contract
class TestProjectChanges:
    @pytest.mark.django_db
    def test_intake_and_archived_projects(self, setup):
        url = f"{setup['base']}/projects/{setup['mine'].id}/"
        assert setup["admin"].patch(url, {"inbox_view": True}, format="json").status_code == 200
        assert Intake.objects.filter(project=setup["mine"], is_default=True).exists()
        Project.objects.filter(pk=setup["mine"].pk).update(archived_at=timezone.now())
        assert setup["admin"].patch(url, {"name": "Nope"}, format="json").status_code == 400


@pytest.mark.contract
class TestIdentifiers:
    @pytest.mark.django_db
    def test_check_and_release(self, setup):
        url = f"{setup['base']}/project-identifiers/"
        admin = setup["admin"]
        assert admin.get(url).status_code == 400
        assert admin.get(url, {"name": "ops"}).data["exists"] == 1
        assert admin.delete(url, {"name": ""}, format="json").status_code == 400
        assert admin.delete(url, {"name": "OPS"}, format="json").status_code == 400  # still in use
        ProjectIdentifier.objects.create(name="OLD", project=setup["other"], workspace=setup["workspace"])
        _, member = person(setup["workspace"], 15)
        assert member.delete(url, {"name": "OLD"}, format="json").status_code == 403
        assert admin.delete(url, {"name": "OLD"}, format="json").status_code == 204
        assert not ProjectIdentifier.objects.filter(name="OLD").exists()


@pytest.mark.contract
class TestMyProjectExtras:
    @pytest.mark.django_db
    def test_favorites_and_preferences(self, setup):
        admin, base, mine = setup["admin"], setup["base"], setup["mine"]
        assert (
            admin.post(f"{base}/user-favorite-projects/", {"project": str(mine.id)}, format="json").status_code == 204
        )
        assert UserFavorite.objects.filter(entity_type="project", entity_identifier=mine.id).exists()
        assert admin.delete(f"{base}/user-favorite-projects/{mine.id}/").status_code == 204
        prefs = f"{base}/projects/{mine.id}/project-views/"
        body = {"view_props": {"layout": "kanban"}, "preferences": {"pages": {"block_display": False}}, "sort_order": 5}
        assert admin.post(prefs, body, format="json").status_code == 204
        membership = ProjectMember.objects.get(project=mine, member=setup["admin_user"])
        assert membership.view_props == {"layout": "kanban"} and membership.sort_order == 5
        _, outsider = person(setup["workspace"], 15)
        assert outsider.post(prefs, body, format="json").status_code == 403
