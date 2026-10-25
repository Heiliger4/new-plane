"""Work item update emails: batching the notification log and sending one email per work item and person."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core import mail
from django.utils import timezone

from plane.bgtasks.email_notification_task import (
    create_payload,
    process_mention,
    remove_unwanted_characters,
    send_email_notification,
    stack_email_notification,
)
from plane.db.models import EmailNotificationLog, Issue, Project, State, User
from plane.settings.redis import redis_instance


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com",
        username=f"{prefix}_{uid}",
        first_name=prefix.title(),
        display_name=prefix,
    )


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Mail", identifier="MAL", workspace=workspace, created_by=create_user)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
    issue = Issue.objects.create(name="Payment\x07 retry", project=project, state=state)
    receiver = make_user("receiver")
    actor = make_user("actor")
    return {"issue": issue, "receiver": receiver, "actor": actor}


def change(field, old, new, kind="updated"):
    return {
        "issue_activity": {
            "id": str(uuid4()),
            "verb": kind,
            "field": field,
            "old_value": old,
            "new_value": new,
            "activity_time": timezone.now().isoformat() + "Z",
        }
    }


def log(setup, data):
    return EmailNotificationLog.objects.create(
        receiver=setup["receiver"],
        triggered_by=setup["actor"],
        entity_identifier=setup["issue"].id,
        entity_name="issue",
        entity="issue",
        data=data,
    )


@pytest.mark.unit
class TestHelpers:
    def test_control_characters_are_removed_from_subjects(self):
        assert remove_unwanted_characters("CBE-1 Pay\x00ment\x1f") == "CBE-1 Payment"

    def test_payload_groups_values_by_person_and_field(self):
        actor = str(uuid4())
        data = create_payload(
            {actor: [change("priority", "low", "high"), change("priority", "low", "urgent"), {"issue_activity": None}]}
        )
        assert data[actor]["priority"]["old_value"] == ["low"]
        assert data[actor]["priority"]["new_value"] == ["high", "urgent"]
        assert "activity_time" in data[actor]

    @pytest.mark.django_db
    def test_mentions_become_names(self, setup):
        html = f'<p>Hi <mention-component entity_identifier="{setup["actor"].id}"></mention-component></p>'
        assert "@actor" in process_mention(html)


@pytest.mark.unit
class TestBatching:
    @pytest.mark.django_db
    def test_unprocessed_logs_are_grouped_and_marked(self, setup):
        first = log(setup, change("priority", "low", "high"))
        second = log(setup, change("state", "Todo", "Doing"))
        with mock.patch("plane.bgtasks.email_notification_task.send_email_notification.delay") as send:
            stack_email_notification()
        send.assert_called_once()
        kwargs = send.call_args.kwargs
        assert kwargs["receiver_id"] == str(setup["receiver"].id)
        assert sorted(map(str, kwargs["email_notification_ids"])) == sorted([str(first.id), str(second.id)])
        assert EmailNotificationLog.objects.filter(processed_at__isnull=True).count() == 0


@pytest.mark.unit
class TestSending:
    def send(self, setup, data, ids=None):
        send_email_notification(
            issue_id=str(setup["issue"].id),
            notification_data={str(setup["actor"].id): data},
            receiver_id=str(setup["receiver"].id),
            email_notification_ids=ids or [str(uuid4())],
        )

    @pytest.mark.django_db
    def test_one_email_with_the_changes(self, setup):
        redis_instance().set(str(setup["issue"].id), "https://eaglelion.test", ex=60)
        entry = log(setup, {})
        self.send(
            setup,
            [
                change("priority", "low", "high"),
                change("state", "Todo", "Doing"),
                change("comment", "", "<p>Looks good</p>"),
                change(
                    "mention", "", f'<mention-component entity_identifier="{setup["actor"].id}"></mention-component>'
                ),
            ],
            ids=[str(entry.id)],
        )
        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.to == [setup["receiver"].email]
        assert message.subject.startswith(f"MAL-{setup['issue'].sequence_id} Payment")
        assert "\x07" not in message.subject
        html = message.alternatives[0][0]
        assert "Doing" in html and "Looks good" in html
        entry.refresh_from_db()
        assert entry.sent_at is not None

    @pytest.mark.django_db
    def test_nothing_without_the_request_origin(self, setup):
        redis_instance().delete(str(setup["issue"].id))
        self.send(setup, [change("priority", "low", "high")])
        assert mail.outbox == []

    @pytest.mark.django_db
    def test_the_same_batch_is_sent_once(self, setup):
        redis_instance().set(str(setup["issue"].id), "https://eaglelion.test", ex=60)
        ids = [str(uuid4())]
        lock = f"send_email_notif_{setup['issue'].id}_{setup['receiver'].id}_{ids[0]}"
        redis_instance().set(lock, "true", ex=60)
        self.send(setup, [change("priority", "low", "high")], ids=ids)
        assert mail.outbox == []
        redis_instance().delete(lock)

    @pytest.mark.django_db
    def test_a_failing_mail_server_is_logged_not_raised(self, setup):
        redis_instance().set(str(setup["issue"].id), "https://eaglelion.test", ex=60)
        with mock.patch("plane.bgtasks.email_notification_task.EmailMultiAlternatives.send", side_effect=OSError):
            self.send(setup, [change("priority", "low", "high")])
        assert mail.outbox == []

    @pytest.mark.django_db
    def test_unknown_people_or_work_items_are_skipped(self, setup):
        redis_instance().set(str(setup["issue"].id), "https://eaglelion.test", ex=60)
        send_email_notification(
            issue_id=str(setup["issue"].id),
            notification_data={str(setup["actor"].id): [change("priority", "low", "high")]},
            receiver_id=str(uuid4()),
            email_notification_ids=[str(uuid4())],
        )
        assert mail.outbox == []
