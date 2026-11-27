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
)
from plane.utils.deadlines import cases
from plane.utils.deadlines.detection import check_workspace
from plane.utils.deadlines.history import approved_deadline, record_deadline_change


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


def open_case(org, **kwargs):
    issue = late_item(org, **kwargs)
    check_workspace(org["setting"])
    return DelayCase.objects.get(issue=issue)


@pytest.mark.contract
class TestApprovedDeadline:
    @pytest.mark.django_db
    def test_an_approvers_change_is_approved_and_anyone_elses_waits(self, org):
        issue = late_item(org, days_late=-5)
        original = issue.target_date
        record_deadline_change(issue.id, org["lead"].id, original, original + timedelta(days=3))
        assert approved_deadline(issue) == original + timedelta(days=3)

        record_deadline_change(
            issue.id, org["developer"].id, original + timedelta(days=3), original + timedelta(days=10)
        )
        change = WorkItemDeadline.objects.filter(issue=issue).order_by("-created_at").first()
        assert change.status == DeadlineChangeStatus.PENDING
        # missed deadlines are measured against the last approved date
        assert approved_deadline(issue) == original + timedelta(days=3)

    @pytest.mark.django_db
    def test_with_approvals_off_every_change_counts(self, org):
        org["setting"].enabled = False
        org["setting"].save()
        issue = late_item(org, days_late=-5)
        record_deadline_change(issue.id, org["developer"].id, issue.target_date, issue.target_date + timedelta(days=9))
        assert WorkItemDeadline.objects.get(issue=issue).status == DeadlineChangeStatus.APPROVED

    @pytest.mark.django_db
    def test_a_newer_change_replaces_an_undecided_one(self, org):
        issue = late_item(org, days_late=-5)
        base = issue.target_date
        record_deadline_change(issue.id, org["developer"].id, base, base + timedelta(days=1))
        record_deadline_change(issue.id, org["developer"].id, base + timedelta(days=1), base + timedelta(days=2))
        statuses = list(
            WorkItemDeadline.objects.filter(issue=issue).order_by("created_at").values_list("status", flat=True)
        )
        assert statuses == [DeadlineChangeStatus.SUPERSEDED, DeadlineChangeStatus.PENDING]
        assert approved_deadline(issue) == base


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
    def test_nothing_opens_when_switched_off_or_before_it_was_switched_on(self, org):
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
    def test_grace_days(self, org):
        org["setting"].grace_days = 5
        org["setting"].save()
        late_item(org, days_late=3)
        check_workspace(org["setting"])
        assert not DelayCase.objects.exists()


@pytest.mark.contract
class TestApprovalChain:
    @pytest.mark.django_db
    def test_developer_then_lead_director_and_cto(self, org):
        case = open_case(org)
        assert cases.submit(case, org["developer"], "The API was down", "third_party") is None
        case.refresh_from_db()
        assert case.status == "pending_lead" and case.current_approver_ids == [str(org["lead"].id)]
        assert cases.decide(case, org["lead"], "approve", "Fine") is None
        case.refresh_from_db()
        assert case.status == "pending_director"
        assert cases.decide(case, org["director"], "approve", "OK") is None
        case.refresh_from_db()
        assert case.status == "pending_cto"
        assert cases.decide(case, org["cto"], "approve", "Approved") is None
        case.refresh_from_db()
        assert case.status == "approved" and case.closed_at is not None
        steps = list(DelayDecision.objects.filter(case=case).order_by("created_at").values_list("step", "decision"))
        assert steps == [
            ("system", "opened"),
            ("developer", "submitted"),
            ("team_lead", "approved"),
            ("director", "approved"),
            ("cto", "approved"),
        ]

    @pytest.mark.django_db
    def test_only_the_current_step_decides_and_nobody_their_own(self, org):
        case = open_case(org)
        assert "isn't waiting for an approval" in cases.decide(case, org["lead"], "approve", "Early")
        assert "Only the developer" in cases.submit(case, org["lead"], "x", "other")
        cases.submit(case, org["developer"], "Reason", "other")
        case.refresh_from_db()
        assert "can't decide" in cases.decide(case, org["cto"], "approve", "Skipping ahead")
        assert "can't decide" in cases.decide(case, org["outsider"], "approve", "Me too")
        assert "comment is required" in cases.decide(case, org["lead"], "approve", " ")
        # a workspace admin can act at any step
        assert cases.decide(case, org["admin"], "approve", "Admin approves") is None

    @pytest.mark.django_db
    def test_a_missing_lead_is_skipped(self, org):
        org["team"].leads.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other")
        case.refresh_from_db()
        assert case.status == "pending_director"
        assert DelayDecision.objects.filter(case=case, step="team_lead", decision="skipped").exists()

    @pytest.mark.django_db
    def test_nobody_in_the_chain_goes_to_admins(self, org):
        org["team"].leads.clear()
        org["team"].directors.clear()
        org["project"].ctos.clear()
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other")
        case.refresh_from_db()
        assert case.status == "pending_admin" and str(org["admin"].id) in case.current_approver_ids
        assert cases.decide(case, org["admin"], "approve", "OK") is None
        case.refresh_from_db()
        assert case.status == "approved"

    @pytest.mark.django_db
    def test_one_person_in_two_roles_approves_both_at_once(self, org):
        org["team"].directors.set([org["lead"]])
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other")
        cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "approve", "Fine")
        case.refresh_from_db()
        assert case.status == "pending_cto"
        assert DelayDecision.objects.filter(case=case, actor=org["lead"], decision="approved").count() == 2

    @pytest.mark.django_db
    def test_a_lead_who_is_late_goes_straight_to_the_director(self, org):
        case = open_case(org, assignee="lead")
        cases.submit(case, org["lead"], "Reason", "other")
        case.refresh_from_db()
        assert case.status == "pending_director"

    @pytest.mark.django_db
    def test_return_sends_it_back_at_most_twice(self, org):
        case = open_case(org)
        for round_ in range(2):
            cases.submit(DelayCase.objects.get(pk=case.pk), org["developer"], f"Try {round_}", "other")
            assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "return", "More detail") is None
        case.refresh_from_db()
        assert case.status == "awaiting_justification" and case.return_count == 2
        cases.submit(case, org["developer"], "Final", "other")
        assert "approve or reject" in cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "return", "Again")
        # every version of the justification stays in the history
        assert list(
            DelayDecision.objects.filter(case=case, decision="submitted")
            .order_by("created_at")
            .values_list("justification", flat=True)
        ) == ["Try 0", "Try 1", "Final"]

    @pytest.mark.django_db
    def test_reject_is_final(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other")
        assert cases.decide(DelayCase.objects.get(pk=case.pk), org["lead"], "reject", "Not acceptable") is None
        case.refresh_from_db()
        assert case.status == "rejected" and not case.is_open
        assert "isn't waiting" in cases.decide(case, org["director"], "approve", "Late")


@pytest.mark.contract
class TestUpkeep:
    @pytest.mark.django_db
    def test_a_late_step_escalates_once_and_the_next_level_may_decide(self, org):
        case = open_case(org)
        cases.submit(case, org["developer"], "Reason", "other")
        DelayCase.objects.filter(pk=case.pk).update(step_due_at=timezone.now() - timedelta(hours=1))
        assert check_workspace(org["setting"])["escalated"] == 1
        assert check_workspace(org["setting"])["escalated"] == 0
        case.refresh_from_db()
        assert str(org["director"].id) in case.current_approver_ids
        assert cases.decide(case, org["director"], "approve", "Taking it over") is None
        case.refresh_from_db()
        assert case.status == "pending_cto"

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
    def test_the_whole_flow_through_the_api(self, org):
        case = open_case(org)
        developer, lead = client_for(org["developer"]), client_for(org["lead"])

        summary = developer.get(self.url(org, "approvals/summary/")).data
        assert summary["show"] and summary["to_justify"] == 1
        mine = developer.get(self.url(org, "delay-cases/?tab=mine")).data["cases"]
        assert mine[0]["can_submit"] is True
        submitted = developer.post(
            self.url(org, f"delay-cases/{case.id}/submit/"),
            {"justification": "Waiting on the bank", "category": "third_party"},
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

        assert (
            client_for(org["developer"])
            .patch(self.url(org, "deadline-settings/"), {"enabled": False}, format="json")
            .status_code
            == 403
        )
        saved = admin.patch(self.url(org, "deadline-settings/"), {"grace_days": 2, "step_days": 3}, format="json")
        assert saved.status_code == 200 and saved.data["grace_days"] == 2
        assert admin.patch(self.url(org, "deadline-settings/"), {"grace_days": -1}, format="json").status_code == 400

        metrics = admin.get(self.url(org, "deadline-metrics/")).data
        assert metrics["metrics"]["cases_by_step"] == {"awaiting_justification": 1}
        assert metrics["organization"]["levels"] == 4
        export = admin.get(self.url(org, "delay-cases/export/"))
        assert export.status_code == 200 and b"Build the wallet" in export.content
        workbook = admin.get(self.url(org, "delay-cases/export/?file=xlsx"))
        assert workbook.status_code == 200 and workbook["Content-Type"].startswith("application/vnd.openxmlformats")
        from io import BytesIO

        from openpyxl import load_workbook

        sheets = load_workbook(BytesIO(workbook.content))
        assert sheets.sheetnames == ["Cases", "History"]
        assert sheets["Cases"]["B2"].value == "Build the wallet"

    @pytest.mark.django_db
    def test_due_date_changes_wait_for_an_approver(self, org):
        issue = late_item(org, days_late=-5)
        record_deadline_change(issue.id, org["developer"].id, issue.target_date, issue.target_date + timedelta(days=7))
        change = WorkItemDeadline.objects.get(issue=issue)
        lead = client_for(org["lead"])
        listed = lead.get(self.url(org, "deadline-changes/")).data["changes"]
        assert [row["id"] for row in listed] == [str(change.id)]
        assert (
            client_for(org["developer"])
            .post(
                self.url(org, f"deadline-changes/{change.id}/decide/"),
                {"decision": "approve", "comment": "me"},
                format="json",
            )
            .status_code
            == 400
        )
        approved = lead.post(
            self.url(org, f"deadline-changes/{change.id}/decide/"),
            {"decision": "approve", "comment": "OK"},
            format="json",
        )
        assert approved.status_code == 200 and approved.data["status"] == "approved"
        assert approved_deadline(issue) == issue.target_date + timedelta(days=7)

    @pytest.mark.django_db
    def test_nothing_shows_while_switched_off(self, org):
        org["setting"].enabled = False
        org["setting"].save()
        summary = client_for(org["lead"]).get(self.url(org, "approvals/summary/")).data
        assert summary["show"] is False and summary["badge"] == 0
        # workspace admins still see it, to switch it on
        assert client_for(org["admin"]).get(self.url(org, "approvals/summary/")).data["show"] is True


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
        for approver in ("lead", "director", "cto"):
            assert cases.decide(DelayCase.objects.get(pk=case.pk), org[approver], "approve", "OK") is None
        issue = Issue.objects.get(pk=case.issue_id)
        assert issue.target_date == new_date
        assert approved_deadline(issue) == new_date
        change = WorkItemDeadline.objects.get(issue=issue, target_date=new_date)
        assert change.status == DeadlineChangeStatus.APPROVED and change.decided_by == org["cto"]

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
