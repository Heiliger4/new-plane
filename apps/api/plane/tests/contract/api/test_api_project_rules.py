"""Public API projects: what a new or changed project may contain, and who it may name as lead or default assignee."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import Estimate, Intake, Project, ProjectMember, State, User, Workspace, WorkspaceMember


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with (
        mock.patch("plane.api.views.project.model_activity.delay"),
        mock.patch("plane.api.views.project.webhook_activity.delay"),
    ):
        yield
    cache.clear()


def person(workspace, role=15, active=True):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"pr-{uid}@eaglelionsystems.com", username=f"pr_{uid}", first_name="P")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, is_active=active)
    return user


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    project = Project.objects.create(name="Rules", identifier="RUL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    return {
        "workspace": workspace,
        "project": project,
        "admin": admin,
        "list": f"/api/v1/workspaces/{workspace.slug}/projects/",
        "detail": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/",
    }


@pytest.mark.contract
class TestCreatingProjects:
    @pytest.mark.django_db
    def test_a_project_gets_an_icon_and_default_assignee(self, setup):
        colleague = person(setup["workspace"])
        created = setup["admin"].post(
            setup["list"], {"name": "Fresh", "identifier": "fre", "default_assignee": str(colleague.id)}, format="json"
        )
        assert created.status_code == 201, created.data
        project = Project.objects.get(pk=created.data["id"])
        assert project.identifier == "FRE" and project.default_assignee_id == colleague.id
        assert project.logo_props["in_use"] == "icon"

    @pytest.mark.django_db
    def test_bad_names_and_people_are_refused(self, setup):
        removed = person(setup["workspace"], active=False)
        outsider = User.objects.create(email="n@elsewhere.test", username="n_elsewhere")
        bad = [
            {"name": "<Bad>", "identifier": "BAD"},
            {"name": "Fine", "identifier": "<B>"},
            {"name": "Fine", "identifier": "FIN", "default_assignee": str(outsider.id)},
            {"name": "Fine", "identifier": "FIN", "default_assignee": str(removed.id)},
            {"name": "Fine", "identifier": "FIN", "project_lead": str(removed.id)},
        ]
        for body in bad:
            assert setup["admin"].post(setup["list"], body, format="json").status_code == 400, body
        assert not Project.objects.filter(identifier="FIN").exists()

    @pytest.mark.django_db
    def test_a_taken_identifier_is_refused(self, setup):
        assert (
            setup["admin"].post(setup["list"], {"name": "One", "identifier": "DUP"}, format="json").status_code == 201
        )
        again = setup["admin"].post(setup["list"], {"name": "Two", "identifier": "DUP"}, format="json")
        assert again.status_code in (400, 409)
        assert Project.objects.filter(identifier="DUP").count() == 1


@pytest.mark.contract
class TestChangingProjects:
    @pytest.mark.django_db
    def test_rename_and_turn_on_intake(self, setup):
        changed = setup["admin"].patch(setup["detail"], {"name": "Renamed", "intake_view": True}, format="json")
        assert changed.status_code == 200, changed.data
        assert changed.data["name"] == "Renamed" and changed.data["intake_view"] is True
        assert Intake.objects.filter(project=setup["project"], is_default=True).exists()

    @pytest.mark.django_db
    def test_bad_changes_are_refused(self, setup):
        other = Project.objects.create(name="Other", identifier="OTR", workspace=setup["workspace"])
        foreign_state = State.objects.create(name="X", project=other, workspace=setup["workspace"], group="started")
        assert setup["admin"].patch(setup["detail"], {"name": "<x>"}, format="json").status_code == 400
        moved = setup["admin"].patch(setup["detail"], {"default_state": str(foreign_state.id)}, format="json")
        assert moved.status_code == 400
        removed = person(setup["workspace"], active=False)
        assert (
            setup["admin"].patch(setup["detail"], {"default_assignee": str(removed.id)}, format="json").status_code
            == 400
        )

    @pytest.mark.django_db
    def test_the_estimate_scale_cant_be_switched(self, setup):
        setup["project"].refresh_from_db()
        own = setup["project"].estimate_id  # every project keeps its copy of the workspace scale
        scale = Estimate.objects.create(name="Other scale", project=setup["project"], workspace=setup["workspace"])
        response = setup["admin"].patch(setup["detail"], {"estimate": str(scale.id)}, format="json")
        assert response.status_code == 200
        setup["project"].refresh_from_db()
        assert setup["project"].estimate_id == own != scale.id

    @pytest.mark.django_db
    def test_archived_projects_are_read_only(self, setup):
        Project.objects.filter(pk=setup["project"].pk).update(archived_at="2026-01-01T00:00:00Z")
        assert setup["admin"].patch(setup["detail"], {"name": "Nope"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_a_project_of_another_workspace_cant_be_changed(self, setup, create_user):
        elsewhere = Workspace.objects.create(name="Else", slug=f"else-{uuid4().hex[:6]}", owner=create_user)
        theirs = Project.objects.create(name="Theirs", identifier="THE", workspace=elsewhere)
        url = f"/api/v1/workspaces/{setup['workspace'].slug}/projects/{theirs.id}/"
        assert setup["admin"].patch(url, {"name": "Hijacked"}, format="json").status_code in (403, 404)
        theirs.refresh_from_db()
        assert theirs.name == "Theirs"
