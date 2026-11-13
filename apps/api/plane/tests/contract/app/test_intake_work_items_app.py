"""Intake: submitting requests, who sees them, who decides (accept, decline), editing and removing."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Intake, IntakeIssue, Issue, Project, ProjectMember, State, User, WorkspaceMember


def person(workspace, project, role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"in-{uid}@eaglelionsystems.com", username=f"in_{uid}", first_name="I")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Desk", identifier="DSK", workspace=workspace, created_by=create_user, intake_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    Intake.objects.create(name="Intake", project=project, is_default=True)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "project": project,
        "todo": todo,
        "admin": admin,
        "member": person(workspace, project, 15),
        "guest": person(workspace, project, 5),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/",
    }


def submit(setup, who="member", name="Printer is on fire", **issue):
    response = setup[who].post(setup["base"], {"issue": {"name": name, **issue}}, format="json")
    assert response.status_code == 200, response.data
    return response.data["issue"]["id"]


def status_of(issue_id):
    return IntakeIssue.objects.get(issue_id=issue_id).status


@pytest.mark.contract
class TestSubmitting:
    @pytest.mark.django_db
    def test_members_and_guests_submit_requests_into_triage(self, setup):
        for who in ("member", "guest"):
            issue_id = submit(setup, who, name=f"From {who}")
            assert status_of(issue_id) == -2
            assert Issue.all_objects.get(pk=issue_id).state.group == "triage"

    @pytest.mark.django_db
    def test_bad_requests(self, setup):
        assert setup["member"].post(setup["base"], {"issue": {}}, format="json").status_code == 400
        bad = setup["member"].post(setup["base"], {"issue": {"name": "x", "priority": "panic"}}, format="json")
        assert bad.status_code == 400

    @pytest.mark.django_db
    def test_listing_and_reading(self, setup):
        mine = submit(setup, "guest", name="Guest request")
        theirs = submit(setup, "member", name="Member request")
        listed = setup["admin"].get(setup["base"])
        assert listed.status_code == 200
        assert {str(row["issue"]["id"]) for row in listed.data["results"]} >= {str(mine), str(theirs)}
        assert setup["admin"].get(f"{setup['base']}{theirs}/").status_code == 200
        # guests only see their own requests unless the project lets them see everything
        assert setup["guest"].get(f"{setup['base']}{mine}/").status_code == 200
        assert setup["guest"].get(f"{setup['base']}{theirs}/").status_code == 403


@pytest.mark.contract
class TestDeciding:
    @pytest.mark.django_db
    def test_admin_accepts_into_a_state(self, setup):
        issue_id = submit(setup)
        response = setup["admin"].patch(
            f"{setup['base']}{issue_id}/", {"status": 1, "issue": {"state_id": str(setup["todo"].id)}}, format="json"
        )
        assert response.status_code == 200, response.data
        assert status_of(issue_id) == 1
        assert Issue.objects.get(pk=issue_id).state_id == setup["todo"].id

    @pytest.mark.django_db
    def test_admin_declines(self, setup):
        issue_id = submit(setup)
        assert setup["admin"].patch(f"{setup['base']}{issue_id}/", {"status": -1}, format="json").status_code == 200
        assert status_of(issue_id) == -1

    @pytest.mark.django_db
    def test_members_cannot_decide_others_requests(self, setup):
        issue_id = submit(setup, "guest")
        response = setup["member"].patch(f"{setup['base']}{issue_id}/", {"status": 1}, format="json")
        assert response.status_code == 403
        assert status_of(issue_id) == -2

    @pytest.mark.django_db
    def test_submitters_edit_their_request_but_cannot_accept_it(self, setup):
        issue_id = submit(setup, "member")
        response = setup["member"].patch(
            f"{setup['base']}{issue_id}/",
            {"status": 1, "issue": {"name": "Printer is on fire again", "state_id": str(setup["todo"].id)}},
            format="json",
        )
        assert response.status_code == 200, response.data
        assert Issue.all_objects.get(pk=issue_id).name == "Printer is on fire again"
        assert status_of(issue_id) == -2
        assert Issue.all_objects.get(pk=issue_id).state.group == "triage"

    @pytest.mark.django_db
    def test_a_duplicate_must_be_in_the_same_project(self, setup):
        issue_id = submit(setup)
        project = setup["project"]
        original = Issue.objects.create(name="Already reported", project=project, state=setup["todo"])
        elsewhere = Project.objects.create(name="Payroll", identifier="PAY", workspace=project.workspace)
        hidden_state = State.objects.create(name="T", project=elsewhere, workspace=project.workspace, group="started")
        hidden = Issue.objects.create(name="Salary review", project=elsewhere, state=hidden_state)
        url = f"{setup['base']}{issue_id}/"
        refused = setup["admin"].patch(url, {"status": 2, "duplicate_to": str(hidden.id)}, format="json")
        assert refused.status_code == 400
        assert IntakeIssue.objects.get(issue_id=issue_id).duplicate_to_id is None
        assert "Salary review" not in str(setup["admin"].get(url).data)
        same = setup["admin"].patch(url, {"status": 2, "duplicate_to": str(original.id)}, format="json")
        assert same.status_code == 200, same.data
        assert IntakeIssue.objects.get(issue_id=issue_id).duplicate_to_id == original.id


@pytest.mark.contract
class TestRemoving:
    @pytest.mark.django_db
    def test_removing_a_pending_request_removes_the_work_item(self, setup):
        issue_id = submit(setup)
        assert setup["admin"].delete(f"{setup['base']}{issue_id}/").status_code == 204
        assert not IntakeIssue.objects.filter(issue_id=issue_id).exists()
        assert not Issue.objects.filter(pk=issue_id).exists()

    @pytest.mark.django_db
    def test_others_cannot_remove_it(self, setup):
        issue_id = submit(setup, "member")
        assert setup["guest"].delete(f"{setup['base']}{issue_id}/").status_code == 403
        assert IntakeIssue.objects.filter(issue_id=issue_id).exists()

    @pytest.mark.django_db
    def test_description_history(self, setup):
        issue_id = submit(setup, "member")
        url = (
            f"/api/workspaces/{setup['project'].workspace.slug}/projects/{setup['project'].id}"
            f"/intake-work-items/{issue_id}/description-versions/"
        )
        assert setup["admin"].get(url).status_code == 200


@pytest.mark.contract
class TestIntakeSettingsAndGuests:
    @pytest.mark.django_db
    def test_the_projects_intake(self, setup):
        base = f"/api/workspaces/{setup['project'].workspace.slug}/projects/{setup['project'].id}/intakes/"
        listed = setup["admin"].get(base)
        assert listed.status_code == 200 and listed.data["name"] == "Intake"
        default = Intake.objects.get(project=setup["project"], is_default=True)
        assert setup["admin"].delete(f"{base}{default.id}/").status_code == 400
        extra = Intake.objects.create(name="Second", project=setup["project"])
        assert setup["admin"].delete(f"{base}{extra.id}/").status_code == 204

    @pytest.mark.django_db
    def test_guests_list_and_read_only_their_requests(self, setup):
        mine = submit(setup, "guest", name="Guest request")
        theirs = submit(setup, "member", name="Member request")
        listed = setup["guest"].get(setup["base"])
        names = [row["issue"]["name"] for row in listed.data["results"]]
        assert names == ["Guest request"]
        history = (
            f"/api/workspaces/{setup['project'].workspace.slug}/projects/{setup['project'].id}"
            "/intake-work-items/{}/description-versions/"
        )
        assert setup["guest"].get(history.format(theirs)).status_code == 403
        assert setup["guest"].get(history.format(mine)).status_code == 200

    @pytest.mark.django_db
    def test_bad_edits_and_an_intake_that_isnt_there(self, setup):
        issue_id = submit(setup)
        bad = setup["admin"].patch(f"{setup['base']}{issue_id}/", {"issue": {"name": ""}}, format="json")
        assert bad.status_code == 400
        Intake.objects.filter(project=setup["project"]).delete()
        assert setup["admin"].get(setup["base"]).status_code == 404


@pytest.mark.contract
class TestIntakeAttachments:
    """Intake requests sit in the Triage state; they still take attachments (the upload used to answer 404)."""

    @pytest.mark.django_db
    def test_files_attach_to_an_intake_request(self, setup, workspace):
        issue_id = submit(setup, "member")
        url = (
            f"/api/assets/v2/workspaces/{workspace.slug}/projects/{setup['project'].id}/issues/{issue_id}/attachments/"
        )
        with mock.patch("plane.app.views.issue.attachment.issue_activity.delay"):
            response = setup["member"].post(url, {"name": "photo.png", "type": "image/png", "size": 10}, format="json")
        assert response.status_code == 200, response.data
        assert FileAsset.objects.filter(pk=response.data["asset_id"], issue_id=issue_id).exists()
