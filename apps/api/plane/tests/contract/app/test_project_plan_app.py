"""The project plan: deliverables with a live scope, progress and status, the baseline, the weekly status update, the
stored status the AI assistant reads, and the portfolio."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    Module,
    ModuleIssue,
    PlanStatusUpdate,
    Project,
    ProjectMember,
    ProjectRelease,
    ProjectReleaseIssue,
    State,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.utils.project_plan.plan import refresh_status_view


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.project_plan_task.refresh_plan_status.delay"),
        mock.patch("plane.bgtasks.project_plan_task.send_plan_reminder.delay") as reminder,
    ):
        yield reminder


def person(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix.title()
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Order Ethiopia", identifier="OE", workspace=workspace, plan_view=True)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    people = {key: person(workspace, key) for key in ("owner", "dev", "guest")}
    ProjectMember.objects.create(project=project, member=people["owner"], role=15)
    ProjectMember.objects.create(project=project, member=people["dev"], role=15)
    ProjectMember.objects.create(project=project, member=people["guest"], role=5)
    todo = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
    doing = State.objects.create(name="Doing", project=project, group="started")
    done = State.objects.create(name="Done", project=project, group="completed")
    items = [Issue.objects.create(name=f"Item {n}", project=project, state=todo) for n in range(6)]
    base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/plan"
    return {
        "project": project,
        "admin": client_for(create_user),
        "admin_user": create_user,
        "base": base,
        "items": items,
        "todo": todo,
        "doing": doing,
        "done": done,
        **people,
    }


def first_phase(setup):
    return setup["admin"].get(f"{setup['base']}/").json()["phases"][0]["id"]


def new_deliverable(setup, **data):
    payload = {"name": "ERP Admin Portal integration", "phase_id": first_phase(setup), **data}
    response = setup["admin"].post(f"{setup['base']}/deliverables/", payload, format="json")
    assert response.status_code == 201, response.json()
    return response.json()


def deliverable(setup, deliverable_id, client=None):
    return (client or setup["admin"]).get(f"{setup['base']}/deliverables/{deliverable_id}/").json()


@pytest.mark.contract
class TestPlan:
    @pytest.mark.django_db
    def test_a_plan_starts_with_the_default_phases(self, setup):
        plan = setup["admin"].get(f"{setup['base']}/").json()
        assert [p["name"] for p in plan["phases"]][:3] == ["Product & design", "UI implementation", "API development"]
        assert plan["deliverables"] == [] and plan["can_edit"] is True

    @pytest.mark.django_db
    def test_turned_off_and_guests(self, setup):
        assert client_for(setup["guest"]).get(f"{setup['base']}/").status_code == 403
        Project.objects.filter(pk=setup["project"].pk).update(plan_view=False)
        assert setup["admin"].get(f"{setup['base']}/").status_code == 403

    @pytest.mark.django_db
    def test_progress_comes_from_a_live_module_items_and_a_release(self, setup):
        items, project = setup["items"], setup["project"]
        module = Module.objects.create(name="ERP Admin", project=project)
        for item in items[:2]:
            ModuleIssue.objects.create(module=module, issue=item, project=project)
        release = ProjectRelease.objects.create(name="Launch v1", project=project)
        ProjectReleaseIssue.objects.create(release=release, issue=items[3], project=project)
        d = new_deliverable(setup)
        added = setup["admin"].post(
            f"{setup['base']}/deliverables/{d['id']}/scope/",
            {"module_ids": [str(module.id)], "issue_ids": [str(items[2].id)], "release_ids": [str(release.id)]},
            format="json",
        )
        assert added.status_code == 201
        assert added.json()["items_total"] == 4 and added.json()["progress"] == 0
        assert added.json()["status"] == "not_started"
        # a module is live: work added to it later counts
        ModuleIssue.objects.create(module=module, issue=items[4], project=project)
        Issue.objects.filter(pk__in=[items[0].pk, items[3].pk]).update(state=setup["done"])
        Issue.objects.filter(pk=items[1].pk).update(state=setup["doing"])
        now = deliverable(setup, d["id"])
        assert (now["items_total"], now["items_done"], now["progress"], now["status"]) == (5, 2, 40, "in_progress")
        assert {entry["kind"] for entry in now["scope"]} == {"module", "issue", "release"}
        Issue.objects.filter(pk__in=[i.pk for i in items[:5]]).update(state=setup["done"])
        assert deliverable(setup, d["id"])["status"] == "completed"

    @pytest.mark.django_db
    def test_work_items_picked_from_a_module_narrow_it_to_them(self, setup):
        items, project = setup["items"], setup["project"]
        module = Module.objects.create(name="ERP Admin", project=project)
        for item in items[:3]:
            ModuleIssue.objects.create(module=module, issue=item, project=project)
        d = new_deliverable(setup)
        scope = f"{setup['base']}/deliverables/{d['id']}/scope/"
        setup["admin"].post(scope, {"module_ids": [str(module.id)]}, format="json")
        assert deliverable(setup, d["id"])["items_total"] == 3
        # one picked from the module: the module counts just that one, plus one from outside it
        setup["admin"].post(scope, {"issue_ids": [str(items[1].id), str(items[4].id)]}, format="json")
        now = deliverable(setup, d["id"])
        assert now["items_total"] == 2
        assert {item["id"] for item in now["items"]} == {str(items[1].id), str(items[4].id)}
        # the picker lists the module's work items only
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/search-issues/"
        found = setup["admin"].get(url, {"in_modules": str(module.id)}).json()
        assert {row["id"] for row in found} == {str(item.id) for item in items[:3]}
        assert setup["admin"].get(url, {"in_modules": "nope"}).status_code == 400

    @pytest.mark.django_db
    def test_only_this_projects_work_goes_in_scope(self, setup, workspace):
        other = Project.objects.create(name="Other", identifier="OT", workspace=workspace)
        state = State.objects.create(name="Todo", project=other, group="unstarted", default=True)
        foreign = Issue.objects.create(name="Elsewhere", project=other, state=state)
        d = new_deliverable(setup)
        response = setup["admin"].post(
            f"{setup['base']}/deliverables/{d['id']}/scope/", {"issue_ids": [str(foreign.id)]}, format="json"
        )
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_a_shared_item_is_marked(self, setup):
        item = setup["items"][0]
        first, second = new_deliverable(setup, name="Web"), new_deliverable(setup, name="App")
        for d in (first, second):
            setup["admin"].post(
                f"{setup['base']}/deliverables/{d['id']}/scope/", {"issue_ids": [str(item.id)]}, format="json"
            )
        assert deliverable(setup, first["id"])["items"][0]["shared"] is True

    @pytest.mark.django_db
    def test_manual_progress_pending_and_overdue(self, setup):
        past = (timezone.localdate() - timedelta(days=5)).isoformat()
        d = new_deliverable(setup, name="INSA document", due_date=past, owner_id=str(setup["owner"].id))
        owner = client_for(setup["owner"])
        url = f"{setup['base']}/deliverables/{d['id']}/"
        assert owner.patch(url, {"manual_progress": 75}, format="json").status_code == 200
        now = deliverable(setup, d["id"])
        assert (now["is_manual"], now["progress"], now["status"], now["overdue_days"]) == (True, 75, "in_progress", 5)
        owner.patch(url, {"pending_reason": "Waiting for INSA"}, format="json")
        assert deliverable(setup, d["id"])["status"] == "pending"
        # the owner keeps their part only
        assert owner.patch(url, {"due_date": "2027-01-01"}, format="json").status_code == 403
        assert client_for(setup["dev"]).patch(url, {"manual_progress": 10}, format="json").status_code == 403
        assert owner.patch(url, {"manual_progress": 140}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_baseline_slips_and_new_requirements(self, setup):
        due = (timezone.localdate() + timedelta(days=30)).isoformat()
        d = new_deliverable(setup, due_date=due)
        assert setup["admin"].post(f"{setup['base']}/baseline/").status_code == 200
        later = (timezone.localdate() + timedelta(days=42)).isoformat()
        setup["admin"].patch(f"{setup['base']}/deliverables/{d['id']}/", {"due_date": later}, format="json")
        assert deliverable(setup, d["id"])["slip_days"] == 12
        added = new_deliverable(setup, name="Guest mode")
        assert added["added_after_baseline"] is True
        plan = setup["admin"].get(f"{setup['base']}/").json()
        assert plan["summary"]["new_requirements"] == 1 and plan["summary"]["suggested_health"] == "at_risk"

    @pytest.mark.django_db
    def test_members_read_but_only_admins_and_the_pm_change_it(self, setup):
        dev = client_for(setup["dev"])
        assert dev.get(f"{setup['base']}/").json()["can_edit"] is False
        phase = first_phase(setup)
        assert (
            dev.post(f"{setup['base']}/deliverables/", {"name": "x", "phase_id": phase}, format="json").status_code
            == 403
        )
        # a Project Manager of the project is the plan's PM
        setup["project"].project_managers.add(setup["dev"])
        assert (
            dev.post(f"{setup['base']}/deliverables/", {"name": "x", "phase_id": phase}, format="json").status_code
            == 201
        )

    @pytest.mark.django_db
    def test_actions_and_remarks(self, setup):
        d = new_deliverable(setup, owner_id=str(setup["owner"].id))
        owner, dev = client_for(setup["owner"]), client_for(setup["dev"])
        base = f"{setup['base']}/deliverables/{d['id']}"
        action = owner.post(
            f"{base}/actions/", {"title": "Share the 20 APIs", "assignee_id": str(setup["dev"].id)}, format="json"
        ).json()
        # the assignee ticks it, but changes nothing else
        assert dev.patch(f"{base}/actions/{action['id']}/", {"done": True}, format="json").status_code == 200
        assert dev.patch(f"{base}/actions/{action['id']}/", {"title": "x"}, format="json").status_code == 403
        assert deliverable(setup, d["id"])["actions"][0]["done_at"] is not None
        owner.post(f"{base}/remarks/", {"text": "Category All API left"}, format="json")
        assert deliverable(setup, d["id"])["latest_remark"] == "Category All API left"
        assert dev.post(f"{base}/remarks/", {"text": "x"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_a_phase_with_deliverables_is_not_deleted(self, setup):
        phase = first_phase(setup)
        new_deliverable(setup)
        assert setup["admin"].delete(f"{setup['base']}/phases/{phase}/").status_code == 400


@pytest.mark.contract
class TestStatusUpdates:
    @pytest.mark.django_db
    def test_draft_publish_and_what_changed(self, setup):
        item = setup["items"][0]
        d = new_deliverable(setup)
        setup["admin"].post(
            f"{setup['base']}/deliverables/{d['id']}/scope/", {"issue_ids": [str(item.id)]}, format="json"
        )
        draft = setup["admin"].get(f"{setup['base']}/updates/current/").json()
        assert draft["status"] == "draft" and draft["can_edit"] is True
        assert draft["data"]["summary"]["deliverables"] == 1
        # last week's update was published with the deliverable open
        published = (
            setup["admin"]
            .post(
                f"{setup['base']}/updates/{draft['id']}/publish/",
                {"health": "at_risk", "risks": "INSA waits"},
                format="json",
            )
            .json()
        )
        assert published["status"] == "published" and published["health"] == "at_risk"
        assert (
            setup["admin"].patch(f"{setup['base']}/updates/{draft['id']}/", {"risks": "x"}, format="json").status_code
            == 400
        )
        PlanStatusUpdate.objects.filter(pk=draft["id"]).update(
            week_start=PlanStatusUpdate.objects.get(pk=draft["id"]).week_start - timedelta(days=7)
        )
        Issue.objects.filter(pk=item.pk).update(state=setup["done"])
        this_week = setup["admin"].get(f"{setup['base']}/updates/current/").json()
        assert this_week["data"]["changes"]["completed"] == ["ERP Admin Portal integration"]
        assert this_week["data"]["previous"]["id"] == draft["id"]
        assert len(setup["admin"].get(f"{setup['base']}/updates/").json()) == 2

    @pytest.mark.django_db
    def test_members_cannot_publish(self, setup):
        draft = setup["admin"].get(f"{setup['base']}/updates/current/").json()
        dev = client_for(setup["dev"])
        assert (
            dev.post(
                f"{setup['base']}/updates/{draft['id']}/publish/", {"health": "on_track"}, format="json"
            ).status_code
            == 403
        )

    @pytest.mark.django_db
    def test_thursday_reminds_the_pm_and_friday_saves_the_draft(self, setup, no_background_tasks):
        from plane.bgtasks.project_plan_task import weekly_plan_updates
        from plane.utils.project_plan.plan import ADDIS_ABABA

        setup["project"].project_managers.add(setup["owner"])
        setup["admin"].get(f"{setup['base']}/")  # opening the plan makes it
        thursday = timezone.datetime(2026, 12, 10, 10, 0, tzinfo=ADDIS_ABABA)
        with mock.patch("django.utils.timezone.now", return_value=thursday):
            assert weekly_plan_updates()["reminded"] == 1
            assert weekly_plan_updates()["reminded"] == 0
        assert no_background_tasks.call_count == 1
        friday = timezone.datetime(2026, 12, 11, 18, 30, tzinfo=ADDIS_ABABA)
        with mock.patch("django.utils.timezone.now", return_value=friday):
            assert weekly_plan_updates()["saved"] == 1
        update = PlanStatusUpdate.objects.get(plan__project=setup["project"])
        assert update.status == "published" and update.auto_published and update.health == update.suggested_health


@pytest.mark.contract
class TestStoredStatus:
    @pytest.mark.django_db(transaction=True)
    def test_the_ai_reads_its_workspace_only_and_the_portfolio(self, setup, create_user):
        from plane.utils.ceo_assistant.readonly import describe_table, run_readonly_query

        past = (timezone.localdate() - timedelta(days=20)).isoformat()
        new_deliverable(setup, name="Security testing", due_date=past)
        other_ws = Workspace.objects.create(name="Other", slug=f"other-{uuid4().hex[:6]}", owner=create_user)
        other = Project.objects.create(name="Hidden", identifier="HD", workspace=other_ws, plan_view=True)
        ProjectMember.objects.create(project=other, member=create_user, role=20)
        client = setup["admin"]
        url = f"/api/workspaces/{other_ws.slug}/projects/{other.id}/plan"
        WorkspaceMember.objects.create(workspace=other_ws, member=create_user, role=20)
        phase = client.get(f"{url}/").json()["phases"][0]["id"]
        client.post(f"{url}/deliverables/", {"name": "Secret", "phase_id": phase}, format="json")
        refresh_status_view()

        columns = {c["column"] for c in describe_table("project_plan_status")}
        assert {"progress", "status", "overdue_days", "latest_remark"} <= columns
        result = run_readonly_query(
            "SELECT deliverable, overdue_days FROM project_plan_status", setup["project"].workspace_id
        )
        assert result["rows"] == [["Security testing", 20]]

        slug = setup["project"].workspace.slug
        portfolio = client.get(f"/api/workspaces/{slug}/plan-portfolio/").json()
        assert [(p["name"], p["health"], p["overdue"]) for p in portfolio] == [("Order Ethiopia", "off_track", 1)]

    @pytest.mark.django_db
    def test_a_work_item_lists_its_deliverables(self, setup):
        item = setup["items"][0]
        project = setup["project"]
        module = Module.objects.create(name="Web", project=project)
        ModuleIssue.objects.create(module=module, issue=item, project=project)
        d = new_deliverable(setup, name="Website integration")
        setup["admin"].post(
            f"{setup['base']}/deliverables/{d['id']}/scope/", {"module_ids": [str(module.id)]}, format="json"
        )
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{item.id}/deliverables/"
        assert [x["name"] for x in setup["admin"].get(url).json()] == ["Website integration"]
