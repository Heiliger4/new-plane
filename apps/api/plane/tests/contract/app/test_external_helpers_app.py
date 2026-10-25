"""The AI writing helper and Unsplash search: off until an admin configures them, and what they send when on."""

from unittest import mock
from uuid import uuid4

import pytest
import requests
from rest_framework.test import APIClient

from plane.app.views.external.base import get_llm_config, get_llm_response
from plane.db.models import Project, ProjectMember, User, WorkspaceMember

MODULE = "plane.app.views.external.base"


def llm_settings(key="sk-test", provider="openai", model=None):
    return mock.patch(f"{MODULE}.get_configuration_value", return_value=(key, provider, model))


def completion(text):
    reply = mock.MagicMock()
    reply.choices[0].message.content = text
    return reply


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="AI", identifier="AIX", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    uid = uuid4().hex[:6]
    guest = User.objects.create(email=f"g-{uid}@eaglelionsystems.com", username=f"g_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    guest_client = APIClient()
    guest_client.force_authenticate(user=guest)
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    return {
        "admin": admin,
        "guest": guest_client,
        "project_url": f"/api/workspaces/{workspace.slug}/projects/{project.id}/ai-assistant/",
        "workspace_url": f"/api/workspaces/{workspace.slug}/ai-assistant/",
    }


@pytest.mark.unit
class TestLLMConfig:
    def test_provider_model_and_key_rules(self):
        with llm_settings():
            assert get_llm_config() == ("sk-test", "gpt-4o-mini", "openai")
        with llm_settings(provider="anthropic", model="claude-2"):
            assert get_llm_config()[1] == "claude-2"
        for kwargs in ({"provider": "nope"}, {"key": None}, {"model": "not-a-model"}):
            with llm_settings(**kwargs):
                assert get_llm_config() == (None, None, None)

    def test_errors_become_friendly_messages(self):
        class AuthenticationError(Exception):
            pass

        class RateLimitError(Exception):
            pass

        for error, expected in (
            (AuthenticationError(), "Invalid API key"),
            (RateLimitError(), "Rate limit"),
            (RuntimeError(), "Error occurred"),
        ):
            with mock.patch(f"{MODULE}.OpenAI") as client:
                client.return_value.chat.completions.create.side_effect = error
                assert expected in get_llm_response("task", "prompt", "k", "m", "openai")[1]
        with mock.patch(f"{MODULE}.OpenAI") as client:
            client.return_value.chat.completions.create.return_value = completion("ok")
            assert get_llm_response("t", "p", "k", "gemini-pro", "gemini") == ("ok", None)
            assert client.return_value.chat.completions.create.call_args.kwargs["model"] == "gemini/gemini-pro"


@pytest.mark.contract
class TestAssistant:
    @pytest.mark.django_db
    @pytest.mark.parametrize("which", ["project_url", "workspace_url"])
    def test_answers_when_configured(self, setup, which):
        with llm_settings(), mock.patch(f"{MODULE}.OpenAI") as client:
            client.return_value.chat.completions.create.return_value = completion("Line one\nLine two")
            response = setup["admin"].post(setup[which], {"task": "Summarise", "prompt": "notes"}, format="json")
        assert response.status_code == 200
        assert response.data["response_html"] == "Line one<br/>Line two"

    @pytest.mark.django_db
    @pytest.mark.parametrize("which", ["project_url", "workspace_url"])
    def test_refusals(self, setup, which):
        with llm_settings(key=None):
            assert setup["admin"].post(setup[which], {"task": "x"}, format="json").status_code == 400
        with llm_settings():
            assert setup["admin"].post(setup[which], {}, format="json").status_code == 400
            with mock.patch(f"{MODULE}.OpenAI") as client:
                client.return_value.chat.completions.create.side_effect = RuntimeError("down")
                failed = setup["admin"].post(setup[which], {"task": "x"}, format="json")
            assert failed.status_code == 500 and "down" not in str(failed.data)
            assert setup["guest"].post(setup[which], {"task": "x"}, format="json").status_code == 403


@pytest.mark.contract
class TestUnsplash:
    def key(self, value="unsplash-key"):
        return mock.patch(f"{MODULE}.get_configuration_value", return_value=(value,))

    @pytest.mark.django_db
    def test_off_without_a_key(self, session_client):
        with self.key(None):
            response = session_client.get("/api/unsplash/", {"query": "sea"})
        assert response.status_code == 200 and response.data == []

    @pytest.mark.django_db
    def test_search_sends_only_encoded_limited_parameters(self, session_client):
        reply = mock.MagicMock(status_code=200)
        reply.json.return_value = {"results": []}
        with self.key(), mock.patch(f"{MODULE}.requests.get", return_value=reply) as get:
            assert (
                session_client.get("/api/unsplash/", {"query": "s" * 500, "page": 999, "per_page": 999}).status_code
                == 200
            )
            params = get.call_args.kwargs["params"]
            assert params["page"] == 100 and params["per_page"] == 30 and len(params["query"]) == 100
            assert get.call_args.kwargs["url"] == "https://api.unsplash.com/search/photos/"
            session_client.get("/api/unsplash/")
            assert get.call_args.kwargs["url"] == "https://api.unsplash.com/photos/"

    @pytest.mark.django_db
    def test_bad_paging_and_outages(self, session_client):
        with self.key():
            assert session_client.get("/api/unsplash/", {"page": "x"}).status_code == 400
            with mock.patch(f"{MODULE}.requests.get", side_effect=requests.ConnectionError):
                assert session_client.get("/api/unsplash/").status_code == 502
