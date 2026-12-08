"""Hand-overs between teamspaces: states' teamspaces, hand-over, send-back, resume from hold and the assignee limit."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    DeadlineChangeStatus,
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueActivity,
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
    WorkStretch,
)
from plane.utils.deadlines import history
from plane.utils.deadlines.settings import add_working_days

TODAY = timezone.localdate()


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.deadline_task.send_deadline_email.delay"),
        mock.patch("plane.bgtasks.deadline_task.send_deadline_telegram.delay"),
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.bgtasks.issue_activities_task.issue_activity.delay"),
    ):
        yield


def person(workspace, prefix):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix.title()
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def org(workspace, create_user):
    """Dev and QA teamspaces; In progress is Dev's, QA is QA's; QA hands back."""
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    people = {key: person(workspace, key) for key in ("dev", "dev2", "qa", "qa_lead", "outsider")}
    for user in people.values():
        ProjectMember.objects.create(project=project, member=user, role=15)
    global_dev = GlobalTeam.objects.create(workspace=workspace, name="Dev", can_move_across_teams=True)
    global_qa = GlobalTeam.objects.create(workspace=workspace, name="QA", can_send_back=True)
    dev = ProjectTeam.objects.create(project=project, name="Dev", global_team=global_dev)
    qa = ProjectTeam.objects.create(project=project, name="QA", global_team=global_qa)
    qa.leads.set([people["qa_lead"]])
    for team, global_team, keys in ((dev, global_dev, ("dev", "dev2")), (qa, global_qa, ("qa", "qa_lead"))):
        for key in keys:
            ProjectTeamMember.objects.create(team=team, member=people[key], project=project, workspace=workspace)
            GlobalTeamMember.objects.create(team=global_team, member=people[key], workspace=workspace)
    states = {
        "todo": State.objects.create(name="Todo", project=project, group="unstarted", default=True),
        "progress": State.objects.create(name="In progress", project=project, group="started"),
        "qa": State.objects.create(name="On QA", project=project, group="started"),
        "done": State.objects.create(name="Done", project=project, group="completed"),
        "hold": State.objects.create(name="On hold", project=project, group="on_hold"),
        "backlog": State.objects.create(name="Backlog", project=project, group="backlog"),
    }
    states["progress"].teams.set([dev])
    states["qa"].teams.set([qa])
    setting = WorkspaceDeadlineSetting.objects.create(
        workspace=workspace, enabled=True, enabled_at=timezone.now() - timedelta(days=30)
    )
    return {
        "project": project,
        "dev_team": dev,
        "qa_team": qa,
        "setting": setting,
        "admin": create_user,
        **people,
        **{f"state_{key}": value for key, value in states.items()},
    }


def item(org, state="progress", assignee="dev", due_in=5):
    issue = Issue.objects.create(
        name="Pay bills",
        project=org["project"],
        workspace=org["project"].workspace,
        state=org[f"state_{state}"],
        target_date=TODAY + timedelta(days=due_in),
    )
    IssueAssignee.objects.create(
        issue=issue, assignee=org[assignee], project=org["project"], workspace=org["project"].workspace
    )
    return issue


def move(org, who, issue, state, **data):
    url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"
    return client_for(org[who]).patch(url, {"state_id": str(org[f"state_{state}"].id), **data}, format="json")


def assignees(issue):
    return set(IssueAssignee.objects.filter(issue=issue, deleted_at__isnull=True).values_list("assignee_id", flat=True))


@pytest.mark.contract
class TestHandOver:
    @pytest.mark.django_db
    def test_moving_to_another_teamspaces_state_asks_for_assignees_and_a_date(self, org):
        issue = item(org)
        refused = move(org, "dev", issue, "qa")
        assert refused.status_code == 400 and refused.data["code"] == "handoff_required"
        assert refused.data["kind"] == "handoff" and refused.data["needs_assignees"] is True
        assert set(refused.data["member_ids"]) == {str(org["qa"].id), str(org["qa_lead"].id)}
        issue.refresh_from_db()
        assert issue.state_id == org["state_progress"].id

    @pytest.mark.django_db
    def test_a_hand_over_starts_a_new_stretch_with_its_own_date(self, org):
        issue = item(org)
        due = (TODAY + timedelta(days=3)).isoformat()
        response = move(org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": due})
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.state_id == org["state_qa"].id and issue.target_date.isoformat() == due
        assert assignees(issue) == {org["qa"].id}
        stretch = WorkStretch.objects.get(issue=issue)
        assert stretch.kind == "handoff" and stretch.previous_on_time is True
        assert stretch.previous_assignee_ids == [str(org["dev"].id)]
        assert history.approved_deadline(issue).isoformat() == due

    @pytest.mark.django_db
    def test_assignees_must_come_from_the_new_states_teamspaces(self, org):
        issue = item(org)
        due = (TODAY + timedelta(days=3)).isoformat()
        refused = move(org, "dev", issue, "qa", assignee_ids=[str(org["dev"].id)], handoff={"due_date": due})
        assert refused.status_code == 400
        refused = move(org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={})
        assert refused.status_code == 400
        past = (TODAY - timedelta(days=1)).isoformat()
        refused = move(org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": past})
        assert refused.status_code == 400

    @pytest.mark.django_db
    def test_only_teamspaces_that_move_work_hand_it_over(self, org):
        issue = item(org, state="qa", assignee="qa")
        # QA's teamspace doesn't move work across; In progress isn't one it was with before
        refused = move(org, "qa", issue, "progress")
        assert refused.status_code == 403
        # admins may
        assert move(org, "admin", issue, "progress").data["code"] == "handoff_required"

    @pytest.mark.django_db
    def test_moves_within_a_teamspace_closing_hold_and_backlog_never_ask(self, org):
        issue = item(org, state="todo")
        assert move(org, "dev", issue, "progress").status_code in (200, 204)
        for state in ("hold", "backlog", "done"):
            issue = item(org)
            assert move(org, "dev", issue, state).status_code in (200, 204), state
        assert not WorkStretch.objects.exists()

    @pytest.mark.django_db
    def test_states_without_teamspaces_are_everyones(self, org):
        org["state_qa"].teams.clear()
        issue = item(org)
        assert move(org, "dev", issue, "qa").status_code in (200, 204)


@pytest.mark.contract
class TestSendBack:
    def handed_to_qa(self, org):
        issue = item(org)
        due = (TODAY + timedelta(days=2)).isoformat()
        assert (
            move(org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": due}).status_code
            in (200, 204)
        )
        issue.refresh_from_db()
        return issue

    @pytest.mark.django_db
    def test_sending_back_suggests_the_rework_time(self, org):
        issue = self.handed_to_qa(org)
        refused = move(org, "qa", issue, "progress")
        suggested = add_working_days(timezone.now(), 2).date()
        assert refused.data["kind"] == "send_back" and refused.data["suggested_due_date"] == suggested.isoformat()
        response = move(
            org,
            "qa",
            issue,
            "progress",
            assignee_ids=[str(org["dev"].id)],
            handoff={"due_date": suggested.isoformat(), "note": "Login fails"},
        )
        assert response.status_code in (200, 204), response.data
        stretch = WorkStretch.objects.filter(issue=issue).order_by("-created_at").first()
        assert stretch.kind == "send_back" and stretch.note == "Login fails"
        assert not WorkItemDeadline.objects.filter(issue=issue, status=DeadlineChangeStatus.PENDING).exists()

    @pytest.mark.django_db
    def test_a_later_rework_date_waits_for_approval(self, org):
        issue = self.handed_to_qa(org)
        suggested = add_working_days(timezone.now(), 2).date()
        later = suggested + timedelta(days=5)
        response = move(
            org, "qa", issue, "progress", assignee_ids=[str(org["dev"].id)], handoff={"due_date": later.isoformat()}
        )
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.target_date == suggested
        pending = WorkItemDeadline.objects.get(issue=issue, status=DeadlineChangeStatus.PENDING)
        assert pending.target_date == later and pending.kind == "rework"
        # an ordinary date change later doesn't drop the request
        history.record_deadline_change(issue.id, org["admin"].id, suggested, suggested + timedelta(days=1))
        pending.refresh_from_db()
        assert pending.status == DeadlineChangeStatus.PENDING
        # approving it makes it the due date
        assert history.decide_deadline_change(pending, org["admin"], True, "ok") is None
        issue.refresh_from_db()
        assert issue.target_date == later

    @pytest.mark.django_db
    def test_others_send_back_only_when_the_workspace_allows_and_always_with_approval(self, org):
        issue = self.handed_to_qa(org)
        IssueAssignee.objects.create(
            issue=issue, assignee=org["dev2"], project=org["project"], workspace=org["project"].workspace
        )
        # dev2 is in Dev, which can't send back
        assert move(org, "dev2", issue, "progress").status_code == 403
        org["setting"].others_can_send_back = True
        org["setting"].save()
        suggested = add_working_days(timezone.now(), 2).date()
        refused = move(org, "dev2", issue, "progress")
        assert refused.data["needs_approval"] is True
        response = move(
            org,
            "dev2",
            issue,
            "progress",
            assignee_ids=[str(org["dev"].id)],
            handoff={"due_date": suggested.isoformat()},
        )
        assert response.status_code in (200, 204), response.data
        assert WorkItemDeadline.objects.filter(issue=issue, status=DeadlineChangeStatus.PENDING).exists()

    @pytest.mark.django_db
    def test_the_qa_lead_may_adjust_the_date_on_the_first_day(self, org):
        issue = self.handed_to_qa(org)
        assert history.deadline_edit_denied(org["qa_lead"], issue) is None
        WorkStretch.objects.filter(issue=issue).update(created_at=timezone.now() - timedelta(days=2))
        WorkItemDeadline.objects.filter(issue=issue).update(level=2)
        assert history.deadline_edit_denied(org["qa_lead"], issue) is not None


@pytest.mark.contract
class TestResume:
    @pytest.mark.django_db
    def test_coming_off_hold_asks_for_a_date_moved_on_by_the_hold(self, org):
        issue = item(org, due_in=2)
        assert move(org, "dev", issue, "hold").status_code in (200, 204)
        IssueActivity.objects.create(
            issue=issue,
            project=org["project"],
            workspace=org["project"].workspace,
            field="state",
            old_identifier=org["state_progress"].id,
            new_identifier=org["state_hold"].id,
            verb="updated",
        )
        IssueActivity.objects.filter(issue=issue).update(created_at=timezone.now() - timedelta(days=4))
        refused = move(org, "dev", issue, "progress")
        assert refused.data["kind"] == "resume" and refused.data["needs_assignees"] is False
        assert refused.data["suggested_due_date"] == (TODAY + timedelta(days=6)).isoformat()
        response = move(org, "dev", issue, "progress", handoff={"due_date": refused.data["suggested_due_date"]})
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.target_date == TODAY + timedelta(days=6)
        assert WorkStretch.objects.get(issue=issue).previous_on_time is None


@pytest.mark.contract
class TestAssigneeLimit:
    @pytest.mark.django_db
    def test_only_the_states_people_can_be_added(self, org):
        issue = item(org)
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"
        refused = client_for(org["dev"]).patch(
            url, {"assignee_ids": [str(org["dev"].id), str(org["qa"].id)]}, format="json"
        )
        assert refused.status_code == 400 and refused.data["code"] == "assignee_outside_state"
        ok = client_for(org["dev"]).patch(
            url, {"assignee_ids": [str(org["dev"].id), str(org["dev2"].id)]}, format="json"
        )
        assert ok.status_code in (200, 204)

    @pytest.mark.django_db
    def test_people_who_left_the_teamspace_stay(self, org):
        issue = item(org)
        ProjectTeamMember.objects.filter(member=org["dev"]).delete()
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"
        ok = client_for(org["dev2"]).patch(
            url, {"assignee_ids": [str(org["dev"].id), str(org["dev2"].id)]}, format="json"
        )
        assert ok.status_code in (200, 204)


@pytest.mark.contract
class TestSettings:
    @pytest.mark.django_db
    def test_states_carry_their_teamspaces(self, org):
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/states/"
        listed = {str(row["id"]): row for row in client_for(org["admin"]).get(url).data}
        assert listed[str(org["state_qa"].id)]["team_ids"] == [str(org["qa_team"].id)]
        response = client_for(org["admin"]).patch(
            f"{url}{org['state_progress'].id}/",
            {"team_ids": [str(org["dev_team"].id), str(org["qa_team"].id)]},
            format="json",
        )
        assert response.status_code in (200, 204)
        assert set(response.data["team_ids"]) == {str(org["dev_team"].id), str(org["qa_team"].id)}

    @pytest.mark.django_db
    def test_the_rework_time_is_a_workspace_setting(self, org):
        url = f"/api/workspaces/{org['project'].workspace.slug}/deadline-settings/"
        response = client_for(org["admin"]).patch(url, {"rework_days": 3, "others_can_send_back": True}, format="json")
        assert response.status_code in (200, 204), response.data
        assert response.data["rework_days"] == 3 and response.data["others_can_send_back"] is True
        assert client_for(org["admin"]).patch(url, {"rework_days": 0}, format="json").status_code == 400
