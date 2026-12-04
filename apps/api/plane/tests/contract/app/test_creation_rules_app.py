"""Who may create workspaces, projects and work items, and the Analytics permission."""

from unittest import mock
from uuid import uuid4

import pytest
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    Estimate,
    EstimatePoint,
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)
from plane.utils.permissions.access import ensure_roles


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.base.model_activity.delay"),
        mock.patch("plane.app.views.module.issue.issue_activity.delay"),
    ):
        yield


def make_member(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def state(project):
    return State.objects.create(name="Todo", project=project, group="unstarted", default=True)


def join(project, user, team):
    ProjectMember.objects.create(project=project, member=user, role=15)
    GlobalTeamMember.objects.create(workspace=project.workspace, team=team, member=user)
    return user


@pytest.mark.contract
class TestCreationByAdminsOnly:
    @pytest.mark.django_db
    def test_only_admins_create_projects(self, workspace, session_client):
        url = f"/api/workspaces/{workspace.slug}/projects/"
        member = client_for(make_member(workspace, "member"))
        assert member.post(url, {"name": "Side", "identifier": "SIDE"}, format="json").status_code == 403
        assert session_client.post(url, {"name": "Main", "identifier": "MAIN"}, format="json").status_code == 201

    @pytest.mark.django_db
    def test_only_the_super_admin_creates_workspaces(self, workspace, session_client, create_user):
        from plane.license.models import Instance, InstanceAdmin

        member = client_for(make_member(workspace, "member"))
        response = member.post("/api/workspaces/", {"name": "Mine", "slug": "mine-ws"}, format="json")
        assert response.status_code == 403
        # a workspace admin can't either
        response = session_client.post("/api/workspaces/", {"name": "Second", "slug": "second-ws"}, format="json")
        assert response.status_code == 403
        # the Super Admin (instance admin) can
        instance = Instance.objects.first() or Instance.objects.create(
            instance_name="Test", instance_id="test", current_version="1.0.0", last_checked_at=timezone.now()
        )
        super_admin = make_member(workspace, "super")
        InstanceAdmin.objects.create(user=super_admin, role=20, instance=instance)
        response = client_for(super_admin).post(
            "/api/workspaces/", {"name": "Third", "slug": "third-ws"}, format="json"
        )
        assert response.status_code == 201

    @pytest.mark.django_db
    def test_the_super_admin_enters_any_workspace_as_an_admin(self, workspace, create_user):
        from plane.db.models import WorkspaceActivityLog, WorkspaceMember
        from plane.license.models import Instance, InstanceAdmin

        instance = Instance.objects.first() or Instance.objects.create(
            instance_name="Test", instance_id="test", current_version="1.0.0", last_checked_at=timezone.now()
        )
        super_admin = User.objects.create(email="super-admin@example.com", username="super_admin")
        url = f"/api/instances/workspaces/{workspace.id}/enter/"
        # nobody else can
        outsider = User.objects.create(email="outsider-ws@example.com", username="outsider_ws")
        assert client_for(outsider).post(url).status_code == 403
        assert not WorkspaceMember.objects.filter(workspace=workspace, member=outsider).exists()

        InstanceAdmin.objects.create(user=super_admin, role=20, instance=instance)
        response = client_for(super_admin).post(url)
        assert response.status_code == 200 and response.json()["slug"] == workspace.slug
        member = WorkspaceMember.objects.get(workspace=workspace, member=super_admin)
        assert member.role == 20 and member.is_active
        assert WorkspaceActivityLog.objects.filter(
            workspace=workspace, actor=super_admin, verb="super-admin-entered"
        ).exists()
        # a lower role is raised to Admin
        WorkspaceMember.objects.filter(pk=member.pk).update(role=15)
        client_for(super_admin).post(url)
        assert WorkspaceMember.objects.get(pk=member.pk).role == 20


@pytest.mark.contract
class TestWorkItemCreationByTeamspace:
    def issues_url(self, project, pk=None):
        base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/"
        return f"{base}{pk}/" if pk else base

    @pytest.mark.django_db
    def test_a_teamspace_that_cannot_create_can_only_move(self, workspace, project, state, create_user):
        allowed = GlobalTeam.objects.create(workspace=workspace, name="Backend", can_create_work_items=True)
        blocked = GlobalTeam.objects.create(workspace=workspace, name="Design", can_create_work_items=False)
        builder = client_for(join(project, make_member(workspace, "builder"), allowed))
        designer_user = join(project, make_member(workspace, "designer"), blocked)
        designer = client_for(designer_user)

        assert builder.post(self.issues_url(project), {"name": "Build it"}, format="json").status_code == 201
        refused = designer.post(self.issues_url(project), {"name": "Mine"}, format="json")
        assert refused.status_code == 403
        assert "teamspace" in refused.data["error"]

        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        done = State.objects.create(name="Done", project=project, group="completed")
        # moving is fine
        moved = designer.patch(self.issues_url(project, issue.id), {"state_id": str(done.id)}, format="json")
        assert moved.status_code == 204
        issue.refresh_from_db()
        assert issue.state_id == done.id
        # so is changing who it's assigned to
        assigned = designer.patch(
            self.issues_url(project, issue.id), {"assignee_ids": [str(designer_user.id)]}, format="json"
        )
        assert assigned.status_code == 204, assigned.data
        assert IssueAssignee.objects.filter(issue=issue, assignee=designer_user).exists()
        # editing anything else is not
        assert designer.patch(self.issues_url(project, issue.id), {"name": "Renamed"}, format="json").status_code == 403
        assert (
            designer.patch(self.issues_url(project, issue.id), {"priority": "high"}, format="json").status_code == 403
        )

    @pytest.mark.django_db
    def test_dragging_a_card_on_the_board_is_a_move(self, workspace, project, state):
        """The board sends the work item's id and project with the new state and position: still only a move."""
        movers = GlobalTeam.objects.create(workspace=workspace, name="Frontend", can_create_work_items=False)
        engineer = client_for(join(project, make_member(workspace, "frontend"), movers))
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        done = State.objects.create(name="Done", project=project, group="completed")

        drag = {"id": str(issue.id), "project_id": str(project.id), "state_id": str(done.id), "sort_order": 42}
        assert engineer.patch(self.issues_url(project, issue.id), drag, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.state_id == done.id and issue.sort_order == 42
        # the identity alone is not a change, and it doesn't make an edit pass as a move
        identity_only = {"id": str(issue.id)}
        assert engineer.patch(self.issues_url(project, issue.id), identity_only, format="json").status_code == 403
        renamed = {"id": str(issue.id), "project_id": str(project.id), "name": "Renamed"}
        assert engineer.patch(self.issues_url(project, issue.id), renamed, format="json").status_code == 403

    @pytest.mark.django_db
    def test_project_admins_set_dates_whatever_their_teamspace(self, workspace, project, state):
        """A project admin who is only a workspace member sets start and due dates; the rest follows the teamspace."""
        viewers = GlobalTeam.objects.create(
            workspace=workspace, name="Stakeholders", can_create_work_items=False, can_move_work_items=False
        )
        lead_user = make_member(workspace, "lead")
        ProjectMember.objects.create(project=project, member=lead_user, role=20)
        GlobalTeamMember.objects.create(workspace=workspace, team=viewers, member=lead_user)
        lead = client_for(lead_user)
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)

        # dates still ahead: a due date that has passed is only a director's to move
        start, due = (timezone.localdate() + timedelta(days=n) for n in (7, 14))
        dates = {"id": str(issue.id), "start_date": str(start), "target_date": str(due)}
        assert lead.patch(self.issues_url(project, issue.id), dates, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.start_date == start and issue.target_date == due
        cleared = {"start_date": None, "target_date": None}
        assert lead.patch(self.issues_url(project, issue.id), cleared, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.start_date is None and issue.target_date is None
        # everything else still follows their (view only) teamspace, alone or alongside dates
        for change in (
            {"name": "Renamed"},
            {"label_ids": []},
            {"start_date": "2026-11-20", "name": "Renamed"},
        ):
            assert lead.patch(self.issues_url(project, issue.id), change, format="json").status_code == 403
        done = State.objects.create(name="Done", project=project, group="completed")
        moved = lead.patch(self.issues_url(project, issue.id), {"state_id": str(done.id)}, format="json")
        assert moved.status_code == 403

        # and on the timeline
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-dates/"
        updates = {"updates": [{"id": str(issue.id), "start_date": "2026-12-01", "target_date": "2026-12-05"}]}
        assert lead.post(url, updates, format="json").status_code == 200
        issue.refresh_from_db()
        assert str(issue.start_date) == "2026-12-01" and str(issue.target_date) == "2026-12-05"

    @pytest.mark.django_db
    def test_project_admins_set_the_estimate_whatever_their_teamspace(self, workspace, project, state):
        """A project admin who is only a workspace member sets and clears the estimate; a project member can't."""
        viewers = GlobalTeam.objects.create(
            workspace=workspace, name="Stakeholders", can_create_work_items=False, can_move_work_items=False
        )
        estimate = Estimate.objects.create(name="Points", type="points", project=project, workspace=workspace)
        three = EstimatePoint.objects.create(estimate=estimate, key=3, value="3", project=project, workspace=workspace)
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)

        lead_user = make_member(workspace, "lead")
        ProjectMember.objects.create(project=project, member=lead_user, role=20)
        GlobalTeamMember.objects.create(workspace=workspace, team=viewers, member=lead_user)
        lead = client_for(lead_user)
        estimated = lead.patch(self.issues_url(project, issue.id), {"estimate_point": str(three.id)}, format="json")
        assert estimated.status_code == 204
        issue.refresh_from_db()
        assert issue.estimate_point_id == three.id
        # with the dates in the same change too, as the timeline and the peek view may send them
        both = {"estimate_point": None, "target_date": "2026-11-27"}
        assert lead.patch(self.issues_url(project, issue.id), both, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.estimate_point_id is None and str(issue.target_date) == "2026-11-27"
        # anything beyond the estimate, the dates and the priority still follows their (view only) teamspace
        mixed = {"estimate_point": str(three.id), "name": "Renamed"}
        assert lead.patch(self.issues_url(project, issue.id), mixed, format="json").status_code == 403

        # a project member in the same teamspace can't
        member = client_for(join(project, make_member(workspace, "viewer"), viewers))
        refused = member.patch(self.issues_url(project, issue.id), {"estimate_point": str(three.id)}, format="json")
        assert refused.status_code == 403
        issue.refresh_from_db()
        assert issue.estimate_point_id is None

    @pytest.mark.django_db
    def test_project_admins_set_the_priority_whatever_their_teamspace(self, workspace, project, state):
        """A project admin who is only a workspace member sets the priority; a project member can't."""
        viewers = GlobalTeam.objects.create(
            workspace=workspace, name="Stakeholders", can_create_work_items=False, can_move_work_items=False
        )
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)

        lead_user = make_member(workspace, "lead")
        ProjectMember.objects.create(project=project, member=lead_user, role=20)
        GlobalTeamMember.objects.create(workspace=workspace, team=viewers, member=lead_user)
        lead = client_for(lead_user)
        assert lead.patch(self.issues_url(project, issue.id), {"priority": "urgent"}, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.priority == "urgent"
        # with the dates in the same change too, as the peek view may send them
        both = {"priority": "low", "target_date": "2026-11-27"}
        assert lead.patch(self.issues_url(project, issue.id), both, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.priority == "low" and str(issue.target_date) == "2026-11-27"
        # anything beyond still follows their (view only) teamspace
        mixed = {"priority": "high", "name": "Renamed"}
        assert lead.patch(self.issues_url(project, issue.id), mixed, format="json").status_code == 403

        # a project member in the same teamspace can't
        member = client_for(join(project, make_member(workspace, "viewer"), viewers))
        refused = member.patch(self.issues_url(project, issue.id), {"priority": "urgent"}, format="json")
        assert refused.status_code == 403
        issue.refresh_from_db()
        assert issue.priority == "low"

    @pytest.mark.django_db
    def test_project_members_dates_follow_their_teamspace(self, workspace, project, state):
        """Only project admins get dates: a project member in a "move only" teamspace still can't set them."""
        movers = GlobalTeam.objects.create(workspace=workspace, name="Frontend", can_create_work_items=False)
        engineer = client_for(join(project, make_member(workspace, "frontend"), movers))
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        assert (
            engineer.patch(self.issues_url(project, issue.id), {"start_date": "2026-11-20"}, format="json").status_code
            == 403
        )
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-dates/"
        updates = {"updates": [{"id": str(issue.id), "start_date": "2026-11-20", "target_date": "2026-11-27"}]}
        assert engineer.post(url, updates, format="json").status_code == 403
        # a project admin elsewhere is not an admin here
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        lead_user = make_member(workspace, "lead")
        ProjectMember.objects.create(project=other, member=lead_user, role=20)
        ProjectMember.objects.create(project=project, member=lead_user, role=15)
        GlobalTeamMember.objects.create(workspace=workspace, team=movers, member=lead_user)
        assert (
            client_for(lead_user)
            .patch(self.issues_url(project, issue.id), {"target_date": "2026-11-27"}, format="json")
            .status_code
            == 403
        )

    @pytest.mark.django_db
    def test_only_project_admins_set_modules_and_releases(self, workspace, project, state):
        """Project admins (even only workspace members) set them; project members, whatever their teamspace, don't."""
        from plane.db.models import Module, ProjectRelease

        builders = GlobalTeam.objects.create(workspace=workspace, name="Backend", can_create_work_items=True)
        viewers = GlobalTeam.objects.create(
            workspace=workspace, name="Stakeholders", can_create_work_items=False, can_move_work_items=False
        )
        member = client_for(join(project, make_member(workspace, "backend"), builders))
        lead_user = make_member(workspace, "lead")
        ProjectMember.objects.create(project=project, member=lead_user, role=20)
        GlobalTeamMember.objects.create(workspace=workspace, team=viewers, member=lead_user)
        lead = client_for(lead_user)
        project.release_view = True
        project.save()
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        module = Module.objects.create(name="Sprint", project=project, workspace=workspace)
        release = ProjectRelease.objects.create(project=project, workspace=workspace, name="v1.0.0")
        base = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}"
        in_module = {"modules": [str(module.id)], "removed_modules": []}
        in_release = {"release_ids": [str(release.id)]}

        # a project member can edit the work item, but not these
        assert member.patch(f"{base}/", {"name": "Renamed"}, format="json").status_code == 204
        refused = member.post(f"{base}/modules/", in_module, format="json")
        assert refused.status_code == 403 and "project admins" in refused.data["error"]
        assert member.post(f"{base}/releases/", in_release, format="json").status_code == 403

        # a project admin in a view only teamspace can
        assert lead.post(f"{base}/modules/", in_module, format="json").status_code == 201
        assert lead.post(f"{base}/releases/", in_release, format="json").status_code in (200, 201)

    @pytest.mark.django_db
    def test_whoever_creates_a_work_item_puts_it_in_modules(self, workspace, project, state):
        from plane.db.models import Module

        builders = GlobalTeam.objects.create(workspace=workspace, name="Backend", can_create_work_items=True)
        member_user = join(project, make_member(workspace, "backend"), builders)
        issue = Issue.objects.create(name="Mine", project=project, workspace=workspace, state=state)
        Issue.objects.filter(pk=issue.pk).update(created_by=member_user)
        module = Module.objects.create(name="Sprint", project=project, workspace=workspace)
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/modules/"
        in_module = {"modules": [str(module.id)], "removed_modules": []}
        assert client_for(member_user).post(url, in_module, format="json").status_code == 201

    @pytest.mark.django_db
    def test_admins_always_can_create(self, workspace, project, state, session_client):
        blocked = GlobalTeam.objects.create(workspace=workspace, name="Design", can_create_work_items=False)
        GlobalTeamMember.objects.create(workspace=workspace, team=blocked, member=project.workspace.owner)
        assert session_client.post(self.issues_url(project), {"name": "Admin task"}, format="json").status_code == 201

    @pytest.mark.django_db
    def test_admins_switch_it_per_teamspace(self, workspace, session_client):
        created = session_client.post(
            f"/api/workspaces/{workspace.slug}/global-teams/",
            {"name": "QA", "can_create_work_items": False},
            format="json",
        )
        assert created.status_code == 201
        team = next(item for item in created.data["teams"] if item["name"] == "QA")
        assert team["can_create_work_items"] is False

    @pytest.mark.django_db
    def test_the_web_app_is_told(self, workspace, project):
        blocked = GlobalTeam.objects.create(workspace=workspace, name="Design", can_create_work_items=False)
        designer = client_for(join(project, make_member(workspace, "designer"), blocked))
        data = designer.get(f"/api/workspaces/{workspace.slug}/permissions/me/").data
        assert data["can_create_work_items"] is False
        assert data["can_create_projects"] is False


@pytest.mark.contract
class TestWorkItemAccessLevels:
    """Create and edit, move only, or view only, per teamspace."""

    def issues_url(self, project, pk=None):
        base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/"
        return f"{base}{pk}/" if pk else base

    @pytest.mark.django_db
    def test_a_view_only_teamspace_cannot_move_either(self, workspace, project, state):
        viewers = GlobalTeam.objects.create(
            workspace=workspace, name="Stakeholders", can_create_work_items=False, can_move_work_items=False
        )
        viewer = client_for(join(project, make_member(workspace, "viewer"), viewers))
        issue = Issue.objects.create(name="Task", project=project, workspace=workspace, state=state)
        done = State.objects.create(name="Done", project=project, group="completed")

        refused = viewer.patch(self.issues_url(project, issue.id), {"state_id": str(done.id)}, format="json")
        assert refused.status_code == 403
        assert "view" in refused.data["error"]
        assert viewer.patch(self.issues_url(project, issue.id), {"assignee_ids": []}, format="json").status_code == 403
        assert viewer.post(self.issues_url(project), {"name": "Mine"}, format="json").status_code == 403
        issue.refresh_from_db()
        assert issue.state_id == state.id
        data = viewer.get(f"/api/workspaces/{workspace.slug}/permissions/me/").data
        assert data["can_create_work_items"] is False and data["can_move_work_items"] is False

    @pytest.mark.django_db
    def test_creating_includes_moving(self, workspace, session_client):
        created = session_client.post(
            f"/api/workspaces/{workspace.slug}/global-teams/",
            {"name": "Odd", "can_create_work_items": True, "can_move_work_items": False},
            format="json",
        )
        team = next(item for item in created.data["teams"] if item["name"] == "Odd")
        assert team["can_move_work_items"] is True


@pytest.mark.contract
class TestIntakeDecisions:
    """Teamspaces that decide intake accept or decline it in their projects; admins always can."""

    def intake_item(self, project, creator):
        from plane.db.models import Intake, IntakeIssue

        intake = Intake.objects.create(name="Intake", project=project, workspace=project.workspace)
        triage = State.objects.create(name="Triage", project=project, group="triage", is_triage=True)
        issue = Issue.objects.create(name="Request", project=project, workspace=project.workspace, state=triage)
        IntakeIssue.objects.create(intake=intake, issue=issue, project=project, workspace=project.workspace, status=0)
        # submitted by someone else, so only a decision right lets these people change it
        Issue.objects.filter(pk=issue.pk).update(created_by=creator)
        IntakeIssue.objects.filter(issue=issue).update(created_by=creator)
        return issue

    def url(self, project, issue):
        return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"

    @pytest.mark.django_db
    def test_scrum_decides_others_do_not(self, workspace, project, state, create_user):
        from plane.db.models import IntakeIssue, ProjectTeam

        scrum = GlobalTeam.objects.create(workspace=workspace, name="Scrum", can_decide_intake=True)
        design = GlobalTeam.objects.create(workspace=workspace, name="Design")
        ProjectTeam.objects.create(project=project, workspace=workspace, name="Scrum", global_team=scrum)
        scrum_master = join(project, make_member(workspace, "scrum"), scrum)
        designer = join(project, make_member(workspace, "designer"), design)
        issue = self.intake_item(project, create_user)

        with mock.patch("plane.app.views.intake.base.issue_activity.delay"):
            refused = client_for(designer).patch(self.url(project, issue), {"status": 1}, format="json")
            assert refused.status_code == 403
            assert IntakeIssue.objects.get(issue=issue).status == 0

            data = client_for(scrum_master).get(f"/api/workspaces/{workspace.slug}/permissions/me/").data
            assert str(project.id) in data["intake_project_ids"]
            accepted = client_for(scrum_master).patch(self.url(project, issue), {"status": 1}, format="json")
            assert accepted.status_code == 200
            assert IntakeIssue.objects.get(issue=issue).status == 1

    @pytest.mark.django_db
    def test_accept_into_a_chosen_state(self, workspace, project, state, create_user, session_client):
        doing = State.objects.create(name="Doing", project=project, group="started")
        issue = self.intake_item(project, create_user)
        with mock.patch("plane.app.views.intake.base.issue_activity.delay"):
            response = session_client.patch(
                self.url(project, issue), {"status": 1, "issue": {"state_id": str(doing.id)}}, format="json"
            )
        assert response.status_code == 200, response.data
        issue.refresh_from_db()
        assert issue.state_id == doing.id  # not the default state

    @pytest.mark.django_db
    def test_a_creator_cannot_skip_the_decision(self, workspace, project, state):
        from plane.db.models import IntakeIssue

        doing = State.objects.create(name="Doing", project=project, group="started")
        reporter = join(
            project, make_member(workspace, "reporter"), GlobalTeam.objects.create(workspace=workspace, name="Ops")
        )
        issue = self.intake_item(project, reporter)
        with mock.patch("plane.app.views.intake.base.issue_activity.delay"):
            client_for(reporter).patch(self.url(project, issue), {"issue": {"state_id": str(doing.id)}}, format="json")
        issue.refresh_from_db()
        assert issue.state.group == "triage"
        assert IntakeIssue.objects.get(issue=issue).status == 0


@pytest.mark.contract
class TestAnalyticsPermission:
    @pytest.mark.django_db
    def test_members_have_analytics_until_an_admin_takes_it_away(self, workspace, session_client):
        member = client_for(make_member(workspace, "member"))
        url = f"/api/workspaces/{workspace.slug}/analytics/pulse/"
        assert member.get(url).status_code == 200

        roles = {role.key: role for role in ensure_roles(workspace.id)}
        member_role = roles["member"]
        member_role.permissions = [key for key in member_role.permissions if key != "analytics.view"]
        member_role.save()
        assert member.get(url).status_code == 403
        # admins always keep it
        assert session_client.get(url).status_code == 200
