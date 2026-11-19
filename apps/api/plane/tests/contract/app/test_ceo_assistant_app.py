"""The C-Suite role and the C-Suite's read-only AI assistant."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.db import DatabaseError
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import AssistantConversation, AssistantRule, Issue, Project, State, User, WorkspaceMember
from plane.utils.ceo_assistant import readonly
from plane.utils.permissions.access import ensure_roles, has_permission
from plane.utils.permissions.registry import ASSISTANT_USE


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


@pytest.fixture(autouse=True)
def fresh_models():
    """Models rested by one test (out of quota, timing out) must not be skipped in the next."""
    from plane.utils.ceo_assistant.assistant import MODELS, REST_CACHE_KEY

    keys = [REST_CACHE_KEY.format(model=model) for model in MODELS]
    cache.delete_many(keys)
    yield
    cache.delete_many(keys)


def make_member(workspace, prefix, role=15, custom_role=None):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, custom_role=custom_role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def ceo(db, workspace):
    role = next(role for role in ensure_roles(workspace.id) if role.key == "ceo")
    return make_member(workspace, "ceo", role=20, custom_role=role)


def gemini_reply(parts):
    response = mock.Mock(status_code=200)
    response.json.return_value = {"candidates": [{"content": {"role": "model", "parts": parts}}]}
    return response


@pytest.mark.contract
class TestCEORole:
    @pytest.mark.django_db
    def test_ceo_is_an_admin_with_the_assistant_and_admins_are_not(self, workspace, ceo):
        roles = {role.key: role for role in ensure_roles(workspace.id)}
        assert roles["ceo"].base_role == 20 and roles["ceo"].is_system
        assert has_permission(ceo, ASSISTANT_USE, workspace_id=workspace.id)
        # the C-Suite has everything an admin has
        assert has_permission(ceo, "roles.manage", workspace_id=workspace.id)
        admin = make_member(workspace, "admin", role=20)
        assert not has_permission(admin, ASSISTANT_USE, workspace_id=workspace.id)

    @pytest.mark.django_db
    def test_a_super_admin_who_administers_the_workspace_holds_every_permission(self, workspace):
        from django.utils import timezone

        from plane.license.models import Instance, InstanceAdmin
        from plane.utils.permissions.access import users_with_permission

        instance = Instance.objects.first() or Instance.objects.create(
            instance_name="Test",
            instance_id=uuid4().hex,
            current_version="1.0.0",
            last_checked_at=timezone.now(),
            is_setup_done=True,
        )
        super_admin = make_member(workspace, "superadmin", role=20)
        InstanceAdmin.objects.create(instance=instance, user=super_admin, role=20)
        assert has_permission(super_admin, ASSISTANT_USE, workspace_id=workspace.id)
        assert super_admin.id in users_with_permission(workspace.id, ASSISTANT_USE)

        # only in workspaces they administer: as a member somewhere they have that role's permissions
        WorkspaceMember.objects.filter(workspace=workspace, member=super_admin).update(role=15)
        assert not has_permission(super_admin, ASSISTANT_USE, workspace_id=workspace.id)
        # and an ordinary admin still doesn't get the C-Suite's assistant
        admin = make_member(workspace, "admin", role=20)
        assert not has_permission(admin, ASSISTANT_USE, workspace_id=workspace.id)

    @pytest.mark.django_db
    def test_no_other_role_can_be_given_the_assistant(self, session_client, workspace):
        url = f"/api/workspaces/{workspace.slug}/roles/"
        response = session_client.post(
            url, {"name": "Chief of staff", "base_role": 20, "permissions": [ASSISTANT_USE]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        director = next(role for role in ensure_roles(workspace.id) if role.key == "director")
        response = session_client.patch(f"{url}{director.id}/", {"permissions": [ASSISTANT_USE]}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestReadOnlyAccess:
    @pytest.mark.django_db
    def test_only_plain_reads_get_through(self, workspace):
        for sql in (
            "UPDATE issues SET name = 'x'",
            "WITH gone AS (DELETE FROM issues RETURNING id) SELECT * FROM gone",
            "SELECT 1; DROP TABLE issues",
            "SELECT 1 -- hidden",
            "SELECT password FROM users",
            "SELECT * FROM api_tokens",
            "SELECT pg_sleep(10)",
            "SELECT set_config('default_transaction_read_only', 'off', false)",
        ):
            with pytest.raises(readonly.QueryRefused):
                readonly.run_readonly_query(sql, workspace.id)
        # a word inside a string value isn't a keyword
        assert readonly.run_readonly_query("SELECT 'update' AS word", workspace.id)["rows"] == [["update"]]

    @pytest.mark.django_db
    def test_the_database_itself_refuses_writes(self, workspace, create_user):
        project = Project.objects.create(name="P", identifier="RO", workspace=workspace, created_by=create_user)
        state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted")
        Issue.objects.create(name="Keep me", project=project, state=state)
        # even if a write slipped past the checks, the read-only transaction stops it
        with mock.patch.object(readonly, "check_query", side_effect=lambda sql: sql):
            with pytest.raises(DatabaseError):
                readonly.run_readonly_query("UPDATE issues SET name = 'changed'", workspace.id)
        assert Issue.objects.filter(name="Keep me").exists()

    @pytest.mark.django_db
    def test_secret_columns_never_come_back(self, workspace, create_user):
        result = readonly.run_readonly_query("SELECT * FROM users LIMIT 1", workspace.id)
        assert "password" not in result["columns"] and "email" in result["columns"]
        assert "api_tokens" not in {table["table"] for table in readonly.list_tables()}
        assert "password" not in {column["column"] for column in readonly.describe_table("users")}


@pytest.mark.contract
class TestAssistantWorkspaceIsolation:
    @pytest.mark.django_db
    def test_queries_only_see_this_workspaces_data(self, workspace, create_user):
        from plane.db.models import Workspace

        other_owner = make_member(workspace, "x")  # a member here, owner elsewhere
        other = Workspace.objects.create(name="Other Co", slug=f"other-{uuid4().hex[:6]}", owner=other_owner)
        stranger = User.objects.create(email=f"s-{uuid4().hex[:6]}@example.com", username=uuid4().hex)
        WorkspaceMember.objects.create(workspace=other, member=stranger, role=15)
        for ws, label in ((workspace, "Ours"), (other, "Theirs")):
            project = Project.objects.create(
                name=label, identifier=label[:3].upper(), workspace=ws, created_by=create_user
            )
            state = State.objects.create(name="Todo", project=project, workspace=ws, group="unstarted")
            Issue.objects.create(name=f"{label} task", project=project, state=state)

        names = {row[0] for row in readonly.run_readonly_query("SELECT i.name FROM issues i", workspace.id)["rows"]}
        assert names == {"Ours task"}
        workspaces = readonly.run_readonly_query("SELECT w.name FROM workspaces w", workspace.id)["rows"]
        assert workspaces == [[workspace.name]]
        emails = {row[0] for row in readonly.run_readonly_query("SELECT u.email FROM users u", workspace.id)["rows"]}
        assert stranger.email not in emails and create_user.email in emails
        # joins and subqueries see the same limited tables
        joined = readonly.run_readonly_query(
            "SELECT p.name, count(*) FROM issues i JOIN projects p ON p.id = i.project_id GROUP BY p.name", workspace.id
        )["rows"]
        assert joined == [["Ours", 1]]

    @pytest.mark.django_db
    def test_schema_names_and_tables_without_a_workspace_are_refused(self, workspace):
        for sql in ("SELECT i.name FROM public.issues i", "SELECT i.instance_name FROM instances i"):
            with pytest.raises(readonly.QueryRefused):
                readonly.run_readonly_query(sql, workspace.id)
        tables = {table["table"] for table in readonly.list_tables()}
        assert "issues" in tables and "instances" not in tables and "user_two_factors" not in tables
        assert all(set(table) == {"table"} for table in readonly.list_tables())


@pytest.mark.contract
class TestAssistantEndpoint:
    def url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/assistant/ask/"

    @pytest.mark.django_db
    def test_only_the_ceo_can_ask(self, workspace, session_client):
        payload = {"question": "How many projects?"}
        # the workspace owner is an admin, not the C-Suite
        assert session_client.post(self.url(workspace), payload, format="json").status_code == 403
        member = make_member(workspace, "member")
        assert client_for(member).post(self.url(workspace), payload, format="json").status_code == 403

    @pytest.mark.django_db
    def test_the_ceo_gets_an_answer_from_the_data(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        replies = [
            gemini_reply(
                [{"functionCall": {"name": "run_query", "args": {"sql": "SELECT count(*) AS n FROM workspaces"}}}]
            ),
            gemini_reply([{"text": "You have 1 workspace."}]),
        ]
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", side_effect=replies) as post:
            response = client_for(ceo).post(self.url(workspace), {"question": "How many workspaces?"}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["reply"] == "You have 1 workspace."
        assert response.data["queries"][0]["row_count"] == 1
        # the query result went back to the model as a function response
        second_call = post.call_args_list[1].kwargs["json"]["contents"]
        assert second_call[-1]["parts"][0]["functionResponse"]["response"]["rows"] == [[1]]

    @pytest.mark.django_db
    def test_without_a_key_it_says_so(self, workspace, ceo, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        response = client_for(ceo).post(self.url(workspace), {"question": "Hi"}, format="json")
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE


@pytest.mark.contract
class TestGeminiResilience:
    @pytest.mark.django_db
    def test_a_busy_model_is_retried_then_another_is_used(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        busy = mock.Mock(status_code=503, text="overloaded")
        replies = [busy, busy, gemini_reply([{"text": "Here you go."}])]
        with (
            mock.patch("plane.utils.ceo_assistant.assistant.requests.post", side_effect=replies) as post,
            mock.patch("plane.utils.ceo_assistant.assistant.time.sleep"),
        ):
            response = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/",
                {"question": "Hi"},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["reply"] == "Here you go."
        models = [call.args[0].split("/models/")[1].split(":")[0] for call in post.call_args_list]
        # fastest model first, one retry, then the next model
        assert models == ["gemini-3.5-flash", "gemini-3.5-flash", "gemini-3-flash-preview"]

    @pytest.mark.django_db
    def test_a_rate_limited_model_hands_over_mid_answer(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        lookup = gemini_reply(
            [{"functionCall": {"name": "run_query", "args": {"sql": "SELECT 1 AS n"}}, "thoughtSignature": "sig"}]
        )
        limited = mock.Mock(status_code=429, text="quota")
        replies = [lookup, limited, gemini_reply([{"text": "It's 1."}])]
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", side_effect=replies) as post:
            response = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/",
                {"question": "What is 1?"},
                format="json",
            )
        assert response.status_code == status.HTTP_200_OK
        assert response.data["reply"] == "It's 1." and response.data["model"] == "gemini-3-flash-preview"
        # a 429 isn't retried on the same model, and the new model gets the lookup as plain text
        handed_over = post.call_args_list[2].kwargs["json"]["contents"]
        parts = [part for content in handed_over for part in content["parts"]]
        assert all("functionCall" not in part and "functionResponse" not in part for part in parts)
        assert any("SELECT 1 AS n" in part.get("text", "") for part in parts)

    @pytest.mark.django_db
    def test_a_bad_key_is_not_retried(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", return_value=mock.Mock(status_code=403, text="no")
        ) as post:
            response = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/",
                {"question": "Hi"},
                format="json",
            )
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert post.call_count == 1


@pytest.mark.contract
class TestSavedConversations:
    @pytest.mark.django_db
    def test_answers_are_saved_and_a_conversation_can_continue(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        url = f"/api/workspaces/{workspace.slug}/assistant/"
        client = client_for(ceo)
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post",
            side_effect=[gemini_reply([{"text": "Three projects."}]), gemini_reply([{"text": "Two are late."}])],
        ) as post:
            first = client.post(f"{url}ask/", {"question": "How many projects?"}, format="json")
            conversation_id = first.data["conversation"]["id"]
            second = client.post(
                f"{url}ask/", {"question": "Which are late?", "conversation_id": conversation_id}, format="json"
            )
        assert second.data["conversation"]["id"] == conversation_id
        # the follow-up was sent with the earlier question and answer
        texts = [
            part["text"] for content in post.call_args_list[1].kwargs["json"]["contents"] for part in content["parts"]
        ]
        assert texts == ["How many projects?", "Three projects.", "Which are late?"]

        listed = client.get(f"{url}conversations/")
        assert [item["title"] for item in listed.data] == ["How many projects?"]
        opened = client.get(f"{url}conversations/{conversation_id}/")
        assert [message["role"] for message in opened.data["messages"]] == ["user", "assistant", "user", "assistant"]

        # nobody else can open it, not even another C-Suite-level account
        other = make_member(
            workspace, "ceo2", role=20, custom_role=next(r for r in ensure_roles(workspace.id) if r.key == "ceo")
        )
        assert client_for(other).get(f"{url}conversations/{conversation_id}/").status_code == 404
        assert client_for(other).get(f"{url}conversations/").data == []

        assert client.delete(f"{url}conversations/{conversation_id}/").status_code == 204
        assert not AssistantConversation.objects.filter(pk=conversation_id).exists()

    @pytest.mark.django_db
    def test_a_stopped_answer_is_given_up_and_not_saved(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        url = f"/api/workspaces/{workspace.slug}/assistant/"
        client = client_for(ceo)
        lookup = gemini_reply([{"functionCall": {"name": "run_query", "args": {"sql": "SELECT 1 AS n"}}}])

        def stop_after_the_first_lookup(*args, **kwargs):
            # Stop is pressed while Griffin is still working
            assert client.post(f"{url}stop/", {"request_id": "q-1"}, format="json").status_code == 204
            return lookup

        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", side_effect=stop_after_the_first_lookup
        ) as post:
            response = client.post(f"{url}ask/", {"question": "How many?", "request_id": "q-1"}, format="json")
        assert response.status_code == status.HTTP_200_OK and response.data == {"stopped": True}
        # no more calls to Gemini once stopped, and nothing saved
        assert post.call_count == 1
        assert not AssistantConversation.objects.filter(user=ceo).exists()

        # a stop only reaches the question it names
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", return_value=gemini_reply([{"text": "One."}])
        ):
            response = client.post(f"{url}ask/", {"question": "How many?", "request_id": "q-2"}, format="json")
        assert response.data["reply"] == "One."
        assert AssistantConversation.objects.filter(user=ceo).count() == 1

    @pytest.mark.django_db
    def test_only_the_asker_can_stop_their_question(self, workspace, session_client, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        url = f"/api/workspaces/{workspace.slug}/assistant/"
        # someone else's stop is theirs alone, and only the C-Suite can stop at all
        other = make_member(
            workspace, "ceo2", role=20, custom_role=next(r for r in ensure_roles(workspace.id) if r.key == "ceo")
        )
        assert client_for(other).post(f"{url}stop/", {"request_id": "q-1"}, format="json").status_code == 204
        assert session_client.post(f"{url}stop/", {"request_id": "q-1"}, format="json").status_code == 403
        assert client_for(ceo).post(f"{url}stop/", {}, format="json").status_code == 400
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", return_value=gemini_reply([{"text": "One."}])
        ):
            response = client_for(ceo).post(f"{url}ask/", {"question": "How many?", "request_id": "q-1"}, format="json")
        assert response.data["reply"] == "One."

    @pytest.mark.django_db
    def test_conversations_are_never_readable_by_the_assistant(self, workspace):
        with pytest.raises(readonly.QueryRefused):
            readonly.check_query("SELECT text FROM assistant_messages")


@pytest.mark.contract
class TestKnowledgeBase:
    def url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/assistant/rules/"

    @pytest.mark.django_db
    def test_admins_write_rules_and_active_ones_shape_answers(self, workspace, session_client, ceo, monkeypatch):
        created = session_client.post(
            self.url(workspace),
            {"title": "Currency", "content": "Report money in Ethiopian Birr (ETB)."},
            format="json",
        )
        assert created.status_code == 201
        paused = session_client.post(
            self.url(workspace),
            {"title": "Old rule", "content": "Answer in French.", "is_active": False},
            format="json",
        )
        assert paused.status_code == 201
        assert len(session_client.get(self.url(workspace)).data) == 2

        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", return_value=gemini_reply([{"text": "Done."}])
        ) as post:
            client_for(ceo).post(f"/api/workspaces/{workspace.slug}/assistant/ask/", {"question": "Hi"}, format="json")
        instruction = post.call_args.kwargs["json"]["systemInstruction"]["parts"][0]["text"]
        assert "Griffin" in instruction
        assert "Report money in Ethiopian Birr (ETB)." in instruction
        assert "Answer in French." not in instruction

        rule_id = created.data["id"]
        assert (
            session_client.patch(f"{self.url(workspace)}{rule_id}/", {"is_active": False}, format="json").data[
                "is_active"
            ]
            is False
        )
        assert session_client.delete(f"{self.url(workspace)}{rule_id}/").status_code == 204
        assert not AssistantRule.objects.filter(pk=rule_id).exists()

    @pytest.mark.django_db
    def test_members_cannot_see_or_change_rules(self, workspace):
        member = client_for(make_member(workspace, "member"))
        assert member.get(self.url(workspace)).status_code == 403
        assert member.post(self.url(workspace), {"title": "x", "content": "y"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_a_rule_needs_a_title_and_content(self, workspace, session_client):
        assert session_client.post(self.url(workspace), {"title": "", "content": "y"}, format="json").status_code == 400
        assert session_client.post(self.url(workspace), {"title": "x"}, format="json").status_code == 400


@pytest.mark.contract
class TestQuota:
    @pytest.mark.django_db
    def test_a_model_out_of_daily_quota_is_skipped_until_it_resets(self, workspace, ceo, monkeypatch):
        from plane.utils.ceo_assistant.assistant import MODELS

        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        exhausted = mock.Mock(status_code=429, text="quota")
        exhausted.json.return_value = {
            "error": {
                "details": [
                    {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]},
                    {"retryDelay": "36000s"},
                ]
            }
        }
        url = f"/api/workspaces/{workspace.slug}/assistant/ask/"
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post",
            side_effect=[exhausted, gemini_reply([{"text": "First."}]), gemini_reply([{"text": "Second."}])],
        ) as post:
            assert client_for(ceo).post(url, {"question": "One"}, format="json").data["reply"] == "First."
            assert client_for(ceo).post(url, {"question": "Two"}, format="json").data["reply"] == "Second."
        # the exhausted model wasn't tried again for the second question
        tried = [call.args[0] for call in post.call_args_list]
        assert MODELS[0] in tried[0] and all(MODELS[0] not in url_ for url_ in tried[1:])

    @pytest.mark.django_db
    def test_when_every_model_is_out_of_quota_it_says_so(self, workspace, ceo, monkeypatch):
        from plane.utils.ceo_assistant.assistant import MODELS, rest_model

        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        for model in MODELS:
            rest_model(model, 7200, "daily_quota")
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post") as post:
            response = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/", {"question": "Hi"}, format="json"
            )
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert "free Gemini allowance" in response.data["error"]
        assert post.call_count == 0


@pytest.mark.contract
class TestAssistantTools:
    """What the model may call: listing and describing readable tables and running read-only queries."""

    @pytest.mark.django_db
    def test_each_tool_and_its_refusals(self, workspace):
        from plane.utils.ceo_assistant.assistant import call_tool

        tables = call_tool("list_tables", {}, workspace.id)["tables"]
        assert {"table": "issues"} in tables
        assert call_tool("describe_table", {"table": "issues"}, workspace.id)["columns"]
        assert "error" in call_tool("describe_table", {"table": "accounts"}, workspace.id)  # sign-in tokens
        assert call_tool("drop_everything", {}, workspace.id) == {"error": "Unknown tool drop_everything."}
        assert "error" in call_tool("run_query", {"sql": "DELETE FROM issues"}, workspace.id)
        broken = call_tool("run_query", {"sql": "SELECT nonexistent_column FROM issues"}, workspace.id)
        assert "error" in broken and "\n" not in broken["error"] and len(broken["error"]) <= 300


@pytest.mark.contract
class TestReadAloud:
    @staticmethod
    def url(workspace):
        return f"/api/workspaces/{workspace.slug}/assistant/speak/"

    @staticmethod
    def tts_reply():
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]
        }
        return response

    @pytest.mark.django_db
    def test_only_the_ceo_can_listen(self, workspace, session_client):
        assert session_client.post(self.url(workspace), {"text": "Hi"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_the_answer_is_said_part_by_part(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        answer = "**Bottom line**: on track.\n\n" + "\n".join(f"- Project {index} is fine" for index in range(80))
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=self.tts_reply()) as post:
            response = client_for(ceo).post(self.url(workspace), {"text": answer, "part": 0}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data["part"] == 0 and response.data["parts"] > 1
        assert response.data["mime_type"] == "audio/wav" and response.data["audio"] == "UklGRg=="
        said = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        assert said.startswith("Bottom line: on track.") and "**" not in said

    @pytest.mark.django_db
    def test_bad_requests(self, workspace, ceo):
        client = client_for(ceo)
        for payload in (
            {},
            {"text": "   "},
            {"text": "```\ncode\n```"},
            {"text": "Hi", "part": 5},
            {"text": "Hi", "part": "0"},
        ):
            assert client.post(self.url(workspace), payload, format="json").status_code == 400

    @pytest.mark.django_db
    def test_without_a_voice_it_says_so(self, workspace, ceo, monkeypatch):
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        response = client_for(ceo).post(self.url(workspace), {"text": "**Hi** there"}, format="json")
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        # the text comes back plain, for the browser's own voice to read instead
        assert response.data["fallback_parts"] == ["Hi there."]


@pytest.mark.contract
class TestAskByVoice:
    @staticmethod
    def url(workspace):
        return f"/api/workspaces/{workspace.slug}/assistant/transcribe/"

    @staticmethod
    def recording(content=b"webm-bytes", content_type="audio/webm;codecs=opus"):
        from django.core.files.uploadedfile import SimpleUploadedFile

        return SimpleUploadedFile("question", content, content_type=content_type)

    @pytest.mark.django_db
    def test_only_the_ceo_can_ask_by_voice(self, workspace, session_client):
        response = session_client.post(self.url(workspace), {"audio": self.recording()}, format="multipart")
        assert response.status_code == 403

    @pytest.mark.django_db
    def test_the_spoken_question_comes_back_as_text(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post",
            return_value=gemini_reply([{"text": "ስንት ፕሮጀክቶች ዘግይተዋል?"}]),
        ) as post:
            response = client_for(ceo).post(self.url(workspace), {"audio": self.recording()}, format="multipart")
        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"text": "ስንት ፕሮጀክቶች ዘግይተዋል?"}
        # the codec is dropped from the type Gemini is told
        assert post.call_args.kwargs["json"]["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "audio/webm"
        # nothing is asked or saved: the text goes back to be checked first
        assert not AssistantConversation.objects.filter(user=ceo).exists()

    @pytest.mark.django_db
    def test_bad_recordings(self, workspace, ceo, monkeypatch):
        client = client_for(ceo)
        assert client.post(self.url(workspace), {}, format="multipart").status_code == 400
        not_audio = self.recording(content_type="text/plain")
        assert client.post(self.url(workspace), {"audio": not_audio}, format="multipart").status_code == 400
        monkeypatch.setattr("plane.app.views.workspace.assistant.MAX_AUDIO_BYTES", 4)
        assert client.post(self.url(workspace), {"audio": self.recording()}, format="multipart").status_code == 400


@pytest.mark.contract
class TestLiveOverview:
    """Griffin's live overview: read from the database at question time, this workspace only."""

    @staticmethod
    def build(workspace, owner):
        from datetime import timedelta

        from django.utils import timezone

        from plane.db.models import IssueAssignee, IssueRelation

        today = timezone.localdate()
        project = Project.objects.create(name="Core Banking", identifier="CORE", workspace=workspace, created_by=owner)
        Project.objects.create(name="Quiet Project", identifier="QUIET", workspace=workspace, created_by=owner)
        states = {
            group: State.objects.create(name=group.title(), project=project, workspace=workspace, group=group)
            for group in ("unstarted", "started", "on_hold", "completed")
        }
        late = Issue.objects.create(
            name="Security sign-off", project=project, state=states["started"], target_date=today - timedelta(days=4)
        )
        nobody = Issue.objects.create(
            name="Vendor review", project=project, state=states["on_hold"], target_date=today - timedelta(days=9)
        )
        Issue.objects.create(name="Go-live checklist", project=project, state=states["unstarted"])
        done = Issue.objects.create(name="Dry run", project=project, state=states["completed"])
        Issue.objects.filter(pk=done.pk).update(completed_at=timezone.now())
        abebe = make_member(workspace, "abebe")
        IssueAssignee.objects.create(issue=late, assignee=abebe, project=project, workspace=workspace)
        IssueRelation.objects.create(
            issue=late, related_issue=nobody, relation_type="blocked_by", project=project, workspace=workspace
        )
        return project, abebe

    @pytest.mark.django_db
    def test_the_numbers_are_read_live(self, workspace, create_user):
        from plane.utils.ceo_assistant.live_overview import live_overview

        project, abebe = self.build(workspace, create_user)
        text = live_overview(workspace.id)
        assert "Core Banking (CORE): 3 open (1 in progress, 1 not started, 1 on hold), 2 overdue" in text
        assert "done this month 1" in text
        # an idle project is listed too
        assert "Quiet Project (QUIET): 0 open" in text and "last activity never" in text
        assert f"{abebe.display_name}: 1 open, 1 in progress, 1 overdue (the oldest 4 days late)" in text
        assert "CORE-2 Vendor review (Core Banking, On_Hold): 9 days late, unassigned" in text
        assert "CORE-1 Security sign-off is waiting on CORE-2 Vendor review (unassigned)" in text
        assert "Open work items with nobody assigned: 2" in text

        # nothing is stored: a change shows on the very next read
        Issue.objects.filter(project=project, name="Go-live checklist").update(deleted_at=project.created_at)
        assert "Core Banking (CORE): 2 open" in live_overview(workspace.id)

    @pytest.mark.django_db
    def test_another_workspaces_data_never_shows(self, workspace, create_user):
        from plane.db.models import Workspace
        from plane.utils.ceo_assistant.live_overview import live_overview

        other = Workspace.objects.create(name="Other", owner=create_user, slug="other-ws")
        self.build(other, create_user)
        text = live_overview(workspace.id)
        assert "Core Banking" not in text and "Vendor review" not in text

    @pytest.mark.django_db
    def test_a_part_that_fails_is_left_out(self, workspace, create_user):
        from plane.utils.ceo_assistant import live_overview as overview

        self.build(workspace, create_user)
        real = overview.run_readonly_query

        def failing_sprints(sql, workspace_id):
            if "FROM cycles" in sql:
                raise DatabaseError("boom")
            return real(sql, workspace_id)

        with mock.patch.object(overview, "run_readonly_query", side_effect=failing_sprints):
            text = overview.live_overview(workspace.id)
        assert "Current sprints" not in text and "Core Banking (CORE)" in text

    @pytest.mark.django_db
    def test_griffin_gets_it_with_every_question(self, workspace, ceo, monkeypatch):
        self.build(workspace, ceo)
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        with mock.patch(
            "plane.utils.ceo_assistant.assistant.requests.post", return_value=gemini_reply([{"text": "Two overdue."}])
        ) as post:
            response = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/", {"question": "What's overdue?"}, format="json"
            )
        assert response.data["reply"] == "Two overdue."
        prompt = post.call_args.kwargs["json"]["systemInstruction"]["parts"][0]["text"]
        assert "Live overview, read from the database at" in prompt and "CORE-2 Vendor review" in prompt
        # answered in one step: no lookups were needed
        assert post.call_count == 1


def gemini_stream(*chunks):
    """A streamed Gemini answer: one server-sent event per chunk of parts."""
    import json as jsonlib

    response = mock.MagicMock(status_code=200)
    response.__enter__.return_value = response
    response.iter_lines.return_value = [
        line
        for parts in chunks
        for line in (f"data: {jsonlib.dumps({'candidates': [{'content': {'role': 'model', 'parts': parts}}]})}", "")
    ]
    return response


@pytest.mark.contract
class TestAskStream:
    @staticmethod
    def url(workspace):
        return f"/api/workspaces/{workspace.slug}/assistant/ask/stream/"

    @staticmethod
    def events(response):
        import json as jsonlib

        body = b"".join(response.streaming_content).decode()
        return [jsonlib.loads(line) for line in body.splitlines() if line]

    @pytest.mark.django_db
    def test_only_the_ceo_can_ask(self, workspace, session_client):
        assert session_client.post(self.url(workspace), {"question": "Hi"}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_the_answer_arrives_in_pieces_and_is_saved(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        stream = gemini_stream([{"text": "**Bottom line**: "}], [{"text": "on track."}])
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=stream) as post:
            response = client_for(ceo).post(
                self.url(workspace), {"question": "How are we doing?"}, format="json", HTTP_ACCEPT_ENCODING="gzip"
            )
            # the answer is made while the response is read, so read it while Gemini is mocked
            events = self.events(response)
        assert response.status_code == 200
        assert response["Content-Type"] == "application/x-ndjson"
        # pieces must not wait in gzip's buffer
        assert not response.has_header("Content-Encoding")
        assert [event["type"] for event in events] == ["delta", "delta", "done"]
        assert events[0]["text"] == "**Bottom line**: " and events[-1]["reply"] == "**Bottom line**: on track."
        assert ":streamGenerateContent" in post.call_args.args[0] and post.call_args.kwargs["stream"] is True
        conversation = AssistantConversation.objects.get(user=ceo)
        assert events[-1]["conversation"]["id"] == str(conversation.id)
        assert [m.text for m in conversation.messages.order_by("created_at")] == [
            "How are we doing?",
            "**Bottom line**: on track.",
        ]

    @pytest.mark.django_db
    def test_a_lookup_drops_early_text_and_then_answers(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        lookup = gemini_stream(
            [{"text": "Let me check."}],
            [{"functionCall": {"name": "run_query", "args": {"sql": "SELECT 1 AS n"}}, "thoughtSignature": "sig"}],
        )
        answer = gemini_stream([{"text": "It's 1."}])
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", side_effect=[lookup, answer]) as post:
            events = self.events(client_for(ceo).post(self.url(workspace), {"question": "1?"}, format="json"))
        assert [event["type"] for event in events] == ["delta", "reset", "lookup", "delta", "done"]
        assert events[-1]["reply"] == "It's 1."
        # the model's turn went back with its thought signature, and the query result after it
        second = post.call_args_list[1].kwargs["json"]["contents"]
        assert second[-2]["parts"][-1]["thoughtSignature"] == "sig"
        assert second[-1]["parts"][0]["functionResponse"]["response"]["rows"] == [[1]]

    @pytest.mark.django_db
    def test_a_stopped_answer_is_not_saved(self, workspace, ceo, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        stream = gemini_stream([{"text": "Half an "}], [{"text": "answer"}])
        with (
            mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=stream),
            mock.patch("plane.app.views.workspace.assistant.is_marked_stopped", side_effect=[False, False, True]),
        ):
            events = self.events(
                client_for(ceo).post(self.url(workspace), {"question": "Hi", "request_id": "r1"}, format="json")
            )
        assert events[-1] == {"type": "stopped"}
        assert not AssistantConversation.objects.filter(user=ceo).exists()

    @pytest.mark.django_db
    def test_problems_come_back_as_events_or_errors(self, workspace, ceo, monkeypatch):
        client = client_for(ceo)
        assert client.post(self.url(workspace), {"question": " "}, format="json").status_code == 400
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        events = self.events(client.post(self.url(workspace), {"question": "Hi"}, format="json"))
        assert events[-1]["type"] == "error" and events[-1]["error"]

    @pytest.mark.django_db
    def test_other_responses_are_still_compressed(self, workspace, ceo):
        AssistantConversation.objects.bulk_create(
            [AssistantConversation(workspace=workspace, user=ceo, title=f"Conversation number {n}") for n in range(30)]
        )
        response = client_for(ceo).get(
            f"/api/workspaces/{workspace.slug}/assistant/conversations/", HTTP_ACCEPT_ENCODING="gzip"
        )
        assert response["Content-Encoding"] == "gzip"

    def test_under_asgi_the_pieces_go_out_one_by_one(self):
        import asyncio

        from plane.app.views.workspace.assistant import as_async

        taken = []

        def pieces():
            for piece in ("a", "b", "c"):
                taken.append(piece)
                yield piece

        async def first_two():
            stream = as_async(pieces())
            got = [await stream.__anext__(), await stream.__anext__()]
            return got, list(taken)

        got, read_so_far = asyncio.run(first_two())
        # the iterator is read piece by piece, not all at once before sending
        assert got == ["a", "b"] and read_so_far == ["a", "b"]


@pytest.mark.contract
class TestStreamEncoding:
    @pytest.mark.django_db
    def test_amharic_arrives_intact(self, workspace, ceo, monkeypatch):
        """Gemini's stream is UTF-8 with no charset named; read as Latin-1, every Amharic letter turned to junk."""
        import io
        import json as jsonlib

        import requests

        monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        answer = "ማጠቃለያ፡ 13 ሥራዎች ዘግይተዋል — ትኩረት ይፈልጋል።"
        pieces = [answer[:9], answer[9:]]
        chunks = [{"candidates": [{"content": {"parts": [{"text": piece}]}}]} for piece in pieces]
        body = "".join(f"data: {jsonlib.dumps(chunk, ensure_ascii=False)}\r\n\r\n" for chunk in chunks).encode()
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "text/event-stream"
        # as requests sets it for a real response: no charset named, so it guesses Latin-1
        response.encoding = requests.utils.get_encoding_from_headers(response.headers)
        response.raw = io.BytesIO(body)
        with mock.patch("plane.utils.ceo_assistant.assistant.requests.post", return_value=response):
            reply = client_for(ceo).post(
                f"/api/workspaces/{workspace.slug}/assistant/ask/stream/", {"question": "ሁኔታው?"}, format="json"
            )
            events = [jsonlib.loads(line) for line in b"".join(reply.streaming_content).decode().splitlines() if line]
        assert [event["text"] for event in events if event["type"] == "delta"] == pieces
        assert events[-1]["reply"] == answer
        assert AssistantConversation.objects.get(user=ceo).messages.get(role="assistant").text == answer
