"""Hand-overs between teamspaces: states' teamspaces, hand-over, send-back, resume from hold and the assignee limit."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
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
    def test_an_admin_handing_over_late_work_closes_its_delay_case(self, org):
        from plane.db.models import DelayCase
        from plane.utils.deadlines.detection import check_workspace

        # Dev missed the date and its case is open: the state is locked below director
        issue = item(org, due_in=-3)
        check_workspace(org["setting"])
        case = DelayCase.objects.get(issue=issue)
        assert case.is_open
        due = (TODAY + timedelta(days=3)).isoformat()
        response = move(org, "admin", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": due})
        assert response.status_code in (200, 204), response.data
        # the new due date is the admin's: the case has nothing left to decide
        case.refresh_from_db()
        assert case.status == "approved" and case.requested_date.isoformat() == due
        # so QA, on time with its own date, moves and completes the work item
        response = move(org, "qa", issue, "done")
        assert response.status_code in (200, 204), response.data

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
    def test_a_move_only_teamspace_can_still_hand_work_over(self, org):
        # Dev may only move work items (state and assignees), not edit them: the hand-over is part of the move
        GlobalTeam.objects.filter(name="Dev").update(can_create_work_items=False, can_move_work_items=True)
        issue = item(org)
        due = (TODAY + timedelta(days=3)).isoformat()
        response = move(org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": due})
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.state_id == org["state_qa"].id and issue.target_date.isoformat() == due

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
    def test_a_state_picked_in_the_window_that_needs_no_hand_over_is_an_ordinary_move(self, org):
        issue = item(org, state="todo")
        due = (TODAY + timedelta(days=4)).isoformat()
        response = move(org, "dev", issue, "progress", handoff={"due_date": due})
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.state_id == org["state_progress"].id and issue.target_date.isoformat() == due
        assert not WorkStretch.objects.filter(issue=issue).exists()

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
        assert move(
            org, "dev", issue, "qa", assignee_ids=[str(org["qa"].id)], handoff={"due_date": due}
        ).status_code in (200, 204)
        issue.refresh_from_db()
        return issue

    @pytest.mark.django_db
    def test_sending_back_clears_the_dates_and_tells_the_lead(self, org, django_capture_on_commit_callbacks):
        org["dev_team"].leads.set([org["dev2"]])
        issue = self.handed_to_qa(org)
        refused = move(org, "qa", issue, "progress")
        assert refused.data["kind"] == "send_back" and refused.data["needs_dates"] is False
        with mock.patch("plane.utils.deadlines.notify.send") as send:
            with django_capture_on_commit_callbacks(execute=True):
                response = move(
                    org, "qa", issue, "progress", assignee_ids=[str(org["dev"].id)], handoff={"note": "Login fails"}
                )
        assert response.status_code in (200, 204), response.data
        issue.refresh_from_db()
        assert issue.target_date is None and issue.start_date is None
        stretch = WorkStretch.objects.filter(issue=issue).order_by("-created_at").first()
        assert stretch.kind == "send_back" and stretch.note == "Login fails" and stretch.due_date is None
        to_lead, to_developer = (call.args for call in send.call_args_list)
        assert to_lead[1] == {str(org["dev2"].id)} and "set its start and due date" in to_lead[2]
        assert to_developer[1] == {str(org["dev"].id)} and "team lead sets its dates" in to_developer[2]

    @pytest.mark.django_db
    def test_only_the_team_lead_sets_the_dates_before_it_moves_on(self, org):
        org["dev_team"].leads.set([org["dev2"]])
        # Dev may only move work items: the lead still sets the dates of work sent back
        GlobalTeam.objects.filter(name="Dev").update(can_create_work_items=False, can_move_work_items=True)
        issue = self.handed_to_qa(org)
        move(org, "qa", issue, "progress", assignee_ids=[str(org["dev"].id)], handoff={})
        # can't move on without dates
        refused = move(org, "dev", issue, "todo")
        assert refused.status_code == 400 and refused.data["code"] == "dates_needed"
        url = f"/api/workspaces/{org['project'].workspace.slug}/projects/{org['project'].id}/issues/{issue.id}/"
        dates = {"start_date": TODAY.isoformat(), "target_date": (TODAY + timedelta(days=3)).isoformat()}
        # the developer can't set them; their lead can
        assert client_for(org["dev"]).patch(url, dates, format="json").status_code == 403
        ok = client_for(org["dev2"]).patch(url, dates, format="json")
        assert ok.status_code in (200, 204), ok.data
        assert move(org, "dev", issue, "todo").status_code in (200, 204)

    @pytest.mark.django_db
    def test_others_send_back_only_when_the_workspace_allows(self, org):
        issue = self.handed_to_qa(org)
        IssueAssignee.objects.create(
            issue=issue, assignee=org["dev2"], project=org["project"], workspace=org["project"].workspace
        )
        # dev2 is in Dev, which can't send back
        assert move(org, "dev2", issue, "progress").status_code == 403
        org["setting"].others_can_send_back = True
        org["setting"].save()
        response = move(org, "dev2", issue, "progress", assignee_ids=[str(org["dev"].id)], handoff={})
        assert response.status_code in (200, 204), response.data

    @pytest.mark.django_db
    def test_the_window_suggests_who_had_it_before_else_the_lead(self, org):
        issue = item(org)
        # handing over to QA: nobody in QA had it, so QA's lead
        assert move(org, "dev", issue, "qa").data["suggested_assignee_ids"] == [str(org["qa_lead"].id)]
        issue = self.handed_to_qa(org)
        # sending back: the developer who had it
        assert move(org, "qa", issue, "progress").data["suggested_assignee_ids"] == [str(org["dev"].id)]

    @pytest.mark.django_db
    def test_the_send_back_button_shows_for_those_who_may_send_back(self, org):
        from plane.utils.deadlines.handoff import send_back_target

        issue = self.handed_to_qa(org)
        issue = Issue.objects.select_related("state").get(pk=issue.pk)
        assert send_back_target(org["qa"], issue) == {"id": str(org["state_progress"].id), "name": "In progress"}
        # Dev's teamspace doesn't send work back (and the workspace doesn't let others)
        assert send_back_target(org["dev2"], issue) is None
        assert send_back_target(org["qa"], item(org)) is None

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
