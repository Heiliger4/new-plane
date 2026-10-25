"""Webhooks: which ones an event reaches, signed delivery, logging, unsafe URLs, retries and switching off."""

import hashlib
import hmac
import json
from unittest import mock

import pytest
import requests
from django.core import mail

from plane.bgtasks.webhook_task import (
    model_activity,
    send_webhook_deactivation_email,
    webhook_activity,
    webhook_send_task,
)
from plane.db.models import Issue, Project, State, Webhook, WebhookLog


class FakeResponse:
    status_code = 200
    headers = {"Content-Type": "application/json"}
    text = "ok"


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Hooks", identifier="HOK", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    issue = Issue.objects.create(name="Hooked", project=project, state=state)
    issues_hook = Webhook.objects.create(
        workspace=workspace, url="https://hooks.example.com/issues", issue=True, created_by=create_user
    )
    projects_hook = Webhook.objects.create(workspace=workspace, url="https://hooks.example.com/projects", project=True)
    return {"issue": issue, "issues_hook": issues_hook, "projects_hook": projects_hook, "user": create_user}


def send(setup, retries=0, **overrides):
    kwargs = {
        "webhook_id": str(setup["issues_hook"].id),
        "slug": setup["issue"].workspace.slug,
        "event": "issue",
        "event_data": {"id": str(setup["issue"].id)},
        "action": "PATCH",
        "current_site": "https://eaglelion.test",
        "activity": {"field": "priority"},
        **overrides,
    }
    webhook_send_task.push_request(retries=retries)
    try:
        return webhook_send_task.run(**kwargs)
    finally:
        webhook_send_task.pop_request()


@pytest.mark.unit
class TestDelivery:
    @pytest.mark.django_db
    def test_signed_and_logged(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.pinned_fetch", return_value=FakeResponse()) as fetch:
            send(setup)
        call = fetch.call_args
        assert call.args[:2] == ("POST", "https://hooks.example.com/issues")
        payload = call.kwargs["json"]
        assert payload["action"] == "update" and payload["event"] == "issue"
        expected = hmac.new(
            setup["issues_hook"].secret_key.encode(), json.dumps(payload).encode(), hashlib.sha256
        ).hexdigest()
        assert call.kwargs["headers"]["X-Plane-Signature"] == expected
        entry = WebhookLog.objects.get(webhook=setup["issues_hook"].id)
        assert entry.response_status == "200" and entry.request_method == "update"

    @pytest.mark.django_db
    def test_unsafe_urls_are_logged_not_retried(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.pinned_fetch", side_effect=ValueError("private address")):
            send(setup)
        entry = WebhookLog.objects.get(webhook=setup["issues_hook"].id)
        assert entry.response_status == "400" and "private address" in entry.response_body
        assert Webhook.objects.get(pk=setup["issues_hook"].pk).is_active is True

    @pytest.mark.django_db
    def test_failures_are_retried(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.pinned_fetch", side_effect=requests.ConnectionError("down")):
            with pytest.raises(requests.RequestException):
                send(setup, retries=0)
        assert WebhookLog.objects.get(webhook=setup["issues_hook"].id).response_status == "500"

    @pytest.mark.django_db
    def test_switched_off_after_the_last_retry(self, setup):
        with (
            mock.patch("plane.bgtasks.webhook_task.pinned_fetch", side_effect=requests.ConnectionError("down")),
            mock.patch("plane.bgtasks.webhook_task.send_webhook_deactivation_email.delay") as email,
        ):
            send(setup, retries=webhook_send_task.max_retries)
        assert Webhook.objects.get(pk=setup["issues_hook"].pk).is_active is False
        email.assert_called_once()

    @pytest.mark.django_db
    def test_unknown_webhook_does_nothing(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.pinned_fetch") as fetch:
            send(setup, webhook_id="00000000-0000-0000-0000-000000000000")
        fetch.assert_not_called()

    @pytest.mark.django_db
    def test_deactivation_email(self, setup):
        send_webhook_deactivation_email(
            webhook_id=str(setup["issues_hook"].id),
            receiver_id=str(setup["user"].id),
            current_site="https://eaglelion.test",
            reason="down",
        )
        assert len(mail.outbox) == 1
        assert "https://hooks.example.com/issues" in mail.outbox[0].alternatives[0][0]


@pytest.mark.unit
class TestRouting:
    @pytest.mark.django_db
    def test_events_reach_only_subscribed_webhooks(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.webhook_send_task.delay") as delay:
            webhook_activity(
                event="issue",
                verb="updated",
                field="priority",
                old_value="low",
                new_value="high",
                actor_id=str(setup["user"].id),
                slug=setup["issue"].workspace.slug,
                current_site="https://eaglelion.test",
                event_id=str(setup["issue"].id),
                old_identifier=None,
                new_identifier=None,
            )
        assert [call.kwargs["webhook_id"] for call in delay.call_args_list] == [setup["issues_hook"].id]
        assert str(delay.call_args.kwargs["event_data"]["id"]) == str(setup["issue"].id)

    @pytest.mark.django_db
    def test_deleted_objects_send_only_their_id(self, setup):
        with mock.patch("plane.bgtasks.webhook_task.webhook_send_task.delay") as delay:
            webhook_activity(
                event="project",
                verb="deleted",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(setup["user"].id),
                slug=setup["issue"].workspace.slug,
                current_site="x",
                event_id="gone",
                old_identifier=None,
                new_identifier=None,
            )
        assert delay.call_args.kwargs["event_data"] == {"id": "gone"}

    @pytest.mark.django_db
    def test_switched_off_webhooks_get_nothing(self, setup):
        Webhook.objects.update(is_active=False)
        with mock.patch("plane.bgtasks.webhook_task.webhook_send_task.delay") as delay:
            webhook_activity(
                event="issue",
                verb="created",
                field=None,
                old_value=None,
                new_value=None,
                actor_id=str(setup["user"].id),
                slug=setup["issue"].workspace.slug,
                current_site="x",
                event_id=str(setup["issue"].id),
                old_identifier=None,
                new_identifier=None,
            )
        delay.assert_not_called()

    def test_model_changes_become_events(self):
        with mock.patch("plane.bgtasks.webhook_task.webhook_activity.delay") as delay:
            model_activity("issue", "1", {"name": "x"}, None, "actor", "slug")
            assert delay.call_args.kwargs["verb"] == "created"
            delay.reset_mock()
            model_activity(
                "issue",
                "1",
                {"name": "new", "priority": "low"},
                json.dumps({"name": "old", "priority": "low"}),
                "actor",
                "slug",
            )
            assert [call.kwargs["field"] for call in delay.call_args_list] == ["name"]


@pytest.mark.unit
class TestWhichWebhooksHear:
    """Each event reaches only the webhooks subscribed to it; a deleted record sends just its id."""

    def fire(self, setup, event, event_id, verb="updated"):
        from plane.bgtasks.webhook_task import webhook_activity

        with mock.patch("plane.bgtasks.webhook_task.webhook_send_task.delay") as deliver:
            webhook_activity(
                event=event,
                verb=verb,
                field="name",
                old_value="a",
                new_value="b",
                actor_id=str(setup["user"].id),
                slug=setup["issue"].workspace.slug,
                current_site="https://eaglelion.test",
                event_id=str(event_id),
                old_identifier=None,
                new_identifier=None,
            )
        return deliver

    @pytest.mark.django_db
    def test_subscriptions(self, setup):
        issue = setup["issue"]
        sent = self.fire(setup, "issue", issue.id)
        assert [call.kwargs["webhook_id"] for call in sent.call_args_list] == [setup["issues_hook"].id]
        assert sent.call_args.kwargs["event_data"]["name"] == "Hooked"
        assert str(sent.call_args.kwargs["activity"]["actor"]["id"]) == str(setup["user"].id)
        project_sent = self.fire(setup, "project", issue.project_id)
        assert [call.kwargs["webhook_id"] for call in project_sent.call_args_list] == [setup["projects_hook"].id]
        for event in ("module", "cycle", "issue_comment"):
            assert self.fire(setup, event, issue.id).call_count == 0  # nobody listens
        deleted = self.fire(setup, "issue", issue.id, verb="deleted")
        assert deleted.call_args.kwargs["event_data"] == {"id": str(issue.id)}

    @pytest.mark.django_db
    def test_a_record_gone_meanwhile_is_skipped(self, setup):
        from uuid import uuid4

        assert self.fire(setup, "issue", uuid4()).call_count == 0

    @pytest.mark.django_db
    def test_model_data(self, setup):
        from plane.bgtasks.webhook_task import get_model_data

        with pytest.raises(ValueError):
            get_model_data("sprint", setup["issue"].id)
        many = get_model_data("issue", [setup["issue"].id], many=True)
        assert [item["name"] for item in many] == ["Hooked"]
        assert get_model_data("project", setup["issue"].project_id)["identifier"] == "HOK"
