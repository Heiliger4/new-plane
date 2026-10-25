"""Webhooks (workspace admins only, no internal URLs) and each person's own notifications."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueAssignee,
    IssueSubscriber,
    Notification,
    Project,
    State,
    User,
    Webhook,
    WebhookLog,
    WorkspaceMember,
)


def person(workspace, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"wn-{uid}@eaglelionsystems.com", username=f"wn_{uid}", first_name="W")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    member_user, member = person(workspace)
    return {
        "workspace": workspace,
        "admin_user": create_user,
        "admin": admin,
        "member_user": member_user,
        "member": member,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestWebhooks:
    @pytest.mark.django_db
    def test_life_cycle(self, setup):
        admin, base = setup["admin"], setup["base"]
        # the test stack has no outside DNS: the address check itself is covered by the next test
        with mock.patch("plane.app.serializers.webhook.validate_url"):
            created = admin.post(
                f"{base}/webhooks/", {"url": "https://hooks.example.com/in", "issue": True}, format="json"
            )
            assert created.status_code == 201, created.data
        hook_id = created.data["id"]
        assert created.data["secret_key"]  # shown when created
        listed = admin.get(f"{base}/webhooks/")
        assert listed.status_code == 200 and "secret_key" not in listed.data[0]
        assert "secret_key" not in admin.get(f"{base}/webhooks/{hook_id}/").data
        with mock.patch("plane.app.serializers.webhook.validate_url"):
            changed = admin.patch(f"{base}/webhooks/{hook_id}/", {"is_active": False}, format="json")
        assert changed.status_code == 200 and changed.data["is_active"] is False
        assert "secret_key" not in changed.data
        old_secret = Webhook.objects.get(pk=hook_id).secret_key
        regenerated = admin.post(f"{base}/webhooks/{hook_id}/regenerate/")
        assert regenerated.status_code == 200
        assert Webhook.objects.get(pk=hook_id).secret_key != old_secret
        WebhookLog.objects.create(
            workspace=setup["workspace"], webhook=hook_id, event_type="issue", request_method="POST"
        )
        assert len(admin.get(f"{base}/webhook-logs/{hook_id}/").data) == 1
        assert admin.delete(f"{base}/webhooks/{hook_id}/").status_code == 204
        assert not Webhook.objects.filter(pk=hook_id).exists()

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "url", ["http://127.0.0.1:8000/x", "http://localhost/x", "http://169.254.169.254/latest", "ftp://example.com"]
    )
    def test_internal_addresses_are_refused(self, setup, url):
        response = setup["admin"].post(f"{setup['base']}/webhooks/", {"url": url}, format="json")
        assert response.status_code == 400
        assert not Webhook.objects.exists()

    @pytest.mark.django_db
    def test_only_workspace_admins(self, setup):
        base, member = setup["base"], setup["member"]
        hook = Webhook.objects.create(workspace=setup["workspace"], url="https://hooks.example.com/x")
        assert (
            member.post(f"{base}/webhooks/", {"url": "https://hooks.example.com/y"}, format="json").status_code == 403
        )
        assert member.get(f"{base}/webhooks/").status_code == 403
        assert member.patch(f"{base}/webhooks/{hook.id}/", {"is_active": False}, format="json").status_code == 403
        assert member.post(f"{base}/webhooks/{hook.id}/regenerate/").status_code == 403
        assert member.get(f"{base}/webhook-logs/{hook.id}/").status_code == 403
        assert member.delete(f"{base}/webhooks/{hook.id}/").status_code == 403
        assert Webhook.objects.get(pk=hook.pk).is_active


@pytest.mark.contract
class TestNotifications:
    @pytest.fixture
    def inbox(self, setup):
        project = Project.objects.create(name="N", identifier="NOT", workspace=setup["workspace"])
        state = State.objects.create(name="T", project=project, workspace=setup["workspace"], group="unstarted")
        me = setup["member_user"]
        assigned = Issue.objects.create(name="Assigned", project=project, state=state)
        IssueAssignee.objects.create(issue=assigned, assignee=me, project=project)
        watched = Issue.objects.create(name="Watched", project=project, state=state)
        IssueSubscriber.objects.create(issue=watched, subscriber=me, project=project)

        def note(issue, **extra):
            return Notification.objects.create(
                workspace=setup["workspace"],
                project=project,
                entity_name="issue",
                entity_identifier=issue.id,
                sender=extra.pop("sender", "in_app:issue_activities:updated"),
                receiver=extra.pop("receiver", me),
                title="t",
                data={"issue": {"id": str(issue.id)}},
                **extra,
            )

        return {
            "assigned": note(assigned),
            "watched": note(watched),
            "mention": note(assigned, sender="in_app:issue_activities:mentioned"),
            "snoozed": note(assigned, snoozed_till=timezone.now() + timedelta(days=1)),
            "snooze_over": note(assigned, snoozed_till=timezone.now() - timedelta(hours=1)),
            "archived": note(assigned, archived_at=timezone.now()),
            "read": note(assigned, read_at=timezone.now()),
            "theirs": note(assigned, receiver=setup["admin_user"]),
        }

    def ids(self, response):
        rows = response.data if isinstance(response.data, list) else response.data["results"]
        return {str(row["id"]) for row in rows}

    @pytest.mark.django_db
    def test_tabs_and_filters(self, setup, inbox):
        url = f"{setup['base']}/users/notifications/"
        client = setup["member"]
        everything = self.ids(client.get(url))
        assert str(inbox["theirs"].id) not in everything
        assert str(inbox["snoozed"].id) not in everything and str(inbox["archived"].id) not in everything
        assert str(inbox["snooze_over"].id) in everything  # back once the snooze time has passed
        assert self.ids(client.get(url, {"snoozed": "true"})) == {str(inbox["snoozed"].id)}
        assert str(inbox["archived"].id) in self.ids(client.get(url, {"archived": "true"}))
        assert str(inbox["read"].id) not in self.ids(client.get(url, {"read": "false"}))
        assert self.ids(client.get(url, {"read": "true"})) == {str(inbox["read"].id)}
        assert self.ids(client.get(url, {"mentioned": "true"})) == {str(inbox["mention"].id)}
        assert str(inbox["watched"].id) in self.ids(client.get(url, {"type": "watching"}))
        assert str(inbox["assigned"].id) in self.ids(client.get(url, {"type": "assigned"}))
        assert client.get(url, {"type": "created"}).status_code == 200
        paged = client.get(url, {"per_page": 2, "cursor": "2:0:0"})
        assert paged.status_code == 200

    @pytest.mark.django_db
    def test_reading_snoozing_archiving(self, setup, inbox):
        client, base = setup["member"], f"{setup['base']}/users/notifications"
        note = inbox["assigned"]
        assert client.post(f"{base}/{note.id}/read/").status_code == 200
        assert Notification.objects.get(pk=note.pk).read_at is not None
        assert client.delete(f"{base}/{note.id}/read/").status_code == 200
        assert Notification.objects.get(pk=note.pk).read_at is None
        assert client.post(f"{base}/{note.id}/archive/").status_code == 200
        assert client.delete(f"{base}/{note.id}/archive/").status_code == 200
        later = (timezone.now() + timedelta(hours=3)).isoformat()
        assert client.patch(f"{base}/{note.id}/", {"snoozed_till": later}, format="json").status_code == 200
        counts = client.get(f"{base}/unread/").data
        assert counts["total_unread_notifications_count"] >= 2 and counts["mention_unread_notifications_count"] == 1

    @pytest.mark.django_db
    def test_mark_all_read(self, setup, inbox):
        client, url = setup["member"], f"{setup['base']}/users/notifications/mark-all-read/"
        for body in (
            {"type": "watching"},
            {"type": "assigned"},
            {"type": "created"},
            {"snoozed": True},
            {"archived": True},
        ):
            assert client.post(url, body, format="json").status_code == 200
        assert client.post(url, {}, format="json").status_code == 200
        assert not Notification.objects.filter(
            receiver=setup["member_user"], read_at__isnull=True, snoozed_till__isnull=True, archived_at__isnull=True
        ).exists()
        assert Notification.objects.get(pk=inbox["theirs"].pk).read_at is None  # only my own

    @pytest.mark.django_db
    def test_nobody_touches_someone_elses(self, setup, inbox):
        client, base = setup["member"], f"{setup['base']}/users/notifications"
        theirs = inbox["theirs"]
        for method, path in (("post", "read/"), ("post", "archive/"), ("patch", "")):
            assert getattr(client, method)(f"{base}/{theirs.id}/{path}", {}, format="json").status_code == 404
        theirs.refresh_from_db()
        assert theirs.read_at is None and theirs.archived_at is None

    @pytest.mark.django_db
    def test_notification_preferences(self, setup):
        url = "/api/users/me/notification-preferences/"
        member_view = setup["member"].get(url)
        assert member_view.status_code == 200 and member_view.data["managed_by_admin"] is True
        # members' settings are managed by workspace admins; admins change their own
        assert setup["member"].patch(url, {"comment": False}, format="json").status_code == 403
        changed = setup["admin"].patch(url, {"comment": False}, format="json")
        assert changed.status_code == 200 and changed.data["comment"] is False
