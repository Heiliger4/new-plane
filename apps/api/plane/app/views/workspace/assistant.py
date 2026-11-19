# Python imports
import base64
import json

# Django imports
from django.core.cache import cache
from django.core.handlers.asgi import ASGIRequest
from django.core.serializers.json import DjangoJSONEncoder
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from asgiref.sync import sync_to_async
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import AssistantConversation, AssistantMessage, AssistantRule, Workspace
from plane.utils.ceo_assistant.assistant import AnswerStopped, AssistantUnavailable, answer_events, ask
from plane.utils.ceo_assistant.voice import speak, speakable_text, speech_parts, transcribe
from plane.utils.permissions.decorators import require_feature_permission
from plane.utils.permissions.registry import ASSISTANT_USE

from .. import BaseAPIView

MAX_TURNS = 40
# Griffin's answer as it's written: one JSON event per line (the gzip middleware leaves this type alone)
STREAM_CONTENT_TYPE = "application/x-ndjson"
MAX_TEXT = 4000
MAX_RULE_TEXT = 4000
MAX_CONVERSATIONS = 100
# a long answer is still read in full; this only keeps the endpoint from reading out anything at all
MAX_SPEECH_TEXT = 20000
# a spoken question of a few minutes; the browser stops recording well before this
MAX_AUDIO_BYTES = 10 * 1024 * 1024
# a Stop is remembered long enough to outlast the answer it stops
STOP_CACHE_KEY = "griffin:stop:{user_id}:{request_id}"
STOP_SECONDS = 300


def stop_key(user, request_id):
    """The cache key that marks one of this person's questions as stopped; None without a usable id."""
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 64:
        return None
    return STOP_CACHE_KEY.format(user_id=user.id, request_id=request_id.strip())


def is_marked_stopped(key):
    try:
        return bool(key and cache.get(key))
    except Exception:  # no cache: the answer just runs to the end
        return False


def serialize_conversation(conversation):
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "last_message_at": conversation.last_message_at,
    }


def serialize_rule(rule):
    return {
        "id": str(rule.id),
        "title": rule.title,
        "content": rule.content,
        "is_active": rule.is_active,
        "updated_at": rule.updated_at,
    }


def read_question(request, slug):
    """
    The question being asked and its context: (workspace, conversation or None, turns, question, stop key), or
    (None, a 400 Response) when there is no question. A conversation_id that isn't this person's is a 404.
    """
    workspace = get_object_or_404(Workspace, slug=slug)
    question = request.data.get("question")
    if not isinstance(question, str) or not question.strip():
        return None, Response({"error": "Ask a question."}, status=status.HTTP_400_BAD_REQUEST)
    question = question.strip()[:MAX_TEXT]

    conversation = None
    conversation_id = request.data.get("conversation_id")
    if conversation_id:
        conversation = get_object_or_404(
            AssistantConversation, pk=conversation_id, workspace=workspace, user=request.user
        )
    earlier = (
        list(conversation.messages.order_by("-created_at").values("role", "text")[: MAX_TURNS - 1])[::-1]
        if conversation
        else []
    )
    turns = [{"role": item["role"], "text": item["text"][:MAX_TEXT]} for item in earlier]
    turns.append({"role": "user", "text": question})
    return (workspace, conversation, turns, question, stop_key(request.user, request.data.get("request_id"))), None


def save_answer(user, workspace, conversation, question, answer):
    """Saves the question and its answer (starting the conversation if it's new) and returns the conversation."""
    now = timezone.now()
    if conversation is None:
        conversation = AssistantConversation.objects.create(
            workspace=workspace, user=user, title=question.splitlines()[0][:120], last_message_at=now
        )
    else:
        conversation.last_message_at = now
        conversation.save(update_fields=["last_message_at", "updated_at"])
    AssistantMessage.objects.bulk_create(
        [
            AssistantMessage(conversation=conversation, role="user", text=question),
            AssistantMessage(
                conversation=conversation, role="assistant", text=answer["reply"], model=answer.get("model", "")
            ),
        ]
    )
    return conversation


class CEOAssistantEndpoint(BaseAPIView):
    """
    The C-Suite's AI assistant (Griffin): ask a question about the company's data. Read-only; C-Suite role only.
    Send `question` and, to continue a saved conversation, its `conversation_id`; every answered question is saved.
    A `request_id` lets the asker stop the answer (see CEOAssistantStopEndpoint); a stopped answer isn't saved.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def post(self, request, slug):
        asked, refusal = read_question(request, slug)
        if refusal:
            return refusal
        workspace, conversation, turns, question, key = asked
        try:
            answer = ask(request.user, workspace, turns, is_stopped=lambda: is_marked_stopped(key))
        except AssistantUnavailable as error:
            return Response({"error": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except AnswerStopped:
            return Response({"stopped": True}, status=status.HTTP_200_OK)
        # stopped while the last part of the answer was being written: drop it like the rest
        if is_marked_stopped(key):
            return Response({"stopped": True}, status=status.HTTP_200_OK)

        conversation = save_answer(request.user, workspace, conversation, question, answer)
        return Response(
            {
                "reply": answer["reply"],
                "model": answer.get("model"),
                "queries": answer.get("queries", []),
                "conversation": serialize_conversation(conversation),
            },
            status=status.HTTP_200_OK,
        )


def as_async(iterator):
    """
    A synchronous iterator served to an ASGI server: each next() runs in Django's thread for this request, so the
    pieces go out as they come (Django would otherwise read the whole iterator before sending anything).
    """
    finished = object()
    take = sync_to_async(lambda: next(iterator, finished))

    async def pieces():
        while True:
            piece = await take()
            if piece is finished:
                return
            yield piece

    return pieces()


class CEOAssistantAskStreamEndpoint(BaseAPIView):
    """
    Ask Griffin and see the answer as it's written. Same request as CEOAssistantEndpoint; the response is
    newline-delimited JSON events: {"type": "delta", "text"} pieces of the answer, {"type": "lookup"} while it
    looks something up, {"type": "reset"} when the text so far must be dropped, then one of {"type": "done",
    "reply", "model", "conversation"}, {"type": "stopped"} or {"type": "error", "error"}. The answer is saved
    when it's done, as with the other endpoint; a stopped or broken-off answer isn't.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def post(self, request, slug):
        asked, refusal = read_question(request, slug)
        if refusal:
            return refusal
        workspace, conversation, turns, question, key = asked
        user = request.user

        def events():
            try:
                for event in answer_events(user, workspace, turns, lambda: is_marked_stopped(key), stream=True):
                    if event["type"] != "done":
                        yield event
                        continue
                    # stopped while the last part of the answer was being written: drop it like the rest
                    if is_marked_stopped(key):
                        yield {"type": "stopped"}
                        return
                    answer = event["answer"]
                    saved = save_answer(user, workspace, conversation, question, answer)
                    yield {
                        "type": "done",
                        "reply": answer["reply"],
                        "model": answer.get("model"),
                        "conversation": serialize_conversation(saved),
                    }
            except AssistantUnavailable as error:
                yield {"type": "error", "error": str(error)}
            except AnswerStopped:
                yield {"type": "stopped"}

        lines = (json.dumps(event, cls=DjangoJSONEncoder) + "\n" for event in events())
        is_asgi = isinstance(getattr(request, "_request", request), ASGIRequest)
        response = StreamingHttpResponse(as_async(lines) if is_asgi else lines, content_type=STREAM_CONTENT_TYPE)
        # no proxy or cache may hold the pieces back
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class CEOAssistantStopEndpoint(BaseAPIView):
    """Stop: the answer to the question sent with this `request_id` is given up and not saved."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def post(self, request, slug):
        key = stop_key(request.user, request.data.get("request_id"))
        if key is None:
            return Response({"error": "Say which question to stop."}, status=status.HTTP_400_BAD_REQUEST)
        cache.set(key, True, STOP_SECONDS)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CEOAssistantSpeakEndpoint(BaseAPIView):
    """
    Read aloud: one part of an answer's `text` (its Markdown) said by Gemini's voice. Send `part` (0 first) and
    keep asking for the next while it plays, until `part` reaches `parts`. The audio comes back base64 encoded.
    When Gemini's voice can't read (out of quota, busy), the 503 carries `fallback_parts`: this part and the ones
    after it as plain text, for the browser's own voice.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def post(self, request, slug):
        text = request.data.get("text")
        part = request.data.get("part", 0)
        if not isinstance(text, str) or not text.strip():
            return Response({"error": "Nothing to read aloud."}, status=status.HTTP_400_BAD_REQUEST)
        parts = speech_parts(speakable_text(text[:MAX_SPEECH_TEXT]))
        if not parts:
            return Response({"error": "Nothing to read aloud."}, status=status.HTTP_400_BAD_REQUEST)
        if isinstance(part, bool) or not isinstance(part, int) or not 0 <= part < len(parts):
            return Response({"error": "There's no such part."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            speech = speak(parts[part])
        except AssistantUnavailable as error:
            # the rest of the text, so the browser's own voice can read it instead
            return Response(
                {"error": str(error), "fallback_parts": parts[part:]}, status=status.HTTP_503_SERVICE_UNAVAILABLE
            )
        return Response(
            {
                "part": part,
                "parts": len(parts),
                "mime_type": speech["mime_type"],
                "audio": base64.b64encode(speech["audio"]).decode("ascii"),
            },
            status=status.HTTP_200_OK,
        )


class CEOAssistantTranscribeEndpoint(BaseAPIView):
    """
    Ask by speaking: the recorded question (`audio`, a file) as text, in Amharic, English or both. The text goes back
    to the asker to check before it's sent, so nothing is asked or saved here.
    """

    parser_classes = (MultiPartParser,)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def post(self, request, slug):
        upload = request.FILES.get("audio")
        mime_type = (getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
        if upload is None or not upload.size or not mime_type.startswith("audio/"):
            return Response({"error": "Record your question first."}, status=status.HTTP_400_BAD_REQUEST)
        if upload.size > MAX_AUDIO_BYTES:
            return Response({"error": "That recording is too long."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            text = transcribe(upload.read(), mime_type)
        except AssistantUnavailable as error:
            return Response({"error": str(error)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"text": text}, status=status.HTTP_200_OK)


class CEOAssistantConversationsEndpoint(BaseAPIView):
    """The C-Suite's saved conversations with the assistant, newest first. Each person sees only their own."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def get(self, request, slug):
        conversations = AssistantConversation.objects.filter(workspace__slug=slug, user=request.user)[
            :MAX_CONVERSATIONS
        ]
        return Response([serialize_conversation(item) for item in conversations], status=status.HTTP_200_OK)


class CEOAssistantConversationDetailEndpoint(BaseAPIView):
    """Open, rename or delete one saved conversation."""

    def get_conversation(self, request, slug, conversation_id):
        return get_object_or_404(AssistantConversation, pk=conversation_id, workspace__slug=slug, user=request.user)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def get(self, request, slug, conversation_id):
        conversation = self.get_conversation(request, slug, conversation_id)
        messages = [
            {"id": str(item.id), "role": item.role, "text": item.text, "created_at": item.created_at}
            for item in conversation.messages.all()
        ]
        return Response({**serialize_conversation(conversation), "messages": messages}, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def patch(self, request, slug, conversation_id):
        conversation = self.get_conversation(request, slug, conversation_id)
        title = request.data.get("title")
        if not isinstance(title, str) or not title.strip():
            return Response({"error": "Give the conversation a name."}, status=status.HTTP_400_BAD_REQUEST)
        conversation.title = title.strip()[:120]
        conversation.save(update_fields=["title", "updated_at"])
        return Response(serialize_conversation(conversation), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    @require_feature_permission(ASSISTANT_USE)
    def delete(self, request, slug, conversation_id):
        conversation = self.get_conversation(request, slug, conversation_id)
        conversation.messages.all().delete()
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def clean_rule(data, partial=False):
    """Returns (fields, error) for a knowledge-base rule from request data."""
    fields = {}
    if "title" in data or not partial:
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            return None, "Give the rule a title."
        fields["title"] = title.strip()[:255]
    if "content" in data or not partial:
        content = data.get("content")
        if not isinstance(content, str) or not content.strip():
            return None, "Write what the assistant should know or do."
        if len(content) > MAX_RULE_TEXT:
            return None, f"Keep a rule under {MAX_RULE_TEXT} characters."
        fields["content"] = content.strip()
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            return None, "is_active must be true or false."
        fields["is_active"] = data["is_active"]
    return fields, None


class AssistantRulesEndpoint(BaseAPIView):
    """The assistant's knowledge base: rules and facts workspace admins give it. Active rules shape every answer."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        rules = AssistantRule.objects.filter(workspace__slug=slug)
        return Response([serialize_rule(rule) for rule in rules], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = get_object_or_404(Workspace, slug=slug)
        fields, error = clean_rule(request.data)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        rule = AssistantRule.objects.create(workspace=workspace, **fields)
        return Response(serialize_rule(rule), status=status.HTTP_201_CREATED)


class AssistantRuleDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, rule_id):
        rule = get_object_or_404(AssistantRule, pk=rule_id, workspace__slug=slug)
        fields, error = clean_rule(request.data, partial=True)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        for key, value in fields.items():
            setattr(rule, key, value)
        rule.save()
        return Response(serialize_rule(rule), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, rule_id):
        rule = get_object_or_404(AssistantRule, pk=rule_id, workspace__slug=slug)
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
