"""
Telegram mention notifications: linking through the bot, delivery of mentions, disconnecting (by the person, in
Telegram, by an admin, on offboarding) and Telegram's failures. Telegram itself is replaced by a fake at the HTTP
layer, so the real client code runs.
"""

# Python imports
import json
import time
import uuid
from unittest import mock

# Third party imports
import pytest
import requests
from django.core.cache import cache
from django.test import Client
from rest_framework.test import APIClient

# Module imports
from plane.bgtasks.mention_notification_task import page_mention_notifications
from plane.bgtasks.notification_task import notifications
from plane.bgtasks.telegram_task import send_mention_to_telegram, send_telegram_reply
from plane.db.models import (
    Issue,
    Notification,
    Page,
    Profile,
    Project,
    ProjectMember,
    ProjectPage,
    State,
    TelegramConnection,
    User,
    UserAuditLog,
    UserNotificationPreference,
    Workspace,
    WorkspaceMember,
)
from plane.utils.telegram.client import TelegramError, call

TOKEN = "123456:TEST-TOKEN-never-shown"
SECRET = "w" * 32
WEBHOOK = "/api/telegram/webhook/"


class FakeTelegram:
    """Answers Bot API calls like Telegram; `fail` makes the next calls fail (a list of errors to raise or return)."""

    def __init__(self):
        self.sent = []
        self.edited = []
        self.calls = []
        self.fail = []

    def __call__(self, url, json=None, timeout=None):
        method = url.rsplit("/", 1)[-1]
        if self.fail:
            outcome = self.fail.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        self.calls.append(method)
        if method == "sendMessage":
            self.sent.append(json)
        if method == "editMessageText":
            self.edited.append(json)
        return self._response(200, {"ok": True, "result": {"username": "eaglelionupbot"}})

    @staticmethod
    def _response(code, body):
        response = mock.Mock()
        response.ok = code < 400
        response.status_code = code
        response.reason = "fake"
        response.json.return_value = body
        return response

    @classmethod
    def error(cls, code, description, retry_after=None):
        body = {"ok": False, "error_code": code, "description": description}
        if retry_after:
            body["parameters"] = {"retry_after": retry_after}
        return cls._response(code, body)


@pytest.fixture(autouse=True)
def telegram(settings):
    settings.TELEGRAM_BOT_TOKEN = TOKEN
    settings.TELEGRAM_BOT_USERNAME = "eaglelionupbot"
    settings.TELEGRAM_WEBHOOK_SECRET = SECRET
    settings.TELEGRAM_API_BASE_URL = "https://api.telegram.test"
    cache.clear()
    fake = FakeTelegram()
    with (
        mock.patch("plane.utils.telegram.client.requests.post", side_effect=fake),
        # background work runs straight away (Celery's eager apply also runs retries in place)
        mock.patch.object(
            send_mention_to_telegram, "delay", side_effect=lambda nid: send_mention_to_telegram.apply(args=[nid])
        ),
        mock.patch.object(send_telegram_reply, "delay", side_effect=lambda *a: send_telegram_reply.apply(args=a)),
    ):
        yield fake
    cache.clear()


def make_user(prefix):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", first_name=prefix, display_name=prefix
    )
    UserNotificationPreference.objects.get_or_create(user=user)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def mention(user):
    return f'<mention-component entity_name="user_mention" entity_identifier="{user.id}"></mention-component>'


@pytest.fixture
def team(db, workspace, create_user):
    project = Project.objects.create(name="Wallet", identifier="WAL", workspace=workspace)
    UserNotificationPreference.objects.get_or_create(user=create_user)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    people = {"admin": create_user, "project": project, "workspace": workspace}
    for name in ("hana", "dawit"):
        user = make_user(name)
        people[f"{name}_membership"] = WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=15)
        people[name] = user
    return people


def start_update(text, telegram_id, username="hana_tg", chat_type="private", update_id=None):
    sender = {"id": telegram_id, "is_bot": False, "first_name": "H", "username": username}
    return {
        "update_id": update_id or int(time.time() * 1000) % 10**9,
        "message": {
            "message_id": 1,
            "from": sender,
            "chat": {"id": telegram_id, "type": chat_type},
            "date": int(time.time()),
            "text": text,
        },
    }


def button(data, telegram_id, update_id=None):
    return {
        "update_id": update_id or int(time.time() * 1000) % 10**9 + 7,
        "callback_query": {
            "id": "cb1",
            "from": {"id": telegram_id, "is_bot": False, "first_name": "X"},
            "message": {"message_id": 99, "chat": {"id": telegram_id, "type": "private"}},
            "data": data,
        },
    }


def deliver(update, secret=SECRET):
    return Client().post(
        WEBHOOK, data=json.dumps(update), content_type="application/json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=secret
    )


def link_token(user):
    response = client_for(user).post("/api/users/me/telegram/")
    assert response.status_code == 201
    link = response.json()["link"]
    assert link.startswith("https://t.me/eaglelionupbot?start=")
    return link.split("start=", 1)[1]


def connect(user, telegram_id, username="hana_tg"):
    assert deliver(start_update(f"/start {link_token(user)}", telegram_id, username)).status_code == 200
    return TelegramConnection.objects.get(user=user)


def issue_for(team):
    state = State.objects.create(name="Todo", project=team["project"], group="unstarted")
    return Issue.objects.create(name="Pay the vendors", project=team["project"], state=state)


def comment_with_mention(team, issue, html, activity_id=None):
    activity = {
        "id": activity_id or str(uuid.uuid4()),
        "verb": "created",
        "field": "comment",
        "actor_id": str(team["admin"].id),
        "new_value": html,
        "old_value": None,
        "issue_comment": str(uuid.uuid4()),
        "issue_detail": {"id": str(issue.id)},
        "comment": "added a comment",
    }
    notifications(
        type="comment.activity.created",
        issue_id=str(issue.id),
        project_id=str(team["project"].id),
        actor_id=str(team["admin"].id),
        subscriber=False,
        issue_activities_created=json.dumps([activity]),
        requested_data=json.dumps({"comment_html": html}),
        current_instance=None,
    )


# ---------------------------------------------------------------------------------------------- linking


@pytest.mark.contract
class TestLinking:
    @pytest.mark.django_db
    def test_the_telegram_ids_come_from_telegram_through_the_link(self, team, telegram):
        hana = team["hana"]
        before = client_for(hana).get("/api/users/me/telegram/").json()
        assert (
            before["status"] == "not_connected" and before["configured"] and before["bot_username"] == "eaglelionupbot"
        )

        connection = connect(hana, 777001)
        assert connection.status == "connected"
        assert (connection.telegram_user_id, connection.chat_id) == (777001, 777001)
        assert connection.telegram_username == "hana_tg" and connection.connected_at is not None

        status = client_for(hana).get("/api/users/me/telegram/")
        assert status.json()["status"] == "connected" and status.json()["telegram_username"] == "hana_tg"
        # ids, chat ids and tokens are never shown
        assert "777001" not in status.content.decode() and TOKEN not in status.content.decode()
        # the bot confirmed in Telegram
        assert telegram.sent[-1]["chat_id"] == 777001 and "Connected" in telegram.sent[-1]["text"]

    @pytest.mark.django_db
    def test_links_are_single_use_replaced_by_a_new_one_and_expire(self, team, telegram):
        hana = team["hana"]
        token = link_token(hana)
        deliver(start_update(f"/start {token}", 777001))
        client_for(hana).delete("/api/users/me/telegram/")
        # used once already: refused
        deliver(start_update(f"/start {token}", 777001))
        assert TelegramConnection.objects.get(user=hana).status == "disconnected"
        assert "This link has expired" in telegram.sent[-1]["text"]

        # asking again while a link is open gives the same link (a second click can't break the first)
        old, new = link_token(hana), link_token(hana)
        assert old == new
        deliver(start_update(f"/start {new}", 777001))
        assert TelegramConnection.objects.get(user=hana).status == "connected"

        # a link older than 10 minutes is refused
        client_for(hana).delete("/api/users/me/telegram/")
        token = link_token(hana)
        with mock.patch("plane.utils.telegram.connections.time.time", return_value=time.time() + 11 * 60):
            deliver(start_update(f"/start {token}", 777001))
        assert TelegramConnection.objects.get(user=hana).status == "disconnected"

    @pytest.mark.django_db
    def test_a_telegram_account_belongs_to_one_person_and_reconnecting_replaces_it(self, team, telegram):
        hana, dawit = team["hana"], team["dawit"]
        connect(hana, 777001)
        # dawit's link opened from hana's Telegram account: refused
        deliver(start_update(f"/start {link_token(dawit)}", 777001))
        assert not TelegramConnection.objects.filter(user=dawit, status="connected").exists()
        assert "connected to another Eaglelion account" in telegram.sent[-1]["text"]
        # hana moves to another Telegram account
        connection = connect(hana, 888002, username="hana_new")
        assert (connection.telegram_user_id, connection.telegram_username) == (888002, "hana_new")
        assert TelegramConnection.objects.filter(status="connected").count() == 1

    @pytest.mark.django_db
    def test_only_a_private_chat_with_telegrams_secret_is_accepted(self, team, telegram, settings):
        hana = team["hana"]
        token = link_token(hana)
        assert deliver(start_update(f"/start {token}", 777001), secret="wrong").status_code == 403
        group = start_update(f"/start {token}", 777001, chat_type="group")
        assert deliver(group).status_code == 200
        assert not TelegramConnection.objects.filter(user=hana).exists()
        settings.TELEGRAM_WEBHOOK_SECRET = ""
        assert deliver(start_update(f"/start {token}", 777001), secret="").status_code == 404

    @pytest.mark.django_db
    def test_status_and_disconnect_from_telegram(self, team, telegram):
        hana = team["hana"]
        connect(hana, 777001)
        deliver(start_update("/status", 777001))
        assert "Connection status" in telegram.sent[-1]["text"] and "ha***@example.com" in telegram.sent[-1]["text"]
        deliver(start_update("/disconnect", 777001))
        question = telegram.sent[-1]
        assert "Disconnect Telegram?" in question["text"]
        assert TelegramConnection.objects.get(user=hana).status == "connected"  # nothing happens before confirming
        # someone else pressing the button can't disconnect hana
        deliver(button("disconnect:yes", 555555))
        assert TelegramConnection.objects.get(user=hana).status == "connected"
        deliver(button("disconnect:yes", 777001))
        assert "Disconnected" in telegram.edited[-1]["text"]
        connection = TelegramConnection.objects.get(user=hana)
        assert (connection.status, connection.disconnect_reason, connection.chat_id) == (
            "disconnected",
            "user_in_telegram",
            None,
        )

    @pytest.mark.django_db
    def test_the_same_update_delivered_twice_is_handled_once(self, team, telegram):
        hana = team["hana"]
        update = start_update(f"/start {link_token(hana)}", 777001, update_id=4242)
        deliver(update)
        replies = len(telegram.sent)
        deliver(update)
        assert len(telegram.sent) == replies


# ---------------------------------------------------------------------------------------------- mentions


@pytest.mark.contract
class TestMentions:
    @pytest.mark.django_db
    def test_a_comment_mention_reaches_the_connected_person_only(self, team, telegram):
        connect(team["hana"], 777001)
        sent_before = len(telegram.sent)
        issue = issue_for(team)
        html = f"<p>{mention(team['hana'])} please <b>approve</b> the payment &lt;today&gt;</p>"
        comment_with_mention(team, issue, html)
        messages = telegram.sent[sent_before:]
        assert [message["chat_id"] for message in messages] == [777001]
        text = messages[0]["text"]
        assert "You were mentioned" in text
        assert f"<b>{team['admin'].display_name}</b> mentioned you in a comment" in text
        assert f"🗂  <b>Work item</b> · WAL-{issue.sequence_id}" in text and "📌  <b>Pay the vendors</b>" in text
        assert "🕒  <i>" in text and " EAT</i>" in text  # when, in the receiver's timezone
        # the comment, with the mention as @name, escaped for Telegram
        assert "@hana please approve the payment &lt;today&gt;" in text
        assert f"/test-workspace/browse/WAL-{issue.sequence_id}/" in text
        assert messages[0]["parse_mode"] == "HTML"

    @pytest.mark.django_db
    def test_a_page_mention_reaches_telegram_with_a_link_to_the_page(self, team, telegram, settings):
        settings.APP_BASE_URL = "https://eaglelion.example.com"
        connect(team["hana"], 777001)
        sent_before = len(telegram.sent)
        page = Page.objects.create(workspace=team["workspace"], owned_by=team["admin"], name="Launch plan")
        ProjectPage.objects.create(workspace=team["workspace"], project=team["project"], page=page)
        html = f"<p>{mention(team['hana'])} review the budget</p>"
        page_mention_notifications(str(page.id), str(team["project"].id), str(team["admin"].id), html)
        text = telegram.sent[sent_before]["text"]
        assert "mentioned you in a page" in text and "📄  <b>Page</b>" in text and "📌  <b>Launch plan</b>" in text
        assert "@hana review the budget" in text
        page_url = f"https://eaglelion.example.com/test-workspace/projects/{team['project'].id}/pages/{page.id}"
        button = telegram.sent[sent_before]["reply_markup"]["inline_keyboard"][0][0]
        assert button == {"text": "Open in Eaglelion  ↗", "url": page_url}

    @pytest.mark.django_db
    def test_the_same_mention_event_sends_one_message(self, team, telegram):
        connect(team["hana"], 777001)
        sent_before = len(telegram.sent)
        issue = issue_for(team)
        html = f"<p>{mention(team['hana'])} hello</p>"
        activity_id = str(uuid.uuid4())
        comment_with_mention(team, issue, html, activity_id=activity_id)
        comment_with_mention(team, issue, html, activity_id=activity_id)
        notification = Notification.objects.filter(receiver=team["hana"]).first()
        send_mention_to_telegram.apply(args=[str(notification.id)])
        assert len(telegram.sent) - sent_before == 1

    @pytest.mark.django_db
    def test_people_who_turned_mentions_off_get_nothing(self, team, telegram):
        connect(team["hana"], 777001)
        UserNotificationPreference.objects.filter(user=team["hana"]).update(mention=False)
        sent_before = len(telegram.sent)
        comment_with_mention(team, issue_for(team), f"<p>{mention(team['hana'])} hi</p>")
        assert len(telegram.sent) == sent_before


# ---------------------------------------------------------------------------------------------- disconnecting


@pytest.mark.contract
class TestDisconnecting:
    @pytest.mark.django_db
    def test_people_disconnect_themselves_and_queued_messages_are_dropped(self, team, telegram):
        hana = team["hana"]
        connect(hana, 777001)
        issue = issue_for(team)
        with mock.patch.object(send_mention_to_telegram, "delay"):  # queued, not sent yet
            comment_with_mention(team, issue, f"<p>{mention(hana)} hi</p>")
        response = client_for(hana).delete("/api/users/me/telegram/")
        assert response.status_code == 200 and response.json()["status"] == "disconnected"
        sent_before = len(telegram.sent)
        notification = Notification.objects.get(receiver=hana)
        assert send_mention_to_telegram.apply(args=[str(notification.id)]).result == "not-connected"
        assert len(telegram.sent) == sent_before
        connection = TelegramConnection.objects.get(user=hana)
        assert (connection.chat_id, connection.telegram_user_id, connection.disconnect_reason) == (None, None, "user")

    @pytest.mark.django_db
    def test_admins_see_and_disconnect_a_members_telegram_with_an_audit_record(self, team, telegram):
        hana, admin, workspace = team["hana"], team["admin"], team["workspace"]
        connect(hana, 777001)
        listing = client_for(admin).get(f"/api/workspaces/{workspace.slug}/members/telegram/")
        assert listing.status_code == 200
        assert listing.json()["members"][str(hana.id)]["status"] == "connected"
        assert "777001" not in listing.content.decode()

        url = f"/api/workspaces/{workspace.slug}/members/{team['hana_membership'].id}/telegram/disconnect/"
        response = client_for(admin).post(url)
        assert response.status_code == 200 and response.json()["status"] == "disconnected_by_admin"
        connection = TelegramConnection.objects.get(user=hana)
        assert (connection.disconnected_by, connection.chat_id) == (admin, None)
        audit = UserAuditLog.objects.get(target_user=hana, action="TELEGRAM_DISCONNECTED_BY_ADMIN")
        assert audit.actor == admin and audit.workspace == workspace and audit.created_at
        # the account and everything else are untouched
        hana.refresh_from_db()
        assert hana.is_active and WorkspaceMember.objects.get(pk=team["hana_membership"].id).is_active
        # nothing reaches the old chat any more
        sent_before = len(telegram.sent)
        comment_with_mention(team, issue_for(team), f"<p>{mention(hana)} hi</p>")
        assert len(telegram.sent) == sent_before
        # disconnecting again: a clear error
        assert client_for(admin).post(url).status_code == 400

    @pytest.mark.django_db
    def test_only_workspace_admins_can_see_or_disconnect_others(self, team, telegram):
        hana, dawit, workspace = team["hana"], team["dawit"], team["workspace"]
        connect(hana, 777001)
        url = f"/api/workspaces/{workspace.slug}/members/{team['hana_membership'].id}/telegram/disconnect/"
        assert client_for(dawit).post(url).status_code == 403
        assert client_for(dawit).get(f"/api/workspaces/{workspace.slug}/members/telegram/").status_code == 403
        # an admin of another workspace can't reach this workspace's members
        other_admin = make_user("boss")
        other = Workspace.objects.create(name="Other", owner=other_admin, slug="other-ws")
        WorkspaceMember.objects.create(workspace=other, member=other_admin, role=20)
        assert client_for(other_admin).post(url).status_code == 403
        assert TelegramConnection.objects.get(user=hana).status == "connected"

    @pytest.mark.django_db
    def test_offboarding_disconnects_telegram(self, team, telegram):
        hana, dawit, admin, workspace = team["hana"], team["dawit"], team["admin"], team["workspace"]
        connect(hana, 777001)
        connect(dawit, 777002, username="dawit_tg")
        # dawit is also in another workspace: removing him here keeps Telegram
        other = Workspace.objects.create(name="Other", owner=admin, slug="other-ws")
        WorkspaceMember.objects.create(workspace=other, member=dawit, role=15)
        members = f"/api/workspaces/{workspace.slug}/members/"
        assert client_for(admin).delete(f"{members}{team['dawit_membership'].id}/").status_code == 204
        assert TelegramConnection.objects.get(user=dawit).status == "connected"
        # hana leaves the company: removed from her only workspace
        assert client_for(admin).delete(f"{members}{team['hana_membership'].id}/").status_code == 204
        connection = TelegramConnection.objects.get(user=hana)
        assert (connection.status, connection.disconnect_reason) == ("disconnected", "offboarded")
        hana.refresh_from_db()
        assert hana.is_active  # only Telegram was revoked

    @pytest.mark.django_db
    def test_deactivating_an_account_disconnects_telegram(self, team, telegram):
        dawit = team["dawit"]
        # only workspace admins may deactivate their own account
        WorkspaceMember.objects.filter(member=dawit).update(role=20)
        Profile.objects.get_or_create(user=dawit)
        connect(dawit, 777002, username="dawit_tg")
        with mock.patch("plane.app.views.user.base.user_deactivation_email.delay"):
            assert client_for(dawit).delete("/api/users/me/").status_code == 204
        assert TelegramConnection.objects.get(user=dawit).disconnect_reason == "account_deactivated"


# ---------------------------------------------------------------------------------------------- failures


@pytest.mark.contract
class TestTelegramFailures:
    @pytest.mark.django_db
    def test_a_blocked_bot_closes_the_connection_without_errors(self, team, telegram):
        connect(team["hana"], 777001)
        telegram.fail = [FakeTelegram.error(403, "Forbidden: bot was blocked by the user")]
        comment_with_mention(team, issue_for(team), f"<p>{mention(team['hana'])} hi</p>")
        connection = TelegramConnection.objects.get(user=team["hana"])
        assert (connection.status, connection.disconnect_reason) == ("disconnected", "bot_blocked")
        assert Notification.objects.filter(receiver=team["hana"]).exists()  # in-app still there

    @pytest.mark.django_db
    def test_temporary_failures_are_retried_and_sent_once(self, team, telegram):
        connect(team["hana"], 777001)
        sent_before = len(telegram.sent)
        telegram.fail = [
            requests.ConnectionError("connection reset"),
            FakeTelegram.error(429, "Too Many Requests", retry_after=1),
            FakeTelegram.error(502, "Bad Gateway"),
        ]
        comment_with_mention(team, issue_for(team), f"<p>{mention(team['hana'])} hi</p>")
        assert len(telegram.sent) - sent_before == 1

    @pytest.mark.django_db
    def test_telegram_down_never_breaks_in_app_notifications(self, team, telegram):
        connect(team["hana"], 777001)
        telegram.fail = [requests.ConnectionError("down")] * 20
        comment_with_mention(team, issue_for(team), f"<p>{mention(team['hana'])} hi</p>")
        assert Notification.objects.filter(receiver=team["hana"]).count() == 1
        assert TelegramConnection.objects.get(user=team["hana"]).status == "connected"

    def test_the_bot_token_never_appears_in_errors(self, telegram):
        telegram.fail = [requests.ConnectionError(f"failed for https://api.telegram.test/bot{TOKEN}/getMe")]
        with pytest.raises(TelegramError) as raised:
            call("getMe")
        assert TOKEN not in str(raised.value) and raised.value.kind == "transient"


# ---------------------------------------------------------------------------------------------- migration


@pytest.mark.unit
def test_the_migration_only_adds_and_can_be_reversed():
    """Existing tables keep their data: a new table, and one more allowed value in the audit log's action."""
    from importlib import import_module

    from django.db import migrations

    migration = import_module("plane.db.migrations.0144_telegram_connections").Migration
    kinds = sorted(type(operation).__name__ for operation in migration.operations)
    assert kinds == ["AlterField", "CreateModel"]
    for operation in migration.operations:
        assert operation.reversible
        if isinstance(operation, migrations.AlterField):
            assert (operation.model_name, operation.name) == ("userauditlog", "action")
        else:
            assert operation.name == "TelegramConnection"


@pytest.mark.contract
class TestTelegramV2:
    @pytest.mark.django_db
    def test_asking_twice_returns_the_same_open_link(self, team, telegram):
        hana = team["hana"]
        assert link_token(hana) == link_token(hana)
        # used once: the next request gets a new one
        token = link_token(hana)
        deliver(start_update(f"/start {token}", 777001))
        client_for(hana).delete("/api/users/me/telegram/")
        assert link_token(hana) != token

    @pytest.mark.django_db
    def test_start_again_after_connecting_shows_the_connection_not_an_error(self, team, telegram):
        hana = team["hana"]
        token = link_token(hana)
        deliver(start_update(f"/start {token}", 777001))
        deliver(start_update(f"/start {token}", 777001))
        assert "You're connected" in telegram.sent[-1]["text"]
        before = len(telegram.sent)
        deliver(start_update("/start", 777001))
        deliver(start_update("/start", 777001))
        # one status card, not one per press
        assert len(telegram.sent) - before == 1 and "Connection status" in telegram.sent[-1]["text"]

    @pytest.mark.django_db
    def test_telegram_follows_the_workspace_policy(self, team, telegram):
        hana, admin, workspace = team["hana"], team["admin"], team["workspace"]
        connect(hana, 777001)
        issue = issue_for(team)
        from plane.db.models import IssueSubscriber

        IssueSubscriber.objects.create(issue=issue, project=team["project"], subscriber=hana)

        def priority_change(value):
            activity = {
                "id": str(uuid.uuid4()),
                "verb": "updated",
                "field": "priority",
                "actor_id": str(admin.id),
                "new_value": value,
                "old_value": "low",
                "issue_detail": {"id": str(issue.id)},
                "comment": "changed priority",
            }
            notifications(
                type="issue.activity.updated",
                issue_id=str(issue.id),
                project_id=str(team["project"].id),
                actor_id=str(admin.id),
                subscriber=False,
                issue_activities_created=json.dumps([activity]),
                requested_data=json.dumps({"priority": value}),
                current_instance=json.dumps({"priority": "low"}),
            )

        before = len(telegram.sent)
        priority_change("high")  # by default only mentions go to Telegram
        assert len(telegram.sent) == before
        response = client_for(admin).patch(
            f"/api/workspaces/{workspace.slug}/notification-settings/",
            {"policy": {"telegram": {"property_change": True}}},
            format="json",
        )
        assert response.status_code == 200
        priority_change("urgent")
        text = telegram.sent[-1]["text"]
        assert "Work item updated" in text and "changed the priority: low → <b>urgent</b>" in text
        # members can't change it
        assert (
            client_for(team["dawit"])
            .patch(
                f"/api/workspaces/{workspace.slug}/notification-settings/",
                {"policy": {"telegram": {"comment": True}}},
                format="json",
            )
            .status_code
            == 403
        )

    @pytest.mark.django_db
    def test_edited_and_deleted_comments_are_not_new_comments(self, team, telegram):
        from plane.db.models import EmailNotificationLog, IssueSubscriber

        hana, admin = team["hana"], team["admin"]
        connect(hana, 777001)
        issue = issue_for(team)
        # hana follows the work item (as people mentioned in its comments do)
        IssueSubscriber.objects.create(issue=issue, project=team["project"], subscriber=hana)
        assert (
            client_for(admin)
            .patch(
                f"/api/workspaces/{team['workspace'].slug}/notification-settings/",
                {"policy": {"telegram": {"comment": True}}},
                format="json",
            )
            .status_code
            == 200
        )
        comment_id = str(uuid.uuid4())

        def comment_event(verb, new_value=None, old_value=None):
            activity = {
                "id": str(uuid.uuid4()),
                "verb": verb,
                "field": "comment",
                "actor_id": str(admin.id),
                "new_value": new_value,
                "old_value": old_value,
                "issue_comment": comment_id,
                "issue_detail": {"id": str(issue.id)},
                "comment": f"{verb} the comment",
            }
            before = len(telegram.sent)
            notifications(
                type=f"comment.activity.{verb}",
                issue_id=str(issue.id),
                project_id=str(team["project"].id),
                actor_id=str(admin.id),
                subscriber=False,
                issue_activities_created=json.dumps([activity]),
                requested_data=None,
                current_instance=None,
            )
            assert len(telegram.sent) == before + 1
            return telegram.sent[-1]["text"]

        text = comment_event("created", "<p>Paid the vendor</p>")
        assert "New comment" in text and "commented" in text and "Paid the vendor" in text
        text = comment_event("updated", "<p>Paid both vendors</p>", "<p>Paid the vendor</p>")
        assert "Comment edited" in text and "edited a comment" in text and "Paid both vendors" in text
        assert "New comment" not in text
        text = comment_event("deleted", old_value="<p>Paid both vendors</p>")
        assert "Comment deleted" in text and "deleted a comment" in text
        assert "<blockquote>Paid both vendors</blockquote>" in text  # which comment was deleted
        assert "New comment" not in text and "None" not in text
        # a deleted comment isn't emailed
        assert not EmailNotificationLog.objects.filter(receiver=hana, data__issue_activity__verb="deleted").exists()

    @pytest.mark.django_db
    def test_the_bot_menu_and_descriptions_are_set(self, team, telegram):
        from plane.utils.telegram.updates import configure_bot

        assert configure_bot(force=True)
        assert {"setMyCommands", "setMyDescription", "setMyShortDescription"} <= set(telegram.calls)


@pytest.mark.contract
class TestBotConversation:
    """What the bot answers to commands, buttons and being blocked."""

    def message(self, text, telegram_id=900001, chat_type="private"):
        return {
            "update_id": None,
            "message": {"text": text, "chat": {"id": telegram_id, "type": chat_type}, "from": {"id": telegram_id}},
        }

    def button(self, data, telegram_id, message_id=5):
        return {
            "callback_query": {
                "id": "cb",
                "data": data,
                "from": {"id": telegram_id},
                "message": {"message_id": message_id, "chat": {"id": telegram_id}},
            }
        }

    @pytest.mark.django_db
    def test_people_who_are_not_connected(self, telegram):
        from plane.utils.telegram.updates import NOT_CONNECTED, WELCOME, handle_update

        assert handle_update(self.message("/start"))[0]["text"] == WELCOME
        assert handle_update(self.message("/status"))[0]["text"] == NOT_CONNECTED
        assert handle_update(self.message("/stop"))[0]["text"] == NOT_CONNECTED
        assert handle_update(self.message("hello"))[0]["method"] == "send"  # help text
        assert handle_update(self.message("/start", chat_type="group")) == []  # silent in groups
        pressed = handle_update(self.button("disconnect", 900001))
        assert pressed[0]["method"] == "answer" and pressed[1]["text"] == NOT_CONNECTED
        assert handle_update(self.button("disconnect", 900001, message_id=None)) == [pressed[0]]

    @pytest.mark.django_db
    def test_connected_people_and_their_buttons(self, team, telegram):
        from plane.utils.telegram.updates import DISCONNECT_QUESTION, DISCONNECTED, handle_update

        connect(team["hana"], 900002)
        assert handle_update(self.message("/disconnect", 900002))[0]["text"] == DISCONNECT_QUESTION
        assert handle_update(self.button("disconnect", 900002))[1]["text"] == DISCONNECT_QUESTION
        kept = handle_update(self.button("disconnect:no", 900002))
        assert kept[0]["text"] == "Still connected"
        gone = handle_update(self.button("disconnect:yes", 900002))
        assert gone[0]["text"] == "Disconnected" and gone[1]["text"] == DISCONNECTED
        assert TelegramConnection.objects.get(user=team["hana"]).status == "disconnected"

    @pytest.mark.django_db
    def test_blocking_the_bot_disconnects(self, team, telegram):
        from plane.utils.telegram.updates import handle_update

        connect(team["dawit"], 900003, username="dawit_tg")
        blocked = {
            "my_chat_member": {
                "chat": {"type": "private"},
                "from": {"id": 900003},
                "new_chat_member": {"status": "kicked"},
            }
        }
        assert handle_update(blocked) == []
        connection = TelegramConnection.objects.get(user=team["dawit"])
        assert (connection.status, connection.disconnect_reason) == ("disconnected", "bot_blocked")

    @pytest.mark.django_db
    def test_bot_setup_waits_when_telegram_is_unreachable(self, telegram):
        from plane.utils.telegram.updates import configure_bot

        with mock.patch("plane.utils.telegram.client.call", side_effect=TelegramError("down")):
            assert configure_bot(force=True) is False
        assert configure_bot() is True  # waits a few minutes instead of retrying on every poll
