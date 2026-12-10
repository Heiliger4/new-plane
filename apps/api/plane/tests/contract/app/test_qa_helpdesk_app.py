"""A help desk tracker (Call center): inbox queues with SLA timers, the ticket conversation, macros and the FAQ."""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, QaBug, QaProjectSettings, User, WorkspaceMember
from plane.qa.config import ensure_defect_statuses, ensure_trackers


@pytest.fixture(autouse=True)
def quiet_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.bgtasks.time_tracking_signals.enqueue"),
    ):
        yield


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", first_name=prefix)


@pytest.fixture
def desk(db, workspace, create_user):
    """A project using the Call center tracker, with an agent."""
    project = Project.objects.create(
        name="Contact", identifier="CON", workspace=workspace, created_by=create_user, qa_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    tracker = next(t for t in ensure_trackers(workspace.id) if t.key == "call_center")
    QaProjectSettings.objects.create(project=project).trackers.add(tracker)
    agent = make_user("agent")
    WorkspaceMember.objects.create(workspace=workspace, member=agent, role=15)
    ProjectMember.objects.create(project=project, member=agent, role=15, is_active=True)
    return {"project": project, "tracker": tracker, "agent": agent}


def url(workspace, desk, suffix):
    return f"/api/workspaces/{workspace.slug}/projects/{desk['project'].id}/qa/{suffix}"


def new_ticket(client, workspace, desk, **fields):
    body = {"tracker_id": str(desk["tracker"].id), "name": "Card blocked", "priority": "urgent", **fields}
    made = client.post(url(workspace, desk, "bugs/"), body, format="json")
    assert made.status_code == 201, made.data
    return made.data


@pytest.mark.contract
class TestHelpdesk:
    @pytest.mark.django_db
    def test_call_center_is_a_helpdesk_with_sla(self, desk):
        assert desk["tracker"].is_helpdesk and desk["tracker"].sla["urgent"]["first_response"] == 15

    @pytest.mark.django_db
    def test_queues_timers_and_conversation(self, session_client, workspace, desk, create_user):
        tracker = desk["tracker"]
        ticket = new_ticket(
            session_client, workspace, desk, caller_name="Abebe", caller_phone="0911", caller_channel="phone"
        )
        assert ticket["caller_name"] == "Abebe" and ticket["first_response_at"] is None
        inbox = url(workspace, desk, f"helpdesk/inbox/?tracker={tracker.id}")
        data = session_client.get(inbox).data
        assert data["counts"]["open"] == 1 and data["counts"]["unassigned"] == 1 and data["counts"]["urgent"] == 1
        assert data["tickets"][0]["sla"]["state"] == "ok"

        # past its first-response time it is breaching
        QaBug.objects.filter(pk=ticket["id"]).update(created_at=timezone.now() - timedelta(minutes=30))
        data = session_client.get(f"{inbox}&queue=breaching").data
        assert [t["id"] for t in data["tickets"]] == [ticket["id"]] and data["tickets"][0]["sla"]["state"] == "breached"

        # a note doesn't stop the first-response timer; a reply does
        thread = url(workspace, desk, f"helpdesk/tickets/{ticket['id']}/")
        noted = session_client.post(thread, {"kind": "note", "body": "Checked core banking"}, format="json")
        assert noted.status_code == 201 and QaBug.objects.get(pk=ticket["id"]).first_response_at is None
        replied = session_client.post(thread, {"kind": "reply", "body": "We are on it"}, format="json")
        assert [m["kind"] for m in replied.data["messages"]] == ["note", "reply"]
        assert QaBug.objects.get(pk=ticket["id"]).first_response_at is not None

        # the caller's other tickets, by phone
        other = new_ticket(session_client, workspace, desk, name="OTP not sent", caller_phone="0911")
        detail = session_client.get(url(workspace, desk, f"helpdesk/tickets/{other['id']}/")).data
        assert [t["id"] for t in detail["caller_tickets"]] == [ticket["id"]]

    @pytest.mark.django_db
    def test_a_macro_replies_and_sets_status_and_priority(self, session_client, workspace, desk):
        tracker = desk["tracker"]
        closed = next(s for s in ensure_defect_statuses(tracker) if s.kind == "passed")
        macros = url(workspace, desk, f"helpdesk/macros/?tracker={tracker.id}")
        made = session_client.post(
            macros,
            {"name": "Solved", "body": "Your card works again.", "status_id": str(closed.id), "priority": "low"},
            format="json",
        )
        assert made.status_code == 201, made.data
        assert session_client.post(macros, {"name": "", "body": "x"}, format="json").status_code == 400
        ticket = new_ticket(session_client, workspace, desk)
        sent = session_client.post(
            url(workspace, desk, f"helpdesk/tickets/{ticket['id']}/"),
            {"kind": "reply", "body": "Your card works again.", "macro_id": made.data["id"]},
            format="json",
        )
        assert sent.status_code == 201, sent.data
        bug = QaBug.objects.get(pk=ticket["id"])
        assert bug.status_id == closed.id and bug.priority == "low" and sent.data["solved"] is True
        solved = session_client.get(url(workspace, desk, f"helpdesk/inbox/?tracker={tracker.id}&queue=solved")).data
        assert [t["id"] for t in solved["tickets"]] == [ticket["id"]]
        # every ticket, solved or not, for the Tickets list; a reply was sent
        every = session_client.get(url(workspace, desk, f"helpdesk/inbox/?tracker={tracker.id}&queue=all")).data
        assert every["counts"]["all"] == 1 and every["tickets"][0]["replied"] is True

    @pytest.mark.django_db
    def test_faq(self, session_client, workspace, desk):
        faq = url(workspace, desk, f"helpdesk/faq/?tracker={desk['tracker'].id}")
        made = session_client.post(faq, {"question": "How do I reset my PIN?", "answer": "Dial *889#."}, format="json")
        assert made.status_code == 201
        detail = url(workspace, desk, f"helpdesk/faq/{made.data['id']}/?tracker={desk['tracker'].id}")
        assert session_client.patch(detail, {"answer": "Dial *889# and choose 3."}, format="json").status_code == 200
        assert [f["answer"] for f in session_client.get(faq).data] == ["Dial *889# and choose 3."]
        assert client_for(desk["agent"]).get(faq).status_code == 200
        assert session_client.delete(detail).status_code == 204

    @pytest.mark.django_db
    def test_faq_topics_order_and_use(self, session_client, workspace, desk):
        tracker = f"?tracker={desk['tracker'].id}"
        faq = url(workspace, desk, f"helpdesk/faq/{tracker}")
        pin = session_client.post(
            faq, {"question": "Reset PIN?", "answer": "Dial *889#.", "topic": " PIN "}, format="json"
        )
        card = session_client.post(
            faq, {"question": "Card blocked?", "answer": "Call us.", "topic": "Card"}, format="json"
        )
        assert pin.data["topic"] == "PIN" and pin.data["use_count"] == 0

        # drag: card first
        order = url(workspace, desk, f"helpdesk/faq/order/{tracker}")
        ids = [card.data["id"], pin.data["id"]]
        assert [f["id"] for f in session_client.post(order, {"ids": ids}, format="json").data] == ids
        assert session_client.post(order, {"ids": ids[:1]}, format="json").status_code == 400

        # rename a topic on all its questions
        topics = url(workspace, desk, f"helpdesk/faq/topics/{tracker}")
        renamed = session_client.post(topics, {"from": "Card", "to": "Cards"}, format="json").data
        assert {f["question"]: f["topic"] for f in renamed} == {"Card blocked?": "Cards", "Reset PIN?": "PIN"}

        # put in a reply twice
        used = url(workspace, desk, f"helpdesk/faq/{pin.data['id']}/used/{tracker}")
        assert session_client.post(used, {}, format="json").status_code == 204
        session_client.post(used, {}, format="json")
        assert next(f for f in session_client.get(faq).data if f["id"] == pin.data["id"])["use_count"] == 2

    @pytest.mark.django_db
    def test_not_for_other_trackers(self, session_client, workspace, desk):
        qa = next(t for t in ensure_trackers(workspace.id) if t.key == "qa")
        QaProjectSettings.objects.get(project=desk["project"]).trackers.add(qa)
        assert session_client.get(url(workspace, desk, f"helpdesk/inbox/?tracker={qa.id}")).status_code == 404
