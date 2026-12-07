"""
A help desk tracker (Call center): an inbox of tickets in queues with SLA timers, a conversation per ticket (replies to
the caller and internal notes), saved macros and a FAQ. Tickets are the tracker's issues (QaBug).
"""

# Python imports
from datetime import timedelta

# Django imports
from django.db import transaction
from django.db.models import F, Max, Q
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import QaBug, QaDefectStatus, QaFaq, QaMacro, QaOption, QaTicketMessage
from plane.qa.bugs import change_status
from plane.qa.config import ensure_defect_statuses, options_by_key
from plane.qa.workflow import Workflow, require_change, require_set

from .. import BaseAPIView
from .helpers import QaTabAccessMixin, get_qa_project, get_tracker, serialize_status

# a ticket in these status kinds is solved: its timers stop
SOLVED_KINDS = (QaDefectStatus.Kind.PASSED, QaDefectStatus.Kind.CLOSED)
QUEUES = ("open", "unassigned", "mine", "urgent", "breaching", "solved", "all")
# a timer turns amber when this share of its time is left, or an hour, whichever is less
WARN_SHARE = 0.25
MAX_TICKETS = 300


def helpdesk_tracker(project, request, value=None):
    tracker = get_tracker(project, request, value)
    if not tracker.is_helpdesk:
        raise NotFound(f"{tracker.name} is not a help desk. Turn it on in the workspace settings.")
    return tracker


def is_solved(bug):
    return bool(bug.status_id) and bug.status.kind in SOLVED_KINDS


def ticket_sla(bug, now=None):
    """
    The ticket's timers by its tracker's SLA for its priority: {first_response_due, resolve_due, due_at, state}.
    state: "met" (solved or nothing pending), "ok", "warn" (little time left) or "breached"; None without an SLA.
    """
    now = now or timezone.now()
    times = (bug.tracker.sla or {}).get(bug.priority) or {}
    first = (
        bug.created_at + timedelta(minutes=times["first_response"])
        if times.get("first_response") and bug.first_response_at is None
        else None
    )
    resolve = bug.created_at + timedelta(minutes=times["resolve"]) if times.get("resolve") else None
    solved = is_solved(bug)
    if not times:
        return {"first_response_due": None, "resolve_due": None, "due_at": None, "state": None}
    pending = (
        []
        if solved
        else [
            (due, minutes)
            for due, minutes in ((first, times.get("first_response")), (resolve, times.get("resolve")))
            if due
        ]
    )
    if not pending:
        return {"first_response_due": first, "resolve_due": resolve, "due_at": None, "state": "met"}
    due_at, minutes = min(pending, key=lambda item: item[0])
    left = (due_at - now).total_seconds() / 60
    state = "breached" if left < 0 else "warn" if left <= min(60, minutes * WARN_SHARE) else "ok"
    return {"first_response_due": first, "resolve_due": resolve, "due_at": due_at, "state": state}


def ticket_queryset(project, tracker):
    return (
        QaBug.objects.filter(project=project, tracker=tracker)
        .select_related("status", "tracker")
        .prefetch_related("assignees")
        .order_by("-created_at")
    )


def in_queue(bug, queue, user, sla, urgent_keys):
    if queue == "all":
        return True
    if queue == "solved":
        return is_solved(bug)
    if is_solved(bug):
        return False
    if queue == "unassigned":
        return not bug.assignees.all()
    if queue == "mine":
        return any(person.id == user.id for person in bug.assignees.all())
    if queue == "urgent":
        return bug.priority in urgent_keys
    if queue == "breaching":
        return sla["state"] in ("warn", "breached")
    return True


def serialize_ticket(bug, sla):
    return {
        "id": str(bug.id),
        "key": f"{bug.tracker.prefix}-{bug.number}",
        "title": bug.title,
        "priority": bug.priority,
        "status": serialize_status(bug.status),
        "solved": is_solved(bug),
        "assignee_ids": [str(person.id) for person in bug.assignees.all()],
        "caller_name": bug.caller_name,
        "caller_channel": bug.caller_channel,
        "caller_phone": bug.caller_phone,
        "replied": bug.first_response_at is not None,
        "created_at": bug.created_at,
        "updated_at": bug.updated_at,
        "sla": sla,
    }


def serialize_message(message):
    return {
        "id": str(message.id),
        "kind": message.kind,
        "body": message.body,
        "created_at": message.created_at,
        "created_by_id": str(message.created_by_id) if message.created_by_id else None,
    }


class QaInboxEndpoint(QaTabAccessMixin, BaseAPIView):
    """The help desk's tickets in one queue (?queue=), newest first, with every queue's count."""

    qa_view_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        queue = request.query_params.get("queue") or "open"
        if queue not in QUEUES:
            return Response({"queue": [f"Choose one of {', '.join(QUEUES)}."]}, status=status.HTTP_400_BAD_REQUEST)
        # the most urgent priority (the first in the tracker's list)
        priorities = list(options_by_key(tracker, QaOption.Kind.PRIORITY))
        urgent_keys = set(priorities[:1])
        now = timezone.now()
        rows = [(bug, ticket_sla(bug, now)) for bug in ticket_queryset(project, tracker)]
        counts = {
            name: sum(1 for bug, sla in rows if in_queue(bug, name, request.user, sla, urgent_keys)) for name in QUEUES
        }
        tickets = [
            serialize_ticket(bug, sla) for bug, sla in rows if in_queue(bug, queue, request.user, sla, urgent_keys)
        ]
        if queue not in ("solved", "all"):
            # the soonest due first; those without a timer after
            tickets.sort(key=lambda row: (row["sla"]["due_at"] is None, row["sla"]["due_at"] or now))
        return Response({"counts": counts, "tickets": tickets[:MAX_TICKETS]})


class QaTicketEndpoint(QaTabAccessMixin, BaseAPIView):
    """
    One ticket's conversation, timers and the caller's other tickets (same phone or account). POST adds a reply or an
    internal note ({kind, body, macro_id?}); a macro also sets its status and priority on the ticket. The first reply
    stops the first-response timer.
    """

    qa_view_tab = "issues"
    qa_edit_tab = "issues"

    def _ticket(self, project, bug_id):
        bug = QaBug.objects.filter(project=project, pk=bug_id).select_related("status", "tracker").first()
        if bug is None or not bug.tracker.is_helpdesk:
            raise NotFound("Ticket not found.")
        return bug

    def _detail(self, project, bug):
        caller = Q()
        if bug.caller_phone:
            caller |= Q(caller_phone=bug.caller_phone)
        if bug.caller_account:
            caller |= Q(caller_account=bug.caller_account)
        past = (
            QaBug.objects.filter(caller, project=project, tracker=bug.tracker)
            .exclude(pk=bug.pk)
            .select_related("status")
            if caller
            else QaBug.objects.none()
        )
        return {
            "messages": [serialize_message(m) for m in bug.messages.all()],
            "sla": ticket_sla(bug),
            "solved": is_solved(bug),
            "caller_tickets": [
                {
                    "id": str(other.id),
                    "key": f"{bug.tracker.prefix}-{other.number}",
                    "title": other.title,
                    "status": serialize_status(other.status),
                    "created_at": other.created_at,
                }
                for other in past.order_by("-created_at")[:10]
            ],
        }

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, bug_id):
        project = get_qa_project(slug, project_id)
        return Response(self._detail(project, self._ticket(project, bug_id)))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, bug_id):
        project = get_qa_project(slug, project_id)
        bug = self._ticket(project, bug_id)
        kind = request.data.get("kind") or QaTicketMessage.Kind.REPLY
        if kind not in QaTicketMessage.Kind.values:
            return Response({"kind": ["Send a reply or a note."]}, status=status.HTTP_400_BAD_REQUEST)
        body = str(request.data.get("body") or "").strip()[:20000]
        macro = None
        if request.data.get("macro_id"):
            macro = (
                QaMacro.objects.filter(tracker=bug.tracker, pk=request.data["macro_id"])
                .select_related("status")
                .first()
            )
            if macro is None:
                return Response({"macro_id": ["Choose one of the help desk's macros."]}, status=400)
        if not body and macro is None:
            return Response({"body": ["Write something to send."]}, status=status.HTTP_400_BAD_REQUEST)
        # a macro's status follows the tracker's workflow like any other move
        workflow = Workflow(project, request.user)
        new_status = macro.status if macro and macro.status_id and macro.status_id != bug.status_id else None
        if new_status is not None:
            require_change(workflow, bug.status)
            require_set(workflow, new_status)
        with transaction.atomic():
            if body:
                QaTicketMessage.objects.create(
                    project=project,
                    workspace_id=project.workspace_id,
                    bug=bug,
                    kind=kind,
                    body=body,
                    created_by=request.user,
                )
            fields = ["updated_at"]
            if body and kind == QaTicketMessage.Kind.REPLY and bug.first_response_at is None:
                bug.first_response_at = timezone.now()
                fields.append("first_response_at")
            if macro and macro.priority and macro.priority != bug.priority:
                bug.priority = macro.priority
                fields.append("priority")
            bug.updated_by = request.user
            bug.save(update_fields=[*fields, "updated_by"])
            if new_status is not None:
                change_status(bug, new_status, request.user, f"Macro: {macro.name}")
        bug = self._ticket(project, bug.pk)
        return Response(self._detail(project, bug), status=status.HTTP_201_CREATED)


def serialize_macro(macro):
    return {
        "id": str(macro.id),
        "name": macro.name,
        "kind": macro.kind,
        "body": macro.body,
        "status_id": str(macro.status_id) if macro.status_id else None,
        "priority": macro.priority,
        "sort_order": macro.sort_order,
    }


def clean_macro(tracker, data, partial=False):
    """The macro's fields from the body, checked: (fields, None) or (None, an error dict)."""
    fields = {}
    if "name" in data or not partial:
        name = " ".join(str(data.get("name") or "").split())[:100]
        if not name:
            return None, {"name": ["Give the macro a name."]}
        fields["name"] = name
    if "kind" in data:
        if data["kind"] not in QaTicketMessage.Kind.values:
            return None, {"kind": ["Send a reply or a note."]}
        fields["kind"] = data["kind"]
    if "body" in data:
        fields["body"] = str(data.get("body") or "")[:20000]
    if "status_id" in data:
        fields["status"] = None
        if data["status_id"]:
            fields["status"] = QaDefectStatus.objects.filter(tracker=tracker, pk=data["status_id"]).first()
            if fields["status"] is None:
                return None, {"status_id": ["Choose one of the tracker's statuses."]}
    if "priority" in data:
        priority = str(data.get("priority") or "")
        if priority and priority not in options_by_key(tracker, QaOption.Kind.PRIORITY):
            return None, {"priority": ["Choose one of the tracker's priorities."]}
        fields["priority"] = priority
    return fields, None


class QaMacroEndpoint(QaTabAccessMixin, BaseAPIView):
    """The help desk's macros (?tracker=): saved replies that also set a status and a priority."""

    qa_view_tab = "issues"
    qa_edit_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        ensure_defect_statuses(tracker)
        return Response([serialize_macro(m) for m in QaMacro.objects.filter(tracker=tracker)])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        fields, error = clean_macro(tracker, request.data)
        if error:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        last = QaMacro.objects.filter(tracker=tracker).aggregate(m=Max("sort_order"))["m"] or 0
        macro = QaMacro.objects.create(
            workspace_id=project.workspace_id,
            tracker=tracker,
            sort_order=last + 1000,
            created_by=request.user,
            **fields,
        )
        return Response(serialize_macro(macro), status=status.HTTP_201_CREATED)


class QaMacroDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "issues"

    def _macro(self, project, request, macro_id):
        tracker = helpdesk_tracker(project, request)
        macro = QaMacro.objects.filter(tracker=tracker, pk=macro_id).first()
        if macro is None:
            raise NotFound("Macro not found.")
        return tracker, macro

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, macro_id):
        project = get_qa_project(slug, project_id)
        tracker, macro = self._macro(project, request, macro_id)
        fields, error = clean_macro(tracker, request.data, partial=True)
        if error:
            return Response(error, status=status.HTTP_400_BAD_REQUEST)
        for key, value in fields.items():
            setattr(macro, key, value)
        macro.updated_by = request.user
        macro.save()
        return Response(serialize_macro(macro))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, macro_id):
        project = get_qa_project(slug, project_id)
        _, macro = self._macro(project, request, macro_id)
        macro.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def serialize_faq(faq):
    return {
        "id": str(faq.id),
        "question": faq.question,
        "answer": faq.answer,
        "topic": faq.topic,
        "use_count": faq.use_count,
        "sort_order": faq.sort_order,
        "updated_at": faq.updated_at,
    }


def clean_topic(value):
    return " ".join(str(value or "").split())[:64]


class QaFaqEndpoint(QaTabAccessMixin, BaseAPIView):
    """The help desk's FAQ in this project (?tracker=)."""

    qa_view_tab = "issues"
    qa_edit_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        return Response([serialize_faq(f) for f in QaFaq.objects.filter(project=project, tracker=tracker)])

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        question = " ".join(str(request.data.get("question") or "").split())[:500]
        if not question:
            return Response({"question": ["Write the question."]}, status=status.HTTP_400_BAD_REQUEST)
        last = QaFaq.objects.filter(project=project, tracker=tracker).aggregate(m=Max("sort_order"))["m"] or 0
        faq = QaFaq.objects.create(
            project=project,
            workspace_id=project.workspace_id,
            tracker=tracker,
            question=question,
            answer=str(request.data.get("answer") or "")[:20000],
            topic=clean_topic(request.data.get("topic")),
            sort_order=last + 1000,
            created_by=request.user,
        )
        return Response(serialize_faq(faq), status=status.HTTP_201_CREATED)


class QaFaqDetailEndpoint(QaTabAccessMixin, BaseAPIView):
    qa_edit_tab = "issues"

    def _faq(self, project, request, faq_id):
        tracker = helpdesk_tracker(project, request)
        faq = QaFaq.objects.filter(project=project, tracker=tracker, pk=faq_id).first()
        if faq is None:
            raise NotFound("Question not found.")
        return faq

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def patch(self, request, slug, project_id, faq_id):
        project = get_qa_project(slug, project_id)
        faq = self._faq(project, request, faq_id)
        if "question" in request.data:
            question = " ".join(str(request.data.get("question") or "").split())[:500]
            if not question:
                return Response({"question": ["Write the question."]}, status=status.HTTP_400_BAD_REQUEST)
            faq.question = question
        if "answer" in request.data:
            faq.answer = str(request.data.get("answer") or "")[:20000]
        if "topic" in request.data:
            faq.topic = clean_topic(request.data.get("topic"))
        faq.updated_by = request.user
        faq.save()
        return Response(serialize_faq(faq))

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def delete(self, request, slug, project_id, faq_id):
        project = get_qa_project(slug, project_id)
        self._faq(project, request, faq_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _faq_list(project, tracker):
    return [serialize_faq(f) for f in QaFaq.objects.filter(project=project, tracker=tracker)]


class QaFaqOrderEndpoint(QaTabAccessMixin, BaseAPIView):
    """Put the FAQ in a new order: {"ids": [every question's id, in order]}."""

    qa_edit_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        items = {str(f.id): f for f in QaFaq.objects.filter(project=project, tracker=tracker)}
        ids = [str(i) for i in request.data.get("ids") or []] if isinstance(request.data.get("ids"), list) else []
        if len(ids) != len(set(ids)) or set(ids) != set(items):
            return Response({"ids": ["Send every question once."]}, status=status.HTTP_400_BAD_REQUEST)
        for index, faq_id in enumerate(ids):
            items[faq_id].sort_order = (index + 1) * 1000
        QaFaq.objects.bulk_update(items.values(), ["sort_order"])
        return Response(_faq_list(project, tracker))


class QaFaqTopicEndpoint(QaTabAccessMixin, BaseAPIView):
    """Rename a topic on every question in it: {"from": "Card", "to": "Cards"}; an empty "to" moves them to Other."""

    qa_edit_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        old = clean_topic(request.data.get("from"))
        if not old:
            return Response({"from": ["Choose the topic to rename."]}, status=status.HTTP_400_BAD_REQUEST)
        QaFaq.objects.filter(project=project, tracker=tracker, topic=old).update(
            topic=clean_topic(request.data.get("to")), updated_by=request.user
        )
        return Response(_faq_list(project, tracker))


class QaFaqUsedEndpoint(QaTabAccessMixin, BaseAPIView):
    """An agent put this answer in a reply: count it."""

    qa_edit_tab = "issues"

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, faq_id):
        project = get_qa_project(slug, project_id)
        tracker = helpdesk_tracker(project, request)
        if not QaFaq.objects.filter(project=project, tracker=tracker, pk=faq_id).update(use_count=F("use_count") + 1):
            raise NotFound("Question not found.")
        return Response(status=status.HTTP_204_NO_CONTENT)
