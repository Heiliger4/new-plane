"""Missed deadlines: the approved deadline, delay cases, the approval chain, escalation, history and the API."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    DeadlineChangeStatus,
    DelayCase,
    DelayDecision,
    Issue,
    IssueAssignee,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkItemDeadline,
    WorkspaceDeadlineSetting,
    WorkspaceMember,
    WorkspaceRole,
)
from plane.utils.deadlines import cases
from plane.utils.deadlines.detection import check_workspace
from plane.utils.deadlines.history import approved_deadline, record_deadline_change

# a proposed new due date (required with every justification)
FUTURE = (timezone.localdate() + timedelta(days=10)).isoformat()


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.deadline_task.send_deadline_email.delay") as email,
        mock.patch("plane.bgtasks.deadline_task.send_deadline_telegram.delay"),
    ):
        yield email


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
def org(workspace, create_user):
    """A project with a teamspace: a developer, a team lead, a director and a CTO."""
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    people = {key: person(workspace, key) for key in ("developer", "lead", "director", "cto", "outsider")}
    for user in people.values():
        ProjectMember.objects.create(project=project, member=user, role=15)
    team = ProjectTeam.objects.create(project=project, name="Backend")
    team.leads.set([people["lead"]])
    team.directors.set([people["director"]])
    for key in ("developer", "lead"):
        ProjectTeamMember.objects.create(team=team, member=people[key], project=project, workspace=workspace)
    project.ctos.set([people["cto"]])
    state = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
    setting = WorkspaceDeadlineSetting.objects.create(
        workspace=workspace, enabled=True, enabled_at=timezone.now() - timedelta(days=30)
    )
    return {"project": project, "team": team, "state": state, "setting": setting, "admin": create_user, **people}


def late_item(org, days_late=3, assignee="developer", name="Build the wallet"):
    issue = Issue.objects.create(
        name=name,
        project=org["project"],
        workspace=org["project"].workspace,
        state=org["state"],
        target_date=timezone.localdate() - timedelta(days=days_late),
    )
    IssueAssignee.objects.create(
        issue=issue, assignee=org[assignee], project=org["project"], workspace=org["project"].workspace
    )
    return issue


def workspace_today(org):
    from plane.utils.workspace_timezone import workspace_zone

    return timezone.now().astimezone(workspace_zone(workspace_id=org["project"].workspace_id)).date()


def allow_passed_dates(org, role_key):
    """Tick "Change a passed due date" for one of the workspace's roles."""
    from plane.utils.permissions.access import ensure_roles
    from plane.utils.permissions.registry import DEADLINES_CHANGE_PASSED

    role = next(role for role in ensure_roles(org["project"].workspace_id) if role.key == role_key)
    role.permissions = [*(role.permissions or []), DEADLINES_CHANGE_PASSED]
    role.save()
    return role


def open_case(org, **kwargs):
    issue = late_item(org, **kwargs)
    check_workspace(org["setting"])
    return DelayCase.objects.get(issue=issue)


@pytest.mark.contract
class TestApprovedDeadline:
    @pytest.mark.django_db
    def test_every_change_is_recorded_with_the_rank_of_who_made_it(self, org):
        issue = late_item(org, days_late=-5)
        original = issue.target_date
        record_deadline_change(issue.id, org["developer"].id, original, original + timedelta(days=1))
        record_deadline_change(issue.id, org["lead"].id, original + timedelta(days=1), original + timedelta(days=3))
        record_deadline_change(issue.id, org["director"].id, original + timedelta(days=3), original + timedelta(days=4))
        levels = list(
            WorkItemDeadline.objects.filter(issue=issue).order_by("created_at").values_list("level", flat=True)
        )
        assert levels == [0, 1, 2]
        assert approved_deadline(issue) == original + timedelta(days=4)

    @pytest.mark.django_db
    def test_a_lower_rank_cannot_change_a_higher_ranks_date(self, org):
        from plane.utils.deadlines.history import deadline_edit_denied

        issue = late_item(org, days_late=-5)
        record_deadline_change(issue.id, org["lead"].id, issue.target_date, issue.target_date + timedelta(days=3))
        assert "team lead" in deadline_edit_denied(org["developer"], issue)
        assert deadline_edit_denied(org["lead"], issue) is None
        record_deadline_change(issue.id, org["director"].id, issue.target_date, issue.target_date + timedelta(days=5))
        assert "director" in deadline_edit_denied(org["lead"], issue)
        assert deadline_edit_denied(org["cto"], issue) is None and deadline_edit_denied(org["admin"], issue) is None
        # deadline approvals can't be switched off any more: a setting saved while off doesn't unlock it
        org["setting"].enabled = False
        org["setting"].save()
        assert "director" in deadline_edit_denied(org["developer"], issue)

    @pytest.mark.django_db
    def test_the_work_item_refuses_the_change(self, org):
        issue = late_item(org, days_late=-5)
        record_deadline_change(issue.id, org["director"].id, issue.target_date, issue.target_date + timedelta(days=5))
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            refused = client_for(org["lead"]).patch(url, {"target_date": "2030-01-01"}, format="json")
        assert refused.status_code == 403 and "director" in refused.data["error"]


@pytest.mark.contract
class TestOverdueLock:
    @pytest.mark.django_db
    def test_a_passed_due_date_is_moved_only_where_the_role_allows_it(self, org):
        from plane.utils.deadlines.history import deadline_edit_denied

        late = late_item(org, days_late=2)
        # nobody by rank alone: not a director, a CTO or a workspace admin
        for who in ("developer", "lead", "director", "cto", "admin"):
            assert "has passed" in deadline_edit_denied(org[who], late), who
        # ticked for the Admin role, admins move it
        allow_passed_dates(org, "admin")
        assert deadline_edit_denied(org["admin"], late) is None
        assert "has passed" in deadline_edit_denied(org["director"], late)
        # a due date still ahead stays the member's to change
        assert deadline_edit_denied(org["developer"], late_item(org, days_late=-3, name="Later")) is None

    @pytest.mark.django_db
    def test_the_due_time_counts(self, org):
        from datetime import time

        from plane.utils.deadlines.history import deadline_edit_denied, overdue

        today = workspace_today(org)
        due = late_item(org, days_late=0)
        due.target_date, due.target_time = today, time(0, 0)
        due.save()
        assert overdue(due) and "has passed" in deadline_edit_denied(org["developer"], due)
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{due.id}/deadline/"
        data = client_for(org["developer"]).get(url).data
        assert data["is_overdue"] and data["can_request"], data
        assert client_for(org["developer"]).post(f"{url}request/", {}, format="json").status_code in (200, 201)
        # the same day, before its time, it isn't late yet
        later = late_item(org, days_late=0, name="Later today")
        later.target_date, later.target_time = today, time(23, 59, 59)
        later.save()
        assert not overdue(later)
        # with no time it is due at the workspace's default due time
        later.target_time = None
        later.save()
        org["setting"].default_due_time = time(23, 59, 59)
        org["setting"].save()
        assert not overdue(later)
        org["setting"].default_due_time = time(0, 0)
        org["setting"].save()
        assert overdue(later)

    @pytest.mark.django_db
    def test_a_work_item_on_hold_is_not_locked(self, org):
        from plane.db.models import State
        from plane.utils.deadlines.history import deadline_edit_denied

        late = late_item(org, days_late=2)
        hold = State.objects.create(
            name="On hold", project=org["project"], workspace=org["project"].workspace, group="on_hold"
        )
        late.state = hold
        late.save()
        assert deadline_edit_denied(org["developer"], late) is None

    @pytest.mark.django_db
    def test_the_work_item_refuses_moving_a_passed_date(self, org):
        late = late_item(org, days_late=2)
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{late.id}/"
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            refused = client_for(org["developer"]).patch(url, {"target_date": "2030-01-01"}, format="json")
            director = client_for(org["director"]).patch(url, {"target_date": "2030-01-01"}, format="json")
            allow_passed_dates(org, "admin")
            allowed = client_for(org["admin"]).patch(url, {"target_date": "2030-01-01"}, format="json")
        assert refused.status_code == 403 and "has passed" in refused.data["error"]
        assert director.status_code == 403 and "has passed" in director.data["error"]
        assert allowed.status_code == 204


@pytest.mark.contract
class TestNoCompletionWhileWaiting:
    @pytest.mark.django_db
    def test_a_late_item_waiting_for_its_delay_cannot_be_completed(self, org):
        case = open_case(org)
        issue = case.issue
        project = org["project"]
        done = State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")
        doing = State.objects.create(name="Doing", project=project, workspace=project.workspace, group="started")
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            # below director the state is locked; nobody completes it while its case is open
            for who, reason in (("developer", "state can't change"), ("director", "waiting")):
                refused = client_for(org[who]).patch(url, {"state_id": str(done.id)}, format="json")
                assert refused.status_code == 403 and reason in refused.data["error"], who
            # a director moves it to other states
            assert client_for(org["director"]).patch(url, {"state_id": str(doing.id)}, format="json").status_code == 204
            # once the case is decided it can be completed
            DelayCase.objects.filter(pk=case.pk).update(status="approved")
            assert client_for(org["developer"]).patch(url, {"state_id": str(done.id)}, format="json").status_code == 204
        issue.refresh_from_db()
        assert issue.state_id == done.id


def make_super_admin(user):
    from plane.license.models import Instance, InstanceAdmin

    instance = Instance.objects.first() or Instance.objects.create(
        instance_name="Test",
        instance_id=uuid4().hex,
        current_version="1.0.0",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )
    InstanceAdmin.objects.create(instance=instance, user=user, role=20)
    return user


@pytest.mark.contract
class TestSuperAdmin:
    """The Super Admin may do everything and decide anything, whatever their role in the workspace."""

    @pytest.mark.django_db
    def test_decides_any_step_and_completes_a_late_item(self, org):
        boss = make_super_admin(person(org["project"].workspace, "superadmin", role=15))
        ProjectMember.objects.create(project=org["project"], member=boss, role=15)
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert case.status == "pending_lead"
        assert cases.decide(case, boss, "approve", "Approved by the Super Admin") is None
        # a late item with its case open: the Super Admin still completes it
        other = open_case(org, name="Another late one")
        project = org["project"]
        done = State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{other.issue_id}/"
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            response = client_for(boss).patch(url, {"state_id": str(done.id)}, format="json")
        assert response.status_code == 204, response.data

    @pytest.mark.django_db
    def test_every_open_case_waits_on_them_and_they_decide_before_the_justification(self, org):
        from plane.utils.deadlines.access import case_actions, waiting_on

        boss = make_super_admin(person(org["project"].workspace, "superadmin", role=15))
        ProjectMember.objects.create(project=org["project"], member=boss, role=15)
        waiting = open_case(org)
        submitted = open_case(org, name="Justified already")
        cases.submit(submitted, org["developer"], "Reason", "other", FUTURE)
        workspace_id = org["project"].workspace_id
        assert set(waiting_on(workspace_id, boss.id)) == {waiting, submitted}
        # the others still only see what is at their own step
        assert waiting not in set(waiting_on(workspace_id, org["director"].id))

        actions = case_actions(waiting, boss)
        assert actions["can_decide"] and actions["approve_is_final"] and not actions["can_return"]
        assert "already with the developer" in cases.decide(waiting, boss, "return", "Back")
        assert "Set the due date" in cases.decide(waiting, boss, "approve", "Fine")
        assert cases.decide(waiting, boss, "approve", "Fine", date=FUTURE) is None
        waiting.refresh_from_db()
        assert waiting.status == "approved" and waiting.issue.target_date.isoformat() == FUTURE
        # nobody else decides a case still waiting for its justification
        other = open_case(org, name="Still with the developer")
        assert cases.decide(other, org["director"], "approve", "Fine", date=FUTURE) is not None

    @pytest.mark.django_db
    def test_every_permission_and_every_project_action(self, org):
        from plane.utils.permissions.access import has_permission
        from plane.utils.permissions.registry import PERMISSION_REGISTRY

        workspace = org["project"].workspace
        boss = make_super_admin(person(workspace, "superadmin", role=15))
        ProjectMember.objects.create(project=org["project"], member=boss, role=5)
        assert all(has_permission(boss, key, workspace_id=workspace.id) for key in PERMISSION_REGISTRY)
        # a project-admin action, though they're only a guest in the project
        url = f"/api/workspaces/{workspace.slug}/projects/{org['project'].id}/states/"
        response = client_for(boss).post(url, {"name": "Review", "group": "started", "color": "#000000"}, format="json")
        assert response.status_code == 200 or response.status_code == 201, response.data
        # the same member without the Super Admin is refused
        plain = person(workspace, "plain", role=15)
        ProjectMember.objects.create(project=org["project"], member=plain, role=5)
        assert client_for(plain).post(url, {"name": "Other", "group": "started"}, format="json").status_code == 403


@pytest.mark.contract
class TestStateLockedWhileLate:
    """Like its due date, a late work item's state is locked below director until Approvals decides its delay."""

    def url(self, org, issue):
        return f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"

    def doing(self, org):
        return State.objects.create(
            name="Doing", project=org["project"], workspace=org["project"].workspace, group="started"
        )

    @pytest.mark.django_db
    def test_late_before_and_while_its_case_is_open(self, org):
        issue = late_item(org)
        doing = self.doing(org)
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            # late, before the daily check opens a case
            refused = client_for(org["developer"]).patch(
                self.url(org, issue), {"state_id": str(doing.id)}, format="json"
            )
            assert refused.status_code == 403 and "state" in refused.data["error"]
            check_workspace(org["setting"])
            for who in ("developer", "lead"):
                response = client_for(org[who]).patch(self.url(org, issue), {"state_id": str(doing.id)}, format="json")
                assert response.status_code == 403, who
            # directors and above still move it
            moved = client_for(org["cto"]).patch(self.url(org, issue), {"state_id": str(doing.id)}, format="json")
            assert moved.status_code == 204
        issue.refresh_from_db()
        assert issue.state_id == doing.id

    @pytest.mark.django_db
    def test_unlocked_once_approvals_decides(self, org):
        doing = self.doing(org)
        for decision in ("approved", "rejected"):
            case = open_case(org, name=f"Item {decision}")
            DelayCase.objects.filter(pk=case.pk).update(status=decision)
            with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
                response = client_for(org["developer"]).patch(
                    self.url(org, case.issue), {"state_id": str(doing.id)}, format="json"
                )
            assert response.status_code == 204, decision

    @pytest.mark.django_db
    def test_on_time_items_move_freely_and_the_panel_says_when_locked(self, org):
        on_time = late_item(org, days_late=-3, name="Not late")
        late = late_item(org, name="Late")
        with mock.patch("plane.app.views.issue.base.issue_activity.delay"):
            response = client_for(org["developer"]).patch(
                self.url(org, on_time), {"state_id": str(self.doing(org).id)}, format="json"
            )
        assert response.status_code == 204
        panel = lambda who, issue: client_for(org[who]).get(f"{self.url(org, issue)}deadline/").data  # noqa: E731
        assert panel("developer", late)["state_locked"] is True
        assert panel("director", late)["state_locked"] is False
        assert panel("developer", on_time)["state_locked"] is False


@pytest.mark.contract
class TestDetection:
    @pytest.mark.django_db
    def test_a_missed_deadline_opens_one_case_per_assignee_once(self, org):
        issue = late_item(org)
        check_workspace(org["setting"])
        check_workspace(org["setting"])
        case = DelayCase.objects.get(issue=issue)
        assert case.developer == org["developer"] and case.status == "awaiting_justification"
        assert case.missed_date == issue.target_date and case.days_late == 3
        assert DelayCase.objects.filter(issue=issue).count() == 1

    @pytest.mark.django_db
    def test_nothing_opens_for_a_deadline_missed_before_the_workspace_counted_them(self, org):
        org["setting"].enabled_at = timezone.now()
        org["setting"].save()
        late_item(org, days_late=5)
        check_workspace(org["setting"])
        assert not DelayCase.objects.exists()

    @pytest.mark.django_db
    def test_on_hold_and_done_on_time_are_not_late(self, org):
        held = State.objects.create(
            name="On hold", project=org["project"], group="started", system_key="third_party_on_hold"
        )
        issue = late_item(org)
        Issue.objects.filter(pk=issue.pk).update(state=held)
        check_workspace(org["setting"])
        assert not DelayCase.objects.exists()

    @pytest.mark.django_db
    def test_overdue_the_day_after_its_due_date_whatever_grace_period_was_saved(self, org):
        org["setting"].grace_days = 5
        org["setting"].save()
        due_today = late_item(org, days_late=0, name="Due today")
        late = late_item(org, days_late=1, name="Due yesterday")
        check_workspace(org["setting"])
        assert list(DelayCase.objects.values_list("issue_id", flat=True)) == [late.id]
        assert not DelayCase.objects.filter(issue=due_today).exists()

    @pytest.mark.django_db
    def test_every_hour_a_due_time_past_today_opens_its_case_the_same_day(self, org):
        from datetime import datetime, time

        from plane.utils.deadlines.detection import hourly_open
        from plane.utils.workspace_timezone import workspace_zone

        zone = workspace_zone(workspace_id=org["project"].workspace_id)
        noon = datetime.combine(workspace_today(org), time(12, 0), tzinfo=zone)
        morning = late_item(org, days_late=0, name="Due at nine")
        evening = late_item(org, days_late=0, name="Due at three")
        no_time = late_item(org, days_late=0, name="Due today, no time")
        yesterday = late_item(org, days_late=1, name="Due yesterday")
        for issue, due in ((morning, time(9, 0)), (evening, time(15, 0))):
            Issue.objects.filter(pk=issue.pk).update(target_date=noon.date(), target_time=due)
        Issue.objects.filter(pk=no_time.pk).update(target_date=noon.date())

        hourly_open(now=noon)
        hourly_open(now=noon)
        opened = set(DelayCase.objects.values_list("issue_id", flat=True))
        assert opened == {morning.id, yesterday.id}
        assert DelayCase.objects.get(issue=morning).missed_date == noon.date()

        # the every-minute check: no time means the default due time (18:00), and each case opens once
        assert org["setting"].default_due_time == time(18, 0)
        hourly_open(now=noon.replace(hour=15, minute=1), recent=True)
        assert set(DelayCase.objects.values_list("issue_id", flat=True)) == {morning.id, yesterday.id, evening.id}
        hourly_open(now=noon.replace(hour=17, minute=59), recent=True)
        assert not DelayCase.objects.filter(issue=no_time).exists()
        hourly_open(now=noon.replace(hour=18, minute=0), recent=True)
        hourly_open(now=noon.replace(hour=18, minute=1), recent=True)
        assert DelayCase.objects.filter(issue=no_time).count() == 1
        assert DelayCase.objects.count() == 4

    @pytest.mark.django_db
    def test_every_workspace_is_checked_counting_from_when_it_first_was(self, org, create_user):
        from plane.db.models import Workspace, WorkspaceDeadlineSetting
        from plane.utils.deadlines.detection import daily_check

        # a workspace that never had a setting, and one that had approvals switched off
        other = Workspace.objects.create(name="Other", owner=create_user, slug=f"other-{uuid4().hex[:6]}")
        org["setting"].enabled = False
        org["setting"].save()
        late_item(org, days_late=2)
        daily_check()
        new = WorkspaceDeadlineSetting.objects.get(workspace=other)
        assert new.enabled and new.enabled_at is not None
        org["setting"].refresh_from_db()
        assert org["setting"].enabled and org["setting"].enabled_at > timezone.now() - timedelta(minutes=5)
        # their deadlines count from now: the item missed two days ago opens no case
        assert not DelayCase.objects.exists()


@pytest.mark.contract
class TestApprovalChain:
    @pytest.mark.django_db
    def test_developer_lead_then_the_director_decides(self, org):
        case = open_case(org)
        assert "Propose the new due date" in cases.submit(case, org["developer"], "The API was down", "third_party")
        assert cases.submit(case, org["developer"], "The API was down", "third_party", FUTURE) is None
        case.refresh_from_db()
        assert case.status == "pending_lead" and case.current_approver_ids == [str(org["lead"].id)]
        # the lead sets their own date
        lead_date = (timezone.localdate() + timedelta(days=6)).isoformat()
        assert cases.decide(case, org["lead"], "approve", "Fine", lead_date) is None
        case.refresh_from_db()
        assert case.status == "pending_director" and case.requested_date.isoformat() == lead_date
        # the director's approval is final and sets the date
        assert cases.decide(case, org["director"], "approve", "OK") is None
        case.refresh_from_db()
        assert case.status == "approved" and case.closed_at is not None
        assert Issue.objects.get(pk=case.issue_id).target_date.isoformat() == lead_date
        steps = list(DelayDecision.objects.filter(case=case).order_by("created_at").values_list("step", "decision"))
        assert steps == [
            ("system", "opened"),
            ("developer", "submitted"),
            ("team_lead", "approved"),
            ("director", "approved"),
        ]

    @pytest.mark.django_db
    def test_a_director_can_send_it_to_the_cto(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine")
        assert "Only a director" in cases.decide(DelayCase.objects.get(pk=case.pk), org["cto"], "forward", "x")
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["director"], "forward", "CTO should look") is None
        case.refresh_from_db()
        assert case.status == "pending_cto" and case.current_approver_ids == [str(org["cto"].id)]
        cto_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        assert cases.decide(case, org["cto"], "approve", "Agreed", cto_date) is None
        case.refresh_from_db()
        assert case.status == "approved"
        assert Issue.objects.get(pk=case.issue_id).target_date.isoformat() == cto_date

    @pytest.mark.django_db
    def test_only_the_current_step_decides_and_nobody_their_own(self, org):
        case = open_case(org)
        assert "isn't waiting for an approval" in cases.decide(case, org["lead"], "approve", "Early")
        assert "Only the developer" in cases.submit(case, org["lead"], "x", "other", FUTURE)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert "can't decide" in cases.decide(case, org["outsider"], "approve", "Me too")
        assert "comment is required" in cases.decide(case, org["lead"], "approve", " ")
        # a workspace admin outside the chain can't act; the Super Admin can, and their approval is final
        assert "can't decide" in cases.decide(case, org["admin"], "approve", "Admin approves")
        boss = make_super_admin(person(org["project"].workspace, "superadmin", role=20))
        assert cases.decide(case, boss, "approve", "Super Admin approves") is None
        case.refresh_from_db()
        assert case.status == "approved"

    @pytest.mark.django_db
    def test_a_director_decides_in_the_team_leads_place(self, org):
        from plane.utils.deadlines.access import case_actions

        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert case.status == "pending_lead"
        actions = case_actions(case, org["director"])
        assert actions["can_decide"] and actions["approve_is_final"] and actions["acting_as"] == "director"
        assert cases.decide(case, org["director"], "approve", "Taking it over") is None
        case.refresh_from_db()
        # final, as at the director's own step, and the date is set
        assert case.status == "approved"
        assert Issue.objects.get(pk=case.issue_id).target_date.isoformat() == FUTURE
        approved = DelayDecision.objects.get(case=case, step="team_lead", decision="approved")
        assert approved.acting_as == "director"

    @pytest.mark.django_db
    def test_a_case_the_lead_lets_run_late_waits_on_the_director_too(self, org):
        from plane.utils.deadlines.access import waiting_on

        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        workspace_id = org["project"].workspace_id
        # in time: only the lead's
        assert list(waiting_on(workspace_id, org["director"].id)) == []
        DelayCase.objects.filter(pk=case.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        # past its time: the director (and the CTO) can step in; the lead still has it
        assert [c.pk for c in waiting_on(workspace_id, org["director"].id)] == [case.pk]
        assert [c.pk for c in waiting_on(workspace_id, org["cto"].id)] == [case.pk]
        assert [c.pk for c in waiting_on(workspace_id, org["lead"].id)] == [case.pk]
        assert list(waiting_on(workspace_id, org["outsider"].id)) == []

    @pytest.mark.django_db
    def test_a_director_can_send_it_to_the_cto_from_the_team_leads_step(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["director"], "forward", "CTO should look") is None
        case.refresh_from_db()
        assert case.status == "pending_cto"
        # nobody decides their own delay
        assert "own delay" in cases.decide(case, org["developer"], "approve", "Mine")

    @pytest.mark.django_db
    def test_a_missing_lead_is_skipped(self, org):
        org["team"].leads.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert case.status == "pending_director"
        assert DelayDecision.objects.filter(case=case, step="team_lead", decision="skipped").exists()

    @pytest.mark.django_db
    def test_nobody_in_the_chain_goes_to_the_owner(self, org):
        org["team"].leads.clear()
        org["team"].directors.clear()
        org["project"].ctos.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert case.status == "pending_admin" and str(org["admin"].id) in case.current_approver_ids
        assert cases.decide(case, org["admin"], "approve", "OK") is None
        case.refresh_from_db()
        assert case.status == "approved"

    @pytest.mark.django_db
    def test_a_teamspace_without_a_director_skips_to_the_cto_not_every_workspace_director(
        self, org, no_background_tasks
    ):
        from plane.utils.permissions.access import ensure_roles

        workspace = org["project"].workspace
        director_role = {role.key: role for role in ensure_roles(workspace.id)}["director"]
        ws_directors = [person(workspace, f"wsdirector{n}", role=20) for n in range(3)]
        WorkspaceMember.objects.filter(member__in=ws_directors).update(custom_role=director_role)
        org["team"].directors.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine")
        case.refresh_from_db()
        assert case.status == "pending_cto" and case.current_approver_ids == [str(org["cto"].id)]
        assert DelayDecision.objects.filter(case=case, step="director", decision="skipped").exists()
        # and a late lead step tells the CTO, not the workspace's Directors
        late = open_case(org, name="Another")
        cases.submit(late, org["developer"], "Reason", "other", FUTURE)
        DelayCase.objects.filter(pk=late.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        no_background_tasks.reset_mock()
        check_workspace(org["setting"])
        told = {str(call.args[0]) for call in no_background_tasks.call_args_list}
        assert str(org["cto"].id) in told and not told & {str(user.id) for user in ws_directors}

    @pytest.mark.django_db
    def test_with_no_director_or_cto_the_workspace_directors_decide_then_the_owner(self, org):
        from plane.utils.permissions.access import ensure_roles

        workspace = org["project"].workspace
        named = {role.key: role for role in ensure_roles(workspace.id)}
        # every admin-level member holds a named role, the owner included
        WorkspaceMember.objects.filter(workspace=workspace, member=org["admin"]).update(custom_role=named["ceo"])
        ws_director = person(workspace, "wsdirector", role=20)
        WorkspaceMember.objects.filter(member=ws_director).update(custom_role=named["director"])
        org["team"].leads.clear()
        org["team"].directors.clear()
        org["project"].ctos.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        # the workspace's Directors give the final approval, not the C-Suite or the Admins
        assert case.status == "pending_director" and case.current_approver_ids == [str(ws_director.id)]
        # with no Director either, the owner (no Super Admin here) decides
        WorkspaceMember.objects.filter(member=ws_director).update(custom_role=None, role=15)
        other = open_case(org, name="Another one")
        cases.submit(other, org["developer"], "Reason", "other", FUTURE)
        other.refresh_from_db()
        assert other.status == "pending_admin" and other.current_approver_ids == [str(org["admin"].id)]

    @pytest.mark.django_db
    def test_the_lead_changes_the_date_and_the_director_gives_the_final_approval(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Blocked by the bank's API", "blocked", FUTURE)
        lead_date = (timezone.localdate() + timedelta(days=5)).isoformat()
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Sooner", date=lead_date) is None
        case.refresh_from_db()
        assert case.status == "pending_director" and str(case.requested_date) == lead_date
        assert cases.decide(case, org["director"], "approve", "Agreed") is None
        case.refresh_from_db()
        assert case.status == "approved" and str(case.issue.target_date) == lead_date

    @pytest.mark.django_db
    def test_with_no_director_or_cto_the_final_approval_is_not_the_leads(self, org):
        org["team"].directors.clear()
        org["project"].ctos.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine") is None
        case.refresh_from_db()
        # the lead's approval is never the last one: with no Director in the workspace, the owner decides
        assert case.status == "pending_admin" and case.current_approver_ids == [str(org["admin"].id)]
        assert cases.decide(case, org["admin"], "approve", "OK") is None
        case.refresh_from_db()
        assert case.status == "approved"

    @pytest.mark.django_db
    def test_one_person_in_two_roles_approves_both_at_once(self, org):
        org["team"].directors.set([org["lead"]])
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine")
        case.refresh_from_db()
        # as the director too, their approval is final
        assert case.status == "approved"
        assert DelayDecision.objects.filter(case=case, actor=org["lead"], decision="approved").count() == 2

    @pytest.mark.django_db
    def test_a_lead_who_is_late_goes_straight_to_the_director(self, org):
        case = open_case(org, assignee="lead")
        cases.submit(case, org["lead"], "Reason", "other", FUTURE)
        case.refresh_from_db()
        assert case.status == "pending_director"

    @pytest.mark.django_db
    def test_send_back_as_often_as_needed(self, org):
        case = open_case(org)
        for round_ in range(3):
            cases.submit(DelayCase.objects.get(pk=case.pk), org["developer"], f"Try {round_}", "other", FUTURE)
            assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "return", "More detail") is None
        case.refresh_from_db()
        assert case.status == "awaiting_justification" and case.return_count == 3
        cases.submit(case, org["developer"], "Final", "other", FUTURE)
        # every version of the justification stays in the history
        assert list(
            DelayDecision.objects.filter(case=case, decision="submitted")
            .order_by("created_at")
            .values_list("justification", flat=True)
        ) == ["Try 0", "Try 1", "Try 2", "Final"]

    @pytest.mark.django_db
    def test_a_rejected_case_can_be_resubmitted(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "reject", "Not acceptable") is None
        case.refresh_from_db()
        assert case.status == "rejected" and not case.is_open
        assert "isn't waiting" in cases.decide(case, org["director"], "approve", "Late")
        assert cases.submit(case, org["developer"], "Better reason", "other", FUTURE) is None
        case.refresh_from_db()
        assert case.status == "pending_lead" and case.closed_at is None


@pytest.mark.contract
class TestANewDateFromAboveClosesTheCase:
    """A due date set by a director or above is the decision the justification was for: the case closes."""

    @pytest.mark.django_db
    @pytest.mark.parametrize("who", ["director", "cto", "admin"])
    def test_a_final_approver_setting_the_date_closes_the_open_case(self, org, who):
        case = open_case(org)
        new = workspace_today(org) + timedelta(days=5)
        record_deadline_change(case.issue_id, org[who].id, case.missed_date, new)
        case.refresh_from_db()
        assert case.status == "approved" and case.requested_date == new and case.closed_at is not None
        last = DelayDecision.objects.filter(case=case).order_by("-created_at").first()
        assert last.decision == "approved" and last.actor_id == org[who].id and last.date == new
        # on time now: the daily check opens nothing new
        check_workspace(org["setting"])
        assert DelayCase.objects.filter(issue_id=case.issue_id).count() == 1

    @pytest.mark.django_db
    def test_it_closes_whatever_step_the_case_is_at(self, org):
        case = open_case(org)
        assert cases.submit(case, org["developer"], "Blocked by the bank", "other", FUTURE) is None
        case.refresh_from_db()
        assert case.status == "pending_lead"
        record_deadline_change(
            case.issue_id, org["director"].id, case.missed_date, workspace_today(org) + timedelta(days=4)
        )
        case.refresh_from_db()
        assert case.status == "approved"

    @pytest.mark.django_db
    def test_a_team_leads_date_or_a_date_not_after_today_leaves_it_open(self, org):
        case = open_case(org)
        record_deadline_change(
            case.issue_id, org["lead"].id, case.missed_date, workspace_today(org) + timedelta(days=4)
        )
        case.refresh_from_db()
        assert case.status == "awaiting_justification"
        record_deadline_change(
            case.issue_id, org["director"].id, workspace_today(org) + timedelta(days=4), workspace_today(org)
        )
        case.refresh_from_db()
        assert case.status == "awaiting_justification"


@pytest.mark.contract
class TestUpkeep:
    @pytest.mark.django_db
    def test_a_late_step_escalates_once_but_stays_with_its_own_approver(self, org, no_background_tasks):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        DelayCase.objects.filter(pk=case.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        no_background_tasks.reset_mock()
        assert check_workspace(org["setting"])["escalated"] == 1
        assert check_workspace(org["setting"])["escalated"] == 0
        case.refresh_from_db()
        # the director is told, the lead reminded; it still waits on the lead (the director may decide in their place)
        told = {str(call.args[0]) for call in no_background_tasks.call_args_list}
        assert {str(org["director"].id), str(org["lead"].id)} <= told
        assert case.current_approver_ids == [str(org["lead"].id)] and case.status == "pending_lead"
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine") is None

    @pytest.mark.django_db
    def test_past_the_cto_the_admins_are_told_and_the_cto_still_decides(self, org, no_background_tasks):
        from plane.utils.permissions.access import ensure_roles

        workspace = org["project"].workspace
        named = {role.key: role for role in ensure_roles(workspace.id)}
        # admin-level members with a named role: a workspace Director, C-Suite and a custom Manager role
        manager = WorkspaceRole.objects.create(workspace=workspace, key="manager", name="Manager", base_role=20)
        others = [person(workspace, key, role=20) for key in ("wsdirector", "csuite", "manager")]
        for user, role in zip(others, (named["director"], named["ceo"], manager)):
            WorkspaceMember.objects.filter(workspace=workspace, member=user).update(custom_role=role)
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine")
        cases.decide(DelayCase.objects.get(pk=case.pk), org["director"], "forward", "CTO should look")
        DelayCase.objects.filter(pk=case.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        no_background_tasks.reset_mock()
        assert check_workspace(org["setting"])["escalated"] == 1
        case.refresh_from_db()
        assert case.status == "pending_cto" and case.current_approver_ids == [str(org["cto"].id)]
        told = {str(call.args[0]) for call in no_background_tasks.call_args_list}
        # the Admins are told; not the Directors, C-Suite or Managers
        assert str(org["admin"].id) in told
        assert not told & {str(user.id) for user in others}

    @pytest.mark.django_db
    def test_an_old_escalation_to_everyone_shrinks_on_the_daily_check(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other", FUTURE)
        bystander = person(org["project"].workspace, "bystander", role=20)
        DelayCase.objects.filter(pk=case.pk).update(
            escalated_at=timezone.now(),
            current_approver_ids=[str(org["lead"].id), str(org["director"].id), str(bystander.id)],
        )
        check_workspace(org["setting"])
        case.refresh_from_db()
        assert case.current_approver_ids == [str(org["lead"].id)]

    @pytest.mark.django_db
    def test_the_history_outlives_a_deleted_work_item(self, org):
        case = open_case(org)
        Issue.objects.filter(pk=case.issue_id).update(deleted_at=timezone.now())
        check_workspace(org["setting"])
        case.refresh_from_db()
        assert case.status == "cancelled" and case.issue_identifier.startswith("WAL-")
        assert DelayDecision.objects.filter(case=case).count() == 2


@pytest.mark.contract
class TestApprovalsApi:
    def url(self, org, path):
        return f"/api/workspaces/{org['project'].workspace.slug}/{path}"

    @pytest.mark.django_db
    def test_a_justification_without_a_category_counts_as_other(self, org):
        case = open_case(org)
        developer = client_for(org["developer"])
        assert developer.get(self.url(org, "approvals/summary/")).data["my_open"] == 1
        submitted = developer.post(
            self.url(org, f"delay-cases/{case.id}/submit/"),
            {"justification": "The bank was late", "requested_date": FUTURE},
            format="json",
        )
        assert submitted.status_code == 200, submitted.data
        case.refresh_from_db()
        assert case.category == "other"
        # still theirs to follow while it waits on the team lead
        summary = developer.get(self.url(org, "approvals/summary/")).data
        assert summary["to_justify"] == 0 and summary["my_open"] == 1

    @pytest.mark.django_db
    def test_the_whole_flow_through_the_api(self, org):
        case = open_case(org)
        developer, lead = client_for(org["developer"]), client_for(org["lead"])

        summary = developer.get(self.url(org, "approvals/summary/")).data
        assert summary["show"] and summary["to_justify"] == 1
        mine = developer.get(self.url(org, "delay-cases/?tab=mine")).data["cases"]
        assert mine[0]["can_submit"] is True
        # filtered by status
        assert len(developer.get(self.url(org, "delay-cases/?tab=mine&status=open")).data["cases"]) == 1
        assert developer.get(self.url(org, "delay-cases/?tab=mine&status=approved")).data["cases"] == []
        submitted = developer.post(
            self.url(org, f"delay-cases/{case.id}/submit/"),
            {"justification": "Waiting on the bank", "category": "third_party", "requested_date": FUTURE},
            format="json",
        )
        assert submitted.status_code == 200, submitted.data

        waiting = lead.get(self.url(org, "delay-cases/?tab=waiting")).data["cases"]
        assert [row["id"] for row in waiting] == [str(case.id)] and waiting[0]["acting_as"] == "team_lead"
        assert (
            lead.post(
                self.url(org, f"delay-cases/{case.id}/decide/"), {"decision": "approve"}, format="json"
            ).status_code
            == 400
        )
        decided = lead.post(
            self.url(org, f"delay-cases/{case.id}/decide/"), {"decision": "approve", "comment": "Fine"}, format="json"
        )
        assert decided.status_code == 200 and decided.data["status"] == "pending_director"
        # decided by me, filtered by status and by the missed date
        listed = lead.get(self.url(org, "delay-cases/?tab=decided&status=open")).data["cases"]
        assert [row["id"] for row in listed] == [str(case.id)]
        assert lead.get(self.url(org, "delay-cases/?tab=decided&status=approved")).data["cases"] == []
        missed = case.missed_date.isoformat()
        assert len(lead.get(self.url(org, f"delay-cases/?tab=decided&from={missed}&to={missed}")).data["cases"]) == 1
        later = (case.missed_date + timedelta(days=1)).isoformat()
        assert lead.get(self.url(org, f"delay-cases/?tab=decided&from={later}")).data["cases"] == []
        assert [row["decision"] for row in decided.data["decisions"]][-1] == "approved"

        # someone outside the case doesn't see it
        assert client_for(org["outsider"]).get(self.url(org, f"delay-cases/{case.id}/")).status_code == 404
        assert client_for(org["outsider"]).get(self.url(org, "delay-cases/?tab=all")).status_code == 403

    @pytest.mark.django_db
    def test_work_item_panel_settings_metrics_and_export(self, org):
        case = open_case(org)
        admin = client_for(org["admin"])
        panel = (
            client_for(org["developer"])
            .get(self.url(org, f"projects/{org['project'].id}/issues/{case.issue_id}/deadline/"))
            .data
        )
        assert panel["enabled"] and panel["cases"][0]["id"] == str(case.id)
        # the developer shows with their teamspace, not "Developer"
        assert panel["cases"][0]["step_label"] == "Backend"
        assert panel["cases"][0]["developer_teamspace"] == "Backend"
        # its leads and directors show with the teamspace's name, the CTO by role
        from plane.utils.deadlines.serialize import role_label

        assert role_label(case, "team_lead") == "Backend Team Lead"
        assert role_label(case, "director") == "Backend Director"
        assert role_label(case, "cto") == "CTO"

        assert (
            client_for(org["developer"])
            .patch(self.url(org, "deadline-settings/"), {"step_days": 3}, format="json")
            .status_code
            == 403
        )
        # only the time per step is set; approvals stay on and there is no grace period
        saved = admin.patch(
            self.url(org, "deadline-settings/"), {"enabled": False, "grace_days": 2, "step_days": 3}, format="json"
        )
        assert saved.status_code == 200 and saved.data["step_days"] == 3 and saved.data["enabled"] is True
        assert "grace_days" not in saved.data
        org["setting"].refresh_from_db()
        assert org["setting"].enabled and org["setting"].grace_days == 0
        assert admin.patch(self.url(org, "deadline-settings/"), {"step_days": 0}, format="json").status_code == 400

        # days off: single days and ranges, kept sorted, a repeat dropped; a broken one is refused
        days_off = [
            {"from": "2027-01-19", "to": "2027-01-21"},
            {"from": "2027-01-07"},
            {"from": "2027-01-07", "to": "2027-01-07"},
        ]
        saved = admin.patch(self.url(org, "deadline-settings/"), {"default_due_time": "17:30"}, format="json")
        assert saved.status_code == 200 and saved.data["default_due_time"] == "17:30"
        assert (
            admin.patch(self.url(org, "deadline-settings/"), {"default_due_time": "late"}, format="json").status_code
            == 400
        )
        saved = admin.patch(self.url(org, "deadline-settings/"), {"days_off": days_off}, format="json")
        assert saved.status_code == 200
        assert saved.data["days_off"] == [
            {"from": "2027-01-07", "to": "2027-01-07"},
            {"from": "2027-01-19", "to": "2027-01-21"},
        ]
        for broken in ([{"from": "2027-01-09", "to": "2027-01-08"}], [{"from": "soon"}], "2027-01-07"):
            assert (
                admin.patch(self.url(org, "deadline-settings/"), {"days_off": broken}, format="json").status_code == 400
            )

        metrics = admin.get(self.url(org, "deadline-metrics/")).data
        assert metrics["metrics"]["cases_by_step"] == {"awaiting_justification": 1}
        assert metrics["organization"]["levels"] == 4
        # the lists show a team lead with the teamspace they lead, not just "Team Lead"
        assert metrics["organization"]["led_teamspaces"][str(org["lead"].id)] == ["Backend"]
        export = admin.get(self.url(org, "delay-cases/export/"))
        assert export.status_code == 200 and b"Build the wallet" in export.content
        workbook = admin.get(self.url(org, "delay-cases/export/?file=xlsx"))
        assert workbook.status_code == 200 and workbook["Content-Type"].startswith("application/vnd.openxmlformats")
        from io import BytesIO

        from openpyxl import load_workbook

        sheets = load_workbook(BytesIO(workbook.content))
        assert sheets.sheetnames == ["Cases", "History"]
        cases_sheet = sheets["Cases"]
        header = [cell.value for cell in cases_sheet[1]]
        row = dict(zip(header, [cell.value for cell in cases_sheet[2]]))
        assert row["Teamspace"] == "Backend" and row["Waiting on"] == "Backend"
        assert sheets["Cases"]["B2"].value == "Build the wallet"

    @pytest.mark.django_db
    def test_approvers_and_admins_see_it_and_others_only_with_a_case(self, org):
        # a setting saved while approvals could be switched off doesn't hide them
        org["setting"].enabled = False
        org["setting"].save()
        assert client_for(org["lead"]).get(self.url(org, "approvals/summary/")).data["show"] is True
        assert client_for(org["admin"]).get(self.url(org, "approvals/summary/")).data["show"] is True
        assert client_for(org["outsider"]).get(self.url(org, "approvals/summary/")).data["show"] is False


@pytest.mark.contract
class TestAskingForANewDate:
    def url(self, org, path):
        return f"/api/workspaces/{org['project'].workspace.slug}/{path}"

    @pytest.mark.django_db
    def test_the_requested_date_becomes_the_due_date_once_approved(self, org):
        case = open_case(org)
        new_date = timezone.localdate() + timedelta(days=10)
        assert "after today" in cases.submit(
            case, org["developer"], "Reason", "other", timezone.localdate().isoformat()
        )
        assert cases.submit(case, org["developer"], "Reason", "other", new_date.isoformat()) is None
        for approver in ("lead", "director"):
            assert cases.decide(DelayCase.objects.get(pk=case.pk), org[approver], "approve", "OK") is None
        issue = Issue.objects.get(pk=case.issue_id)
        assert issue.target_date == new_date
        assert approved_deadline(issue) == new_date
        change = WorkItemDeadline.objects.get(issue=issue, target_date=new_date)
        assert change.status == DeadlineChangeStatus.APPROVED and change.decided_by == org["director"]
        # set by the director: theirs (and above) to change
        assert change.level == 2

    @pytest.mark.django_db
    def test_a_rejected_case_leaves_the_due_date(self, org):
        case = open_case(org)
        before = Issue.objects.get(pk=case.issue_id).target_date
        cases.submit(case, org["developer"], "Reason", "other", (timezone.localdate() + timedelta(days=5)).isoformat())
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "reject", "No")
        assert Issue.objects.get(pk=case.issue_id).target_date == before

    @pytest.mark.django_db
    def test_an_assignee_asks_now_instead_of_waiting_for_the_daily_check(self, org):
        issue = late_item(org)
        path = f"projects/{org['project'].id}/issues/{issue.id}/deadline/"
        panel = client_for(org["developer"]).get(self.url(org, path)).data
        assert panel["is_overdue"] and panel["can_request"]
        assert client_for(org["outsider"]).post(self.url(org, f"{path}request/")).status_code in (400, 403)
        asked = client_for(org["developer"]).post(self.url(org, f"{path}request/"))
        assert asked.status_code == 201
        case = DelayCase.objects.get(pk=asked.data["case_id"])
        assert case.developer == org["developer"] and case.status == "awaiting_justification"
        # asking again opens the same case
        assert client_for(org["developer"]).post(self.url(org, f"{path}request/")).data["case_id"] == str(case.id)
        assert client_for(org["developer"]).get(self.url(org, path)).data["can_request"] is False

    @pytest.mark.django_db
    def test_with_nobody_assigned_its_creator_asks(self, org):
        issue = Issue.objects.create(
            name="Unassigned",
            project=org["project"],
            workspace=org["project"].workspace,
            state=org["state"],
            target_date=timezone.localdate() - timedelta(days=3),
        )
        Issue.objects.filter(pk=issue.pk).update(created_by=org["developer"])
        path = f"projects/{org['project'].id}/issues/{issue.id}/deadline/"
        assert client_for(org["developer"]).get(self.url(org, path)).data["can_request"] is True
        assert client_for(org["outsider"]).get(self.url(org, path)).data["can_request"] is False
        asked = client_for(org["developer"]).post(self.url(org, f"{path}request/"))
        assert asked.status_code == 201
        # anyone who may see it then gets the case from the overdue banner
        assert client_for(org["lead"]).get(self.url(org, path)).data["open_case_id"] == asked.data["case_id"]


@pytest.mark.contract
class TestCasesOfDeletedWork:
    def url(self, org, path):
        return f"/api/workspaces/{org['project'].workspace.slug}/{path}"

    def listed(self, org, user, tab):
        response = client_for(user).get(self.url(org, f"delay-cases/?tab={tab}"))
        return [row["id"] for row in response.data["cases"]]

    @pytest.mark.django_db
    def test_deleting_the_work_item_cancels_its_case_and_takes_it_out_of_approvals(self, org):
        case = open_case(org)
        assert str(case.id) in self.listed(org, org["admin"], "all")
        Issue.objects.get(pk=case.issue_id).delete()
        case.refresh_from_db()
        assert case.status == "cancelled"
        assert str(case.id) not in self.listed(org, org["admin"], "all")
        assert str(case.id) not in self.listed(org, org["developer"], "mine")

    @pytest.mark.django_db
    def test_deleting_or_archiving_the_project_cancels_its_cases(self, org):
        case = open_case(org)
        project = org["project"]
        project.archived_at = timezone.now()
        project.save()
        case.refresh_from_db()
        assert case.status == "cancelled"
        assert case.decisions.last().comment == "The project was archived"
        assert str(case.id) not in self.listed(org, org["admin"], "all")

    @pytest.mark.django_db
    def test_work_deleted_without_signals_is_hidden_at_once_and_cancelled_by_the_daily_check(self, org):
        case = open_case(org)
        # a bulk delete saves no model, so no signal: the lists leave it out anyway
        Issue.objects.filter(pk=case.issue_id).update(deleted_at=timezone.now())
        assert str(case.id) not in self.listed(org, org["admin"], "all")
        check_workspace(org["setting"])
        case.refresh_from_db()
        assert case.status == "cancelled"


@pytest.mark.contract
class TestCaseListByProject:
    @pytest.mark.django_db
    def test_every_tab_filters_by_project(self, org):
        case = open_case(org)
        other = Project.objects.create(name="Other", identifier="OTR", workspace=org["project"].workspace)
        base = f"/api/workspaces/{org['project'].workspace.slug}/delay-cases/"
        for user, tab in ((org["admin"], "all"), (org["developer"], "mine")):
            client = client_for(user)
            mine = client.get(base, {"tab": tab, "project_id": str(org["project"].id)}).data["cases"]
            assert [row["id"] for row in mine] == [str(case.id)]
            assert client.get(base, {"tab": tab, "project_id": str(other.id)}).data["cases"] == []

    @pytest.mark.django_db
    def test_filters_take_several_values_on_every_tab(self, org):
        from plane.db.models import DelayCase as Case

        first = open_case(org)
        second = open_case(org, name="Lead's own", assignee="lead")
        cases.submit(second, org["lead"], "Reason", "other", FUTURE)
        Case.objects.filter(pk=first.pk).update(step_due_at=timezone.now() - timedelta(days=1))
        base = f"/api/workspaces/{org['project'].workspace.slug}/delay-cases/"
        client = client_for(org["admin"])

        def ids(**query):
            return {row["id"] for row in client.get(base, {"tab": "all", **query}).data["cases"]}

        both = {str(first.id), str(second.id)}
        assert ids(developer_id=f"{org['developer'].id},{org['lead'].id}") == both
        assert ids(developer_id=str(org["lead"].id)) == {str(second.id)}
        assert ids(status="awaiting_justification") == {str(first.id)}
        assert ids(status="awaiting_justification,pending_director") == both
        assert ids(status="open") == both and ids(status="any") == both
        assert ids(time_limit="past") == {str(first.id)}
        assert ids(time_limit="within") == {str(second.id)}
        assert ids(project_id=f"{org['project'].id},{uuid4()}") == both
        assert client.get(base, {"tab": "all", "project_id": "nope"}).status_code == 400

    @pytest.mark.django_db
    def test_the_list_comes_a_page_at_a_time(self, org):
        for _ in range(3):
            open_case(org)
        base = f"/api/workspaces/{org['project'].workspace.slug}/delay-cases/"
        client = client_for(org["admin"])
        first = client.get(base, {"tab": "all", "status": "any", "per_page": 2}).data
        assert (first["total"], first["pages"], first["page"], len(first["cases"])) == (3, 2, 1, 2)
        second = client.get(base, {"tab": "all", "status": "any", "per_page": 2, "page": 2}).data
        assert len(second["cases"]) == 1
        # no case shows on two pages
        assert not {row["id"] for row in first["cases"]} & {row["id"] for row in second["cases"]}
        # a page past the end shows the last one, and nonsense falls back to the defaults
        assert client.get(base, {"tab": "all", "per_page": 2, "page": 9}).data["page"] == 2
        assert client.get(base, {"tab": "all", "per_page": "x", "page": "-1"}).data["per_page"] == 25


@pytest.mark.unit
class TestDaysOff:
    def test_working_days_skip_weekends_and_days_off(self):
        from datetime import datetime

        from plane.utils.deadlines.settings import add_working_days, is_working_day

        # Thursday 7 January 2027, a day off on Friday 8 and a range from Tuesday 12 to Wednesday 13
        days_off = [{"from": "2027-01-08", "to": "2027-01-08"}, {"from": "2027-01-12", "to": "2027-01-13"}]
        start = datetime(2027, 1, 7, 10, 0)
        assert add_working_days(start, 2) == datetime(2027, 1, 11, 10, 0)
        # Friday off, the weekend, then Monday 11, then Thursday 14 after the range
        assert add_working_days(start, 2, days_off) == datetime(2027, 1, 14, 10, 0)
        assert not is_working_day(start.date().replace(day=12), days_off)
        assert is_working_day(start.date().replace(day=11), days_off)
        # a broken entry is left out rather than breaking the count
        assert add_working_days(start, 1, [{"from": "later"}]) == datetime(2027, 1, 8, 10, 0)
