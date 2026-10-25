"""Public API intake: submitting, guests editing only their text, admins deciding, and who may remove an item."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def quiet():
    cache.clear()
    with mock.patch("plane.api.views.intake.issue_activity.delay"):
        yield
    cache.clear()


def person(workspace, project, role):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"ai-{uid}@eaglelionsystems.com", username=f"ai_{uid}", first_name="I")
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
        "guest": person(workspace, project, 5),
        "member": person(workspace, project, 15),
        "base": f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/",
    }


def submit(setup, who="guest", **issue):
    body = {"issue": {"name": "Printer is on fire", "description_html": "<p>help</p><script>x()</script>", **issue}}
    response = setup[who].post(setup["base"], body, format="json")
    assert response.status_code == 201, response.data
    return str(response.data["issue"])


@pytest.mark.contract
class TestApiIntake:
    @pytest.mark.django_db
    def test_submit_list_and_read(self, setup):
        issue_id = submit(setup)
        stored = Issue.all_objects.get(pk=issue_id)
        assert stored.state.group == "triage" and "<script" not in stored.description_html
        assert issue_id in str(setup["admin"].get(setup["base"]).data)
        assert setup["admin"].get(f"{setup['base']}{issue_id}/").status_code == 200
        assert setup["guest"].post(setup["base"], {"issue": {}}, format="json").status_code == 400
        bad = setup["guest"].post(setup["base"], {"issue": {"name": "x", "priority": "panic"}}, format="json")
        assert bad.status_code == 400

    @pytest.mark.django_db
    def test_guests_edit_only_their_text(self, setup):
        issue_id = submit(setup)
        url = f"{setup['base']}{issue_id}/"
        edited = setup["guest"].patch(
            url, {"status": 1, "issue": {"name": "Still on fire", "priority": "urgent"}}, format="json"
        )
        assert edited.status_code == 200, edited.data
        issue = Issue.all_objects.get(pk=issue_id)
        assert issue.name == "Still on fire" and issue.priority == "none"
        assert IntakeIssue.objects.get(issue_id=issue_id).status == -2

    @pytest.mark.django_db
    def test_admins_accept_into_the_default_state(self, setup):
        issue_id = submit(setup)
        accepted = setup["admin"].patch(f"{setup['base']}{issue_id}/", {"status": 1}, format="json")
        assert accepted.status_code == 200, accepted.data
        assert IntakeIssue.objects.get(issue_id=issue_id).status == 1
        assert Issue.objects.get(pk=issue_id).state_id == setup["todo"].id

    @pytest.mark.django_db
    def test_a_duplicate_must_be_in_the_same_project(self, setup):
        issue_id = submit(setup)
        project = setup["project"]
        elsewhere = Project.objects.create(name="Payroll", identifier="PAY", workspace=project.workspace)
        state = State.objects.create(name="T", project=elsewhere, workspace=project.workspace, group="started")
        hidden = Issue.objects.create(name="Salary review", project=elsewhere, state=state)
        refused = setup["admin"].patch(
            f"{setup['base']}{issue_id}/", {"status": 2, "duplicate_to": str(hidden.id)}, format="json"
        )
        assert refused.status_code == 400
        assert IntakeIssue.objects.get(issue_id=issue_id).duplicate_to_id is None

    @pytest.mark.django_db
    def test_who_may_remove_an_item(self, setup):
        pending = submit(setup)
        # an accepted item stays unless an admin or its submitter removes it
        accepted = submit(setup, who="member")
        setup["admin"].patch(f"{setup['base']}{accepted}/", {"status": 1}, format="json")
        assert setup["guest"].delete(f"{setup['base']}{accepted}/").status_code == 403
        assert IntakeIssue.objects.filter(issue_id=accepted).exists()
        assert setup["member"].delete(f"{setup['base']}{pending}/").status_code == 403
        assert setup["guest"].delete(f"{setup['base']}{pending}/").status_code == 204
        assert not Issue.all_objects.filter(pk=pending, deleted_at__isnull=True).exists()
        assert setup["admin"].delete(f"{setup['base']}{accepted}/").status_code == 204
        assert Issue.objects.filter(pk=accepted).exists()  # accepted work stays, only its intake entry goes
