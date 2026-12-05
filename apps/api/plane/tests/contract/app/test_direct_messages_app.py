"""Private messages between two people of a workspace: only they read them, and the activity log never sees them."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import DirectMessage, User, WorkspaceActivityLog, WorkspaceMember


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


def person(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.test", username=f"{prefix}_{uid}", first_name=prefix)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def url(workspace, user, message=None):
    base = f"/api/workspaces/{workspace.slug}/direct-messages/{user.id}/"
    return f"{base}{message}/" if message else base


@pytest.mark.contract
class TestDirectMessages:
    @pytest.mark.django_db
    def test_two_people_talk_privately(self, workspace):
        abel, hana, other = person(workspace, "abel"), person(workspace, "hana"), person(workspace, "other")
        sent = client_for(abel).post(url(workspace, hana), {"body": "  Can you review CBESA-33?  "}, format="json")
        assert sent.status_code == 201 and sent.data["body"] == "Can you review CBESA-33?"
        client_for(hana).post(url(workspace, abel), {"body": "On it"}, format="json")

        # each sees the same conversation from their side; the reader's unread messages become read
        mine = client_for(abel).get(url(workspace, hana)).data
        assert [m["body"] for m in mine] == ["Can you review CBESA-33?", "On it"]
        assert DirectMessage.objects.get(body="On it").read_at is not None
        assert DirectMessage.objects.get(body="Can you review CBESA-33?").read_at is None
        theirs = client_for(hana).get(url(workspace, abel)).data
        assert [m["body"] for m in theirs] == ["Can you review CBESA-33?", "On it"]

        # a third person sees none of it
        assert client_for(other).get(url(workspace, abel)).data == []
        assert client_for(other).get(url(workspace, hana)).data == []
        # and it never reaches the activity log
        assert not WorkspaceActivityLog.objects.filter(path__contains="direct-messages").exists()

    @pytest.mark.django_db
    def test_rules(self, workspace):
        abel, hana = person(workspace, "abel"), person(workspace, "hana")
        guest = person(workspace, "guest", role=5)
        assert client_for(abel).post(url(workspace, abel), {"body": "me"}, format="json").status_code == 400
        assert client_for(abel).post(url(workspace, hana), {"body": "   "}, format="json").status_code == 400
        assert client_for(abel).post(url(workspace, hana), {"body": "x" * 5001}, format="json").status_code == 400
        assert client_for(guest).post(url(workspace, hana), {"body": "hi"}, format="json").status_code == 403
        stranger = User.objects.create(email=f"s-{uuid4().hex[:6]}@example.test", username=f"s_{uuid4().hex[:6]}")
        assert client_for(abel).post(url(workspace, stranger), {"body": "hi"}, format="json").status_code == 404

        message = client_for(abel).post(url(workspace, hana), {"body": "Typo"}, format="json").data["id"]
        assert client_for(hana).delete(url(workspace, abel, message)).status_code == 403
        assert client_for(abel).delete(url(workspace, hana, message)).status_code == 204
        assert client_for(hana).get(url(workspace, abel)).data == []


@pytest.mark.contract
class TestConversations:
    @pytest.mark.django_db
    def test_history_lists_each_person_once_newest_first_with_unread(self, workspace):
        me, hana, abel = person(workspace, "me"), person(workspace, "hana"), person(workspace, "abel")
        client_for(hana).post(url(workspace, me), {"body": "Hi"}, format="json")
        client_for(hana).post(url(workspace, me), {"body": "Are you there?"}, format="json")
        client_for(me).post(url(workspace, abel), {"body": "Ping"}, format="json")

        rows = client_for(me).get(f"/api/workspaces/{workspace.slug}/direct-messages/").data
        assert [r["user_id"] for r in rows] == [str(abel.id), str(hana.id)]
        assert rows[0]["last_message"] == {**rows[0]["last_message"], "body": "Ping", "mine": True}
        assert rows[1]["unread"] == 2 and rows[1]["last_message"]["body"] == "Are you there?"
        # reading the chat clears the unread count
        client_for(me).get(url(workspace, hana))
        rows = client_for(me).get(f"/api/workspaces/{workspace.slug}/direct-messages/").data
        assert rows[1]["unread"] == 0
        # someone else's history is their own
        assert [
            r["user_id"] for r in client_for(abel).get(f"/api/workspaces/{workspace.slug}/direct-messages/").data
        ] == [str(me.id)]
