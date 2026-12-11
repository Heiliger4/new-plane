"""The evening report of the day's missed deadlines: one notification per person, on every channel, once a day."""

from datetime import datetime, timedelta
from unittest import mock
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    DeadlineReportRecipient,
    GlobalTeam,
    GlobalTeamMember,
    Issue,
    IssueAssignee,
    Notification,
    Project,
    ProjectMember,
    ProjectTeam,
    ProjectTeamMember,
    State,
    User,
    WorkspaceMember,
    WorkspaceNotificationSetting,
)
from plane.utils.deadlines.daily_report import send_due_reports
from plane.utils.deadlines.settings import setting_for

ZONE = ZoneInfo("Africa/Addis_Ababa")
TODAY = timezone.now().astimezone(ZONE).date()


def at(hour, minute=30, day=TODAY):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZONE)


@pytest.fixture(autouse=True)
def channels():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.deadline_task.send_deadline_report_email.delay") as email,
        mock.patch("plane.bgtasks.deadline_task.send_deadline_report_telegram.delay") as telegram,
        mock.patch("plane.bgtasks.deadline_task.send_idle_people_email.delay") as idle_email,
        mock.patch("plane.bgtasks.deadline_task.send_idle_people_telegram.delay") as idle_telegram,
    ):
        yield {"email": email, "telegram": telegram, "idle_email": idle_email, "idle_telegram": idle_telegram}


def person(workspace, prefix):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.test", username=f"{prefix}_{uid}", first_name=prefix)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def org(workspace, create_user):
    workspace.timezone = "Africa/Addis_Ababa"
    workspace.save()
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    paused = Project.objects.create(name="Paused", identifier="PAU", workspace=workspace, status="on_hold")
    people = {key: person(workspace, key) for key in ("dev", "lead", "director", "cto", "outsider")}
    for user in people.values():
        ProjectMember.objects.create(project=project, member=user, role=15)
    team = ProjectTeam.objects.create(project=project, name="Backend")
    team.leads.set([people["lead"]])
    team.directors.set([people["director"]])
    for key in ("dev", "lead"):
        ProjectTeamMember.objects.create(team=team, member=people[key], project=project, workspace=workspace)
    project.ctos.set([people["cto"]])
    states = {
        group: State.objects.create(name=group.title(), project=project, group=group, default=group == "unstarted")
        for group in ("unstarted", "completed")
    }
    paused_state = State.objects.create(name="Todo", project=paused, group="unstarted", default=True)
    return {
        "workspace": workspace,
        "project": project,
        "paused": paused,
        "paused_state": paused_state,
        **states,
        **people,
    }


def item(org, name, due=TODAY, assignee="dev", state="unstarted", project=None, creator=None):
    project = project or org["project"]
    issue = Issue.objects.create(
        name=name,
        project=project,
        workspace=org["workspace"],
        state=org["paused_state"] if project == org["paused"] else org[state],
        target_date=due,
    )
    if creator:
        # saving sets the creator from the request; there is none here
        Issue.objects.filter(pk=issue.pk).update(created_by=creator)
        issue.refresh_from_db()
    if assignee:
        IssueAssignee.objects.create(issue=issue, assignee=org[assignee], project=project, workspace=org["workspace"])
    return issue


def reports(user):
    return Notification.objects.filter(receiver=user, entity_name="deadline_report")


@pytest.mark.contract
class TestDailyDeadlineReport:
    @pytest.mark.django_db
    def test_one_report_a_person_lists_todays_missed_work_items(self, org, channels):
        first = item(org, "Payment API")
        second = item(org, "Card limits")
        item(org, "Already done", state="completed")
        item(org, "Missed yesterday", due=TODAY - timedelta(days=1))
        item(org, "Due tomorrow", due=TODAY + timedelta(days=1))
        item(org, "In a project on hold", project=org["paused"])

        assert send_due_reports(now=at(18)) == {org["workspace"].slug: 4}

        mine = reports(org["dev"]).get()
        report = mine.data["deadline_report"]
        assert report["count"] == 2
        assert {row["id"] for row in report["items"]} == {str(first.id), str(second.id)}
        assert all(row["mine"] for row in report["items"])
        assert mine.title.startswith(f"Deadlines report · {TODAY:%d %b %Y}") and "2 missed today" in mine.title
        # their team lead, director and CTO hear about their people's work items
        for key in ("lead", "director", "cto"):
            rows = reports(org[key]).get().data["deadline_report"]["items"]
            assert len(rows) == 2 and not any(row["mine"] for row in rows)
            assert rows[0]["owners"] == ["dev"]
        assert not reports(org["outsider"]).exists()
        # one email and one Telegram message per person, not one per work item
        assert channels["email"].call_count == 4
        assert channels["telegram"].call_count == 4
        assert {call.args[0] for call in channels["email"].call_args_list} == {
            str(org[key].id) for key in ("dev", "lead", "director", "cto")
        }

    @pytest.mark.django_db
    def test_it_goes_out_once_a_day_from_six_in_the_evening(self, org, channels):
        item(org, "Payment API")
        assert send_due_reports(now=at(17, 59)) == {}
        assert not Notification.objects.filter(entity_name="deadline_report").exists()

        send_due_reports(now=at(18, 2))
        # the hourly runs after it don't send it again
        send_due_reports(now=at(19, 2))
        send_due_reports(now=at(23, 2))
        assert reports(org["dev"]).count() == 1
        assert channels["email"].call_count == 4

    @pytest.mark.django_db
    def test_a_worker_down_at_six_catches_up_later_that_evening(self, org):
        item(org, "Payment API")
        send_due_reports(now=at(21))
        assert reports(org["dev"]).count() == 1

    @pytest.mark.django_db
    def test_nothing_missed_today_sends_nothing(self, org, channels):
        # everyone has open work, so nobody is idle either
        for key in ("dev", "lead", "director", "cto", "outsider"):
            item(org, f"Due tomorrow for {key}", due=TODAY + timedelta(days=1), assignee=key)
        send_due_reports(now=at(18))
        assert not Notification.objects.filter(entity_name="deadline_report").exists()
        channels["email"].assert_not_called()

    @pytest.mark.django_db
    def test_an_unassigned_work_item_goes_to_its_creator(self, org):
        item(org, "Nobody's", assignee=None, creator=org["outsider"])
        send_due_reports(now=at(18))
        row = reports(org["outsider"]).get().data["deadline_report"]["items"][0]
        assert row["mine"] and row["name"] == "Nobody's"

    @pytest.mark.django_db
    def test_its_own_row_in_the_policy_turns_a_channel_off(self, org, channels):
        WorkspaceNotificationSetting.objects.create(
            workspace=org["workspace"],
            in_app={"deadline_report": True},
            email={"deadline_report": False, "deadline": True},
            telegram={"deadline_report": True},
        )
        item(org, "Payment API")
        send_due_reports(now=at(18))
        assert reports(org["dev"]).count() == 1
        channels["email"].assert_not_called()
        assert channels["telegram"].call_count == 4

    @pytest.mark.django_db
    def test_on_in_every_channel_by_default_even_when_missed_deadlines_email_is_off(self, org, channels):
        WorkspaceNotificationSetting.objects.create(workspace=org["workspace"], email={"deadline": False})
        item(org, "Payment API")
        send_due_reports(now=at(18))
        assert channels["email"].call_count == 4
        assert channels["telegram"].call_count == 4

    @pytest.mark.django_db
    def test_the_report_is_in_the_notification_list(self, org):
        item(org, "Payment API")
        send_due_reports(now=at(18))
        client = APIClient()
        client.force_authenticate(user=org["dev"])
        response = client.get(f"/api/workspaces/{org['workspace'].slug}/users/notifications/")
        assert response.status_code == 200
        listed = [row for row in response.data if row["entity_name"] == "deadline_report"]
        assert len(listed) == 1
        assert listed[0]["data"]["deadline_report"]["items"][0]["key"] == "WAL-1"


@pytest.mark.contract
class TestIdlePeople:
    @pytest.mark.django_db
    def test_team_leads_and_directors_hear_about_their_idle_people(self, org, channels):
        from plane.utils.deadlines.daily_report import send_due_idle_alerts

        # everyone busy but the developer, who has only finished work
        for key in ("lead", "director", "cto", "outsider"):
            item(org, f"Open for {key}", due=TODAY + timedelta(days=3), assignee=key)
        item(org, "Done already", due=TODAY + timedelta(days=3), state="completed")
        setting_for(org["workspace"].id)
        # not before the workspace's idle alert time (9:00 by default), and not in the evening report
        assert send_due_idle_alerts(now=at(8)) == {}
        send_due_reports(now=at(18, day=TODAY - timedelta(days=1)))
        assert not Notification.objects.filter(entity_name="idle_people").exists()
        send_due_idle_alerts(now=at(9))

        sent = {n.receiver_id: n for n in Notification.objects.filter(entity_name="idle_people")}
        assert set(sent) == {org["lead"].id, org["director"].id}
        alert = sent[org["lead"].id].data["idle_people"]
        assert alert["count"] == 1 and alert["people"][0]["member_id"] == str(org["dev"].id)
        assert f"/profile/{org['dev'].id}/" in alert["people"][0]["url"]
        assert channels["idle_email"].call_count == 2 and channels["idle_telegram"].call_count == 2
        assert channels["idle_email"].call_args.args[2][0]["member_id"] == str(org["dev"].id)

    @pytest.mark.django_db
    def test_only_people_who_became_idle_since_the_last_alert(self, org):
        from plane.utils.deadlines.daily_report import send_due_idle_alerts

        for key in ("lead", "director", "cto", "outsider"):
            item(org, f"Open for {key}", due=TODAY + timedelta(days=3), assignee=key)
        setting_for(org["workspace"].id)
        send_due_idle_alerts(now=at(9, day=TODAY - timedelta(days=1)))
        assert Notification.objects.filter(entity_name="idle_people").count() == 2
        # once a day, and the developer, still idle, isn't listed again
        send_due_idle_alerts(now=at(10, day=TODAY - timedelta(days=1)))
        send_due_idle_alerts(now=at(9))
        assert Notification.objects.filter(entity_name="idle_people").count() == 2
        # the lead runs out of work: only they are new (their director hears about them)
        Issue.objects.filter(name="Open for lead").delete()
        send_due_idle_alerts(now=at(9, day=TODAY + timedelta(days=1)))
        latest = Notification.objects.filter(entity_name="idle_people").order_by("-created_at").first()
        assert latest.receiver_id == org["director"].id
        assert [p["member_id"] for p in latest.data["idle_people"]["people"]] == [str(org["lead"].id)]

    @pytest.mark.django_db
    def test_its_own_row_in_the_policy_turns_a_channel_off(self, org, channels):
        from plane.utils.deadlines.daily_report import send_due_idle_alerts

        WorkspaceNotificationSetting.objects.create(
            workspace=org["workspace"], email={"idle_people": False}, telegram={"idle_people": False}
        )
        for key in ("lead", "director", "cto", "outsider"):
            item(org, f"Open for {key}", due=TODAY + timedelta(days=3), assignee=key)
        setting_for(org["workspace"].id)
        send_due_idle_alerts(now=at(9))
        assert Notification.objects.filter(entity_name="idle_people").count() == 2
        channels["idle_email"].assert_not_called()
        channels["idle_telegram"].assert_not_called()

    @pytest.mark.django_db
    def test_only_their_own_teamspace_hears_about_them(self, org):
        from plane.utils.deadlines.daily_report import idle_recipients
        from plane.utils.permissions.access import ensure_roles

        # a teamspace without a director in a project without a CTO: the workspace's Directors aren't told
        ProjectTeam.objects.get(project=org["project"]).directors.clear()
        org["project"].ctos.clear()
        director_role = next(role for role in ensure_roles(org["workspace"].id) if role.key == "director")
        workspace_director = person(org["workspace"], "wsdirector")
        WorkspaceMember.objects.filter(workspace=org["workspace"], member=workspace_director).update(
            role=20, custom_role=director_role
        )
        for key in ("lead", "director", "cto", "outsider"):
            item(org, f"Open for {key}", due=TODAY + timedelta(days=3), assignee=key)
        assert set(idle_recipients(org["workspace"])) == {str(org["lead"].id)}

    @pytest.mark.django_db
    def test_anyone_with_open_work_is_not_idle(self, org, channels):
        from plane.utils.deadlines.daily_report import idle_people

        for key in ("dev", "lead", "director", "cto"):
            item(org, f"Open for {key}", due=TODAY + timedelta(days=3), assignee=key)
        assert set(idle_people(org["workspace"])) == {str(org["outsider"].id)}


@pytest.mark.contract
class TestReportMessages:
    ITEMS = [
        {"key": "WAL-1", "name": "Payment <API>", "owners": [], "mine": True, "url": "https://x.test/a"},
        {"key": "WAL-2", "name": "Card limits", "owners": ["Hana"], "mine": False, "url": "https://x.test/b"},
    ]

    @pytest.mark.django_db
    def test_the_email_lists_every_work_item_in_one_message(self, create_user):
        from plane.bgtasks.deadline_task import send_deadline_report_email

        config = ("smtp.test", "u", "p", "587", "1", "0", "Eaglelion <no-reply@example.test>")
        with (
            mock.patch("plane.bgtasks.deadline_task.get_email_configuration", return_value=config),
            mock.patch("plane.bgtasks.deadline_task.get_connection"),
            mock.patch("plane.bgtasks.deadline_task.EmailMultiAlternatives") as message,
        ):
            result = send_deadline_report_email.apply(
                args=[str(create_user.id), "Daily report: 3 work items", self.ITEMS, 3, "https://x.test"]
            ).get()
        assert result == "sent"
        body = message.call_args.kwargs["body"]
        assert "WAL-1 Payment <API> (yours)" in body and "WAL-2 Card limits (Hana)" in body
        assert "and 1 more" in body
        html_body = message.return_value.attach_alternative.call_args.args[0]
        assert "Payment &lt;API&gt;" in html_body

    @pytest.mark.django_db
    def test_telegram_gets_one_message(self, create_user):
        from plane.bgtasks.deadline_task import send_deadline_report_telegram

        with (
            mock.patch("plane.bgtasks.deadline_task.connected_chat_id", return_value=42),
            mock.patch("plane.bgtasks.deadline_task.send_message") as send,
        ):
            result = send_deadline_report_telegram.apply(
                args=[str(create_user.id), "Daily report: 2 work items", self.ITEMS, 2, "https://x.test/n"]
            ).get()
        assert result == "sent"
        send.assert_called_once()
        text = send.call_args.args[1]
        assert "WAL-1" in text and "WAL-2" in text and "Payment &lt;API&gt;" in text


@pytest.mark.contract
class TestOverdueInTheReport:
    @pytest.mark.django_db
    def test_overdue_work_items_are_listed_with_their_team_lead(self, org, channels):
        late = item(org, "Ledger export", due=TODAY - timedelta(days=3))
        item(org, "Done late", due=TODAY - timedelta(days=5), state="completed")
        today = item(org, "Payment API")

        assert send_due_reports(now=at(18)) == {org["workspace"].slug: 4}

        mine = reports(org["dev"]).get()
        report = mine.data["deadline_report"]
        assert [row["id"] for row in report["items"]] == [str(today.id)]
        assert report["overdue_count"] == 1
        row = report["overdue"][0]
        assert row["id"] == str(late.id) and row["days_late"] == 3 and row["mine"]
        assert row["team_leads"] == ["lead"]
        assert report["items"][0]["team_leads"] == ["lead"]
        assert "1 missed today" in mine.title and "1 overdue" in mine.title
        # the lead hears about it too, without being named as their own lead
        lead_row = reports(org["lead"]).get().data["deadline_report"]["overdue"][0]
        assert lead_row["owners"] == ["dev"] and not lead_row["mine"]
        # email and Telegram carry the overdue list
        email = channels["email"].call_args_list[0].kwargs
        assert email["overdue_count"] == 1 and email["overdue"][0]["key"] == row["key"]

    @pytest.mark.django_db
    def test_an_overdue_item_alone_sends_the_report(self, org):
        item(org, "Ledger export", due=TODAY - timedelta(days=1))
        assert send_due_reports(now=at(18)) == {org["workspace"].slug: 4}
        assert reports(org["dev"]).get().title == f"Deadlines report · {TODAY:%d %b %Y} · 1 overdue"

    def test_overdue_rows_in_the_email_name_the_lead_and_days(self):
        from plane.bgtasks.deadline_task import _report_lines

        rows, more = _report_lines(
            [{"key": "WAL-9", "name": "Export", "owners": ["Hana"], "team_leads": ["Abel"], "days_late": 2}], 1
        )
        assert rows[0][2] == "Hana · lead Abel · 2 days late" and more == 0


def teamspace(org, name, members, daily_report=False):
    team = GlobalTeam.objects.create(workspace=org["workspace"], name=name, daily_report=daily_report)
    for key in members:
        GlobalTeamMember.objects.create(workspace=org["workspace"], team=team, member=org[key])
    return team


def keys(user):
    return [row["name"] for row in reports(user).get().data["deadline_report"]["items"]]


@pytest.mark.contract
class TestReportRecipientsAdminsChoose:
    @pytest.mark.django_db
    def test_a_teamspace_with_the_report_on_sends_its_peoples_work_items_to_everyone_in_it(self, org):
        backend = teamspace(org, "Backend", ["dev", "outsider"], daily_report=True)
        teamspace(org, "Design", ["lead"])
        item(org, "Payment API")
        item(org, "Someone else's", assignee=None, creator=org["cto"])
        send_due_reports(now=at(18))
        # the outsider leads nobody, but is in Backend, whose developer missed one
        assert keys(org["outsider"]) == ["Payment API"]
        assert not reports(org["outsider"]).get().data["deadline_report"]["items"][0]["mine"]
        # switched off: the outsider hears nothing
        Notification.objects.all().delete()
        backend.daily_report = False
        backend.save()
        from plane.db.models import WorkspaceDeadlineSetting

        WorkspaceDeadlineSetting.objects.update(report_sent_on=None)
        send_due_reports(now=at(18))
        assert not reports(org["outsider"]).exists()

    @pytest.mark.django_db
    def test_a_person_can_get_chosen_teamspaces_or_every_one(self, org, channels):
        backend = teamspace(org, "Backend", ["dev"])
        item(org, "Payment API")
        item(org, "Nobody's team", assignee=None, creator=org["cto"])
        chosen = DeadlineReportRecipient.objects.create(workspace=org["workspace"], member=org["outsider"])
        chosen.teamspaces.set([backend])
        everything = person(org["workspace"], "ceo")
        DeadlineReportRecipient.objects.create(workspace=org["workspace"], member=everything, all_teamspaces=True)
        send_due_reports(now=at(18))
        assert keys(org["outsider"]) == ["Payment API"]
        assert sorted(keys(everything)) == ["Nobody's team", "Payment API"]
        # still one email each
        receivers = [call.args[0] for call in channels["email"].call_args_list]
        assert receivers.count(str(everything.id)) == 1

    @pytest.mark.django_db
    def test_their_own_report_can_be_turned_off(self, org):
        item(org, "Payment API")
        DeadlineReportRecipient.objects.create(workspace=org["workspace"], member=org["lead"], own=False)
        send_due_reports(now=at(18))
        assert not reports(org["lead"]).exists()
        assert reports(org["dev"]).exists()

    @pytest.mark.django_db
    def test_a_work_item_listed_twice_for_someone_appears_once(self, org):
        teamspace(org, "Backend", ["dev", "lead"], daily_report=True)
        item(org, "Payment API")
        send_due_reports(now=at(18))
        # the lead gets it as the dev's lead and as a Backend member: one row
        assert keys(org["lead"]) == ["Payment API"]


@pytest.mark.contract
class TestDailyReportSettingsApi:
    @pytest.mark.django_db
    def test_admins_set_a_persons_daily_report_and_a_teamspaces_switch(self, session_client, org):
        backend = teamspace(org, "Backend", ["dev"])
        url = f"/api/workspaces/{org['workspace'].slug}/notification-settings/"
        data = session_client.get(url).data
        row = next(member for member in data["members"] if member["id"] == str(org["outsider"].id))
        assert row["daily_report"] == {"own": True, "all_teamspaces": False, "teamspace_ids": []}
        assert {"id": str(backend.id), "name": "Backend"} in data["teamspaces"]

        response = session_client.patch(
            url,
            {"daily_report": {"member_id": str(org["outsider"].id), "own": False, "teamspace_ids": [str(backend.id)]}},
            format="json",
        )
        assert response.status_code == 200
        row = next(member for member in response.data["members"] if member["id"] == str(org["outsider"].id))
        assert row["daily_report"] == {"own": False, "all_teamspaces": False, "teamspace_ids": [str(backend.id)]}

        # back to the usual: no row kept
        session_client.patch(
            url,
            {"daily_report": {"member_id": str(org["outsider"].id), "own": True, "teamspace_ids": []}},
            format="json",
        )
        assert not DeadlineReportRecipient.objects.filter(member=org["outsider"]).exists()

        bad = session_client.patch(
            url,
            {"daily_report": {"member_id": str(org["outsider"].id), "teamspace_ids": [str(uuid4())]}},
            format="json",
        )
        assert bad.status_code == 400

        teams_url = f"/api/workspaces/{org['workspace'].slug}/global-teams/{backend.id}/"
        assert session_client.patch(teams_url, {"daily_report": True}, format="json").status_code == 200
        backend.refresh_from_db()
        assert backend.daily_report is True

    @pytest.mark.django_db
    def test_members_cant_change_it(self, org):
        client = APIClient()
        client.force_authenticate(user=org["dev"])
        response = client.patch(
            f"/api/workspaces/{org['workspace'].slug}/notification-settings/",
            {"daily_report": {"member_id": str(org["dev"].id), "all_teamspaces": True}},
            format="json",
        )
        assert response.status_code == 403
