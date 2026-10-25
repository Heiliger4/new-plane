"""Drafts: personal until published, and publishing follows the same rules as creating a work item."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    Cycle,
    CycleIssue,
    DraftIssue,
    Issue,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


def admin_of(workspace):
    """Workspace admins may create work items; the project decides where."""
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"dr-{uid}@eaglelionsystems.com", username=f"dr_{uid}", first_name="D")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Drafts", identifier="DRF", workspace=workspace, created_by=create_user)
    other = Project.objects.create(name="Elsewhere", identifier="ELS", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    owner = APIClient()
    owner.force_authenticate(user=create_user)
    return {
        "workspace": workspace,
        "project": project,
        "other": other,
        "user": create_user,
        "owner": owner,
        "base": f"/api/workspaces/{workspace.slug}",
    }


def draft(setup, client=None, project=None, name="Idea"):
    response = (client or setup["owner"]).post(
        f"{setup['base']}/draft-issues/",
        {"name": name, "project_id": str((project or setup["project"]).id)},
        format="json",
    )
    assert response.status_code == 201, response.data
    return response.data["id"]


@pytest.mark.contract
class TestDrafts:
    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        owner, base = setup["owner"], setup["base"]
        draft_id = draft(setup)
        assert str(draft_id) in str(owner.get(f"{base}/draft-issues/").data)
        assert (
            owner.patch(f"{base}/draft-issues/{draft_id}/", {"name": "Better idea"}, format="json").status_code == 204
        )
        detail = owner.get(f"{base}/draft-issues/{draft_id}/")
        assert detail.status_code == 200 and detail.data["name"] == "Better idea"
        assert owner.delete(f"{base}/draft-issues/{draft_id}/").status_code == 204
        assert not DraftIssue.objects.filter(pk=draft_id).exists()

    @pytest.mark.django_db
    def test_drafts_are_private(self, setup):
        draft_id = draft(setup, name="Secret idea")
        _, colleague = admin_of(setup["workspace"])
        assert "Secret idea" not in str(colleague.get(f"{setup['base']}/draft-issues/").data)
        assert colleague.get(f"{setup['base']}/draft-issues/{draft_id}/").status_code == 404
        refused = colleague.patch(f"{setup['base']}/draft-issues/{draft_id}/", {"name": "x"}, format="json")
        assert refused.status_code in (403, 404)

    @pytest.mark.django_db
    def test_publishing_with_a_sprint_and_module(self, setup):
        draft_id = draft(setup)
        cycle = Cycle.objects.create(name="S1", project=setup["project"], owned_by=setup["user"])
        module = Module.objects.create(name="M1", project=setup["project"])
        response = setup["owner"].post(
            f"{setup['base']}/draft-to-issue/{draft_id}/",
            {"name": "Idea", "cycle_id": str(cycle.id), "module_ids": [str(module.id)]},
            format="json",
        )
        assert response.status_code == 201, response.data
        issue = Issue.objects.get(pk=response.data["id"])
        assert issue.project_id == setup["project"].id
        assert CycleIssue.objects.filter(issue=issue, cycle=cycle).exists()
        assert ModuleIssue.objects.filter(issue=issue, module=module).exists()
        assert not DraftIssue.objects.filter(pk=draft_id).exists()

    @pytest.mark.django_db
    def test_no_one_publishes_someone_elses_draft(self, setup):
        draft_id = draft(setup, name="Mine")
        colleague_user, colleague = admin_of(setup["workspace"])
        ProjectMember.objects.create(project=setup["project"], member=colleague_user, role=20, is_active=True)
        response = colleague.post(f"{setup['base']}/draft-to-issue/{draft_id}/", {"name": "Stolen"}, format="json")
        assert response.status_code == 404
        assert DraftIssue.objects.filter(pk=draft_id).exists()
        assert not Issue.objects.filter(name="Stolen").exists()

    @pytest.mark.django_db
    def test_publishing_needs_a_role_in_the_project(self, setup):
        outsider_user, outsider = admin_of(setup["workspace"])
        # drafting into a project you're not in is refused up front
        refused = outsider.post(
            f"{setup['base']}/draft-issues/", {"name": "Sneaky", "project_id": str(setup["other"].id)}, format="json"
        )
        assert refused.status_code == 400
        # and a draft kept from before can't be published there either
        kept = DraftIssue.objects.create(name="Sneaky", project=setup["other"], workspace=setup["workspace"])
        DraftIssue.objects.filter(pk=kept.pk).update(created_by=outsider_user)
        response = outsider.post(f"{setup['base']}/draft-to-issue/{kept.id}/", {"name": "Sneaky"}, format="json")
        assert response.status_code == 403
        assert not Issue.objects.filter(name="Sneaky").exists()

    @pytest.mark.django_db
    def test_a_draft_holds_only_its_projects_sprint_and_modules(self, setup):
        base, owner = setup["base"], setup["owner"]
        foreign_cycle = Cycle.objects.create(name="X", project=setup["other"], owned_by=setup["user"])
        foreign_module = Module.objects.create(name="X", project=setup["other"])
        body = {"name": "Idea", "project_id": str(setup["project"].id)}
        assert (
            owner.post(f"{base}/draft-issues/", {**body, "cycle_id": str(foreign_cycle.id)}, format="json").status_code
            == 400
        )
        assert (
            owner.post(
                f"{base}/draft-issues/", {**body, "module_ids": [str(foreign_module.id)]}, format="json"
            ).status_code
            == 400
        )
        draft_id = draft(setup)
        url = f"{base}/draft-issues/{draft_id}/"
        assert owner.patch(url, {"cycle_id": str(foreign_cycle.id)}, format="json").status_code == 400
        assert owner.patch(url, {"module_ids": [str(foreign_module.id)]}, format="json").status_code == 400
        assert owner.patch(url, {"project_id": str(setup["other"].id)}, format="json").status_code == 400
        own_cycle = Cycle.objects.create(name="S1", project=setup["project"], owned_by=setup["user"])
        assert owner.patch(url, {"cycle_id": str(own_cycle.id)}, format="json").status_code == 204
        assert DraftIssue.objects.get(pk=draft_id).project_id == setup["project"].id

    @pytest.mark.django_db
    def test_a_project_of_another_workspace_is_refused(self, setup, create_user):
        from plane.db.models import Workspace

        elsewhere = Workspace.objects.create(name="Else", slug=f"else-{uuid4().hex[:6]}", owner=create_user)
        theirs = Project.objects.create(name="Theirs", identifier="THR", workspace=elsewhere)
        ProjectMember.objects.create(project=theirs, member=create_user, role=20, is_active=True)
        response = setup["owner"].post(
            f"{setup['base']}/draft-issues/", {"name": "Cross", "project_id": str(theirs.id)}, format="json"
        )
        assert response.status_code == 400
        assert not DraftIssue.objects.filter(name="Cross").exists()

    @pytest.mark.django_db
    def test_sprints_and_modules_must_be_from_the_project(self, setup):
        draft_id = draft(setup)
        foreign_cycle = Cycle.objects.create(name="X", project=setup["other"], owned_by=setup["user"])
        foreign_module = Module.objects.create(name="X", project=setup["other"])
        url = f"{setup['base']}/draft-to-issue/{draft_id}/"
        assert (
            setup["owner"].post(url, {"name": "a", "cycle_id": str(foreign_cycle.id)}, format="json").status_code == 400
        )
        bad_module = setup["owner"].post(url, {"name": "a", "module_ids": [str(foreign_module.id)]}, format="json")
        assert bad_module.status_code == 400
        assert DraftIssue.objects.filter(pk=draft_id).exists()
        assert setup["owner"].post(f"{setup['base']}/draft-to-issue/{uuid4()}/", {}, format="json").status_code == 404


@pytest.mark.contract
class TestDraftContents:
    @pytest.mark.django_db
    def test_people_labels_sprint_and_modules_from_the_project(self, setup):
        from plane.db.models import DraftIssueAssignee, DraftIssueCycle, DraftIssueLabel, DraftIssueModule, Label

        base, owner, project = setup["base"], setup["owner"], setup["project"]
        colleague = User.objects.create(
            email=f"c-{uuid4().hex[:6]}@eaglelionsystems.com", username=f"c_{uuid4().hex[:6]}"
        )
        guest = User.objects.create(email=f"g-{uuid4().hex[:6]}@eaglelionsystems.com", username=f"g_{uuid4().hex[:6]}")
        for user, role in ((colleague, 15), (guest, 5)):
            WorkspaceMember.objects.create(workspace=setup["workspace"], member=user, role=role)
            ProjectMember.objects.create(project=project, member=user, role=role, is_active=True)
        bug = Label.objects.create(name="bug", project=project)
        theirs = Label.objects.create(name="theirs", project=setup["other"])
        cycle = Cycle.objects.create(name="S1", project=project, owned_by=setup["user"])
        module = Module.objects.create(name="M1", project=project)
        created = owner.post(
            f"{base}/draft-issues/",
            {
                "name": "Full",
                "project_id": str(project.id),
                "assignee_ids": [str(colleague.id), str(guest.id)],
                "label_ids": [str(bug.id), str(theirs.id)],
                "cycle_id": str(cycle.id),
                "module_ids": [str(module.id)],
            },
            format="json",
        )
        assert created.status_code == 201, created.data
        draft_id = created.data["id"]
        # guests can't be assigned, and only the project's labels stay
        assert list(
            DraftIssueAssignee.objects.filter(draft_issue_id=draft_id).values_list("assignee_id", flat=True)
        ) == [colleague.id]
        assert list(DraftIssueLabel.objects.filter(draft_issue_id=draft_id).values_list("label_id", flat=True)) == [
            bug.id
        ]
        assert DraftIssueCycle.objects.filter(draft_issue_id=draft_id, cycle=cycle).exists()
        assert DraftIssueModule.objects.filter(draft_issue_id=draft_id, module=module).exists()

        url = f"{base}/draft-issues/{draft_id}/"
        cleared = owner.patch(url, {"assignee_ids": [], "label_ids": [], "module_ids": []}, format="json")
        assert cleared.status_code == 204
        assert not DraftIssueAssignee.objects.filter(draft_issue_id=draft_id).exists()
        assert not DraftIssueLabel.objects.filter(draft_issue_id=draft_id).exists()
        assert not DraftIssueModule.objects.filter(draft_issue_id=draft_id).exists()

    @pytest.mark.django_db
    def test_dates_and_descriptions_are_checked(self, setup):
        base, owner = setup["base"], setup["owner"]
        body = {"name": "Idea", "project_id": str(setup["project"].id)}
        backwards = {**body, "start_date": "2026-10-10", "target_date": "2026-10-01"}
        assert owner.post(f"{base}/draft-issues/", backwards, format="json").status_code == 400
        cleaned = owner.post(
            f"{base}/draft-issues/", {**body, "description_html": "<p>ok</p><script>x()</script>"}, format="json"
        )
        assert cleaned.status_code == 201, cleaned.data
        assert "<script" not in DraftIssue.objects.get(pk=cleaned.data["id"]).description_html
