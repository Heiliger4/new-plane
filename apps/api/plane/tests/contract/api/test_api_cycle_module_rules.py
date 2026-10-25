"""Public API cycles and modules: owners and leads come from the project; edits keep the owner; finished cycles stay."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Cycle, Module, Project, ProjectMember, User, WorkspaceMember


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with (
        mock.patch("plane.api.views.cycle.model_activity.delay"),
        mock.patch("plane.api.views.module.model_activity.delay"),
    ):
        yield
    cache.clear()


def person(workspace, project=None):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"cm-{uid}@eaglelionsystems.com", username=f"cm_{uid}", first_name="C")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    if project is not None:
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
    return user


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Plan", identifier="PLN", workspace=workspace, created_by=create_user, cycle_view=True, module_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "project": project,
        "client": client,
        "teammate": person(workspace, project),
        "not_in_project": person(workspace),
        "base": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestCycleOwners:
    @pytest.mark.django_db
    def test_owner_must_be_in_the_project(self, setup):
        url = f"{setup['base']}/cycles/"
        for user in (setup["not_in_project"], User.objects.create(email="z@elsewhere.test", username="z_else")):
            refused = setup["client"].post(url, {"name": "S1", "owned_by": str(user.id)}, format="json")
            assert refused.status_code == 400
        created = setup["client"].post(url, {"name": "S1", "owned_by": str(setup["teammate"].id)}, format="json")
        assert created.status_code == 201, created.data
        assert Cycle.objects.get(pk=created.data["id"]).owned_by_id == setup["teammate"].id

    @pytest.mark.django_db
    def test_changing_a_cycle_keeps_its_owner(self, setup):
        cycle = Cycle.objects.create(
            name="Theirs", project=setup["project"], workspace=setup["workspace"], owned_by=setup["teammate"]
        )
        renamed = setup["client"].patch(f"{setup['base']}/cycles/{cycle.id}/", {"name": "Renamed"}, format="json")
        assert renamed.status_code == 200, renamed.data
        cycle.refresh_from_db()
        assert cycle.name == "Renamed" and cycle.owned_by_id == setup["teammate"].id

    @pytest.mark.django_db
    def test_a_finished_cycle_only_changes_its_order(self, setup):
        cycle = Cycle.objects.create(
            name="Done",
            project=setup["project"],
            workspace=setup["workspace"],
            owned_by=setup["teammate"],
            start_date=timezone.now() - timedelta(days=14),
            end_date=timezone.now() - timedelta(days=7),
        )
        url = f"{setup['base']}/cycles/{cycle.id}/"
        assert setup["client"].patch(url, {"name": "Rewritten"}, format="json").status_code == 400
        sneaky = setup["client"].patch(url, {"name": "Rewritten", "sort_order": 5}, format="json")
        assert sneaky.status_code == 200
        cycle.refresh_from_db()
        assert cycle.name == "Done"


@pytest.mark.contract
class TestModuleLeads:
    @pytest.mark.django_db
    def test_lead_must_be_in_the_project(self, setup):
        url = f"{setup['base']}/modules/"
        refused = setup["client"].post(url, {"name": "M1", "lead": str(setup["not_in_project"].id)}, format="json")
        assert refused.status_code == 400
        created = setup["client"].post(url, {"name": "M1", "lead": str(setup["teammate"].id)}, format="json")
        assert created.status_code == 201, created.data
        module = Module.objects.get(pk=created.data["id"])
        assert module.lead_id == setup["teammate"].id
        moved = setup["client"].patch(f"{url}{module.id}/", {"lead": str(setup["not_in_project"].id)}, format="json")
        assert moved.status_code == 400
        module.refresh_from_db()
        assert module.lead_id == setup["teammate"].id


@pytest.mark.contract
class TestSprintWork:
    def sprint(self, setup, name="S", days_from_now=7, start_days=-7):
        return Cycle.objects.create(
            name=name,
            project=setup["project"],
            workspace=setup["workspace"],
            owned_by=setup["teammate"],
            start_date=timezone.now() + timedelta(days=start_days),
            end_date=timezone.now() + timedelta(days=days_from_now),
        )

    @pytest.mark.django_db
    def test_adding_moving_and_reading_sprint_items(self, setup):
        from plane.db.models import CycleIssue, Issue, State

        with mock.patch("plane.api.views.cycle.issue_activity.delay"):
            state = State.objects.create(
                name="T", project=setup["project"], workspace=setup["workspace"], group="started"
            )
            item = Issue.objects.create(name="Mine", project=setup["project"], state=state)
            first, second = self.sprint(setup, "S1"), self.sprint(setup, "S2")
            url = lambda c: f"{setup['base']}/cycles/{c.id}/cycle-issues/"  # noqa: E731
            assert setup["client"].post(url(first), {"issues": []}, format="json").status_code == 400
            assert setup["client"].post(url(first), {"issues": [str(item.id)]}, format="json").status_code == 200
            assert setup["client"].post(url(second), {"issues": [str(item.id)]}, format="json").status_code == 200
            assert CycleIssue.objects.get(issue=item).cycle_id == second.id  # moved, not copied
            detail = setup["client"].get(f"{url(second)}{item.id}/")
            assert detail.status_code == 200
            done = self.sprint(setup, "Done", days_from_now=-1, start_days=-10)
            assert setup["client"].post(url(done), {"issues": [str(item.id)]}, format="json").status_code == 400
            assert setup["client"].get(f"{setup['base']}/cycles/", {"cycle_view": "incomplete"}).status_code == 200

    @pytest.mark.django_db
    def test_another_projects_item_is_never_moved_in(self, setup):
        from plane.db.models import CycleIssue, Issue, State

        other = Project.objects.create(name="Other", identifier="OTS", workspace=setup["workspace"], cycle_view=True)
        other_state = State.objects.create(name="T", project=other, workspace=setup["workspace"], group="started")
        theirs = Issue.objects.create(name="Theirs", project=other, state=other_state)
        their_sprint = Cycle.objects.create(
            name="Their sprint", project=other, workspace=setup["workspace"], owned_by=setup["teammate"]
        )
        CycleIssue.objects.create(cycle=their_sprint, issue=theirs, project=other, workspace=setup["workspace"])
        mine = self.sprint(setup, "Mine")
        with mock.patch("plane.api.views.cycle.issue_activity.delay"):
            setup["client"].post(
                f"{setup['base']}/cycles/{mine.id}/cycle-issues/", {"issues": [str(theirs.id)]}, format="json"
            )
        assert CycleIssue.objects.get(issue=theirs).cycle_id == their_sprint.id

    @pytest.mark.django_db
    def test_archive_restore_and_transfer(self, setup):
        running, done = self.sprint(setup, "Running"), self.sprint(setup, "Done", days_from_now=-1, start_days=-10)
        base = setup["base"]
        assert setup["client"].post(f"{base}/cycles/{running.id}/archive/").status_code == 400
        assert setup["client"].post(f"{base}/cycles/{done.id}/archive/").status_code == 204
        assert "Done" in str(setup["client"].get(f"{base}/archived-cycles/").data)
        assert setup["client"].delete(f"{base}/archived-cycles/{done.id}/unarchive/").status_code == 204
        Cycle.objects.filter(pk=done.pk).update(archived_at=timezone.now())
        assert setup["client"].patch(f"{base}/cycles/{done.id}/", {"name": "x"}, format="json").status_code == 400
        transfer = f"{base}/cycles/{running.id}/transfer-issues/"
        assert setup["client"].post(transfer, {}, format="json").status_code == 400
        moved = setup["client"].post(transfer, {"new_cycle_id": str(done.id)}, format="json")
        assert moved.status_code == 400  # only finished sprints hand over their work


@pytest.mark.contract
class TestModuleEdits:
    @pytest.mark.django_db
    def test_read_edit_and_archive_rules(self, setup):
        client, base, project = setup["client"], setup["base"], setup["project"]
        module = Module.objects.create(name="M1", project=project, external_id="ext-1", external_source="jira")
        other = Module.objects.create(name="M2", project=project, external_id="ext-2", external_source="jira")
        read = client.get(f"{base}/modules/{module.id}/")
        assert read.status_code == 200 and read.data["name"] == "M1"
        clash = client.patch(f"{base}/modules/{other.id}/", {"external_id": "ext-1"}, format="json")
        assert clash.status_code == 409
        # only finished modules are archived, and archived ones can't be edited
        assert client.post(f"{base}/modules/{module.id}/archive/").status_code == 400
        Module.objects.filter(pk=module.pk).update(archived_at=timezone.now())
        assert client.patch(f"{base}/modules/{module.id}/", {"name": "x"}, format="json").status_code == 400
        assert client.get(f"{base}/modules/{module.id}/").status_code == 404
        assert (
            client.post(f"{base}/modules/{other.id}/module-issues/", {"issues": []}, format="json").status_code == 400
        )
