"""The Telegram Bot API client's answers and the public API documentation hooks."""

from unittest import mock

import pytest
from django.core.cache import cache

from plane.utils.openapi.hooks import generate_operation_summary, preprocess_filter_api_v1_paths
from plane.utils.telegram import client

FAKE_TOKEN = "000:not-a-real-token"


def answer(status_code=200, body=None, reason="", bad_json=False):
    response = mock.Mock(status_code=status_code, ok=200 <= status_code < 300, reason=reason)
    response.json.side_effect = ValueError() if bad_json else None
    response.json.return_value = body
    return response


@pytest.fixture
def bot(settings):
    settings.TELEGRAM_BOT_TOKEN = FAKE_TOKEN
    settings.TELEGRAM_BOT_USERNAME = ""
    cache.delete("telegram:bot_username")
    yield settings
    cache.delete("telegram:bot_username")


@pytest.mark.unit
class TestTelegramClient:
    def test_without_a_token_nothing_is_sent(self, settings):
        settings.TELEGRAM_BOT_TOKEN = ""
        with mock.patch("plane.utils.telegram.client.requests.post") as post:
            with pytest.raises(client.TelegramError) as error:
                client.call("getMe")
        assert error.value.kind == "invalid" and not post.called

    @pytest.mark.parametrize(
        "response, kind",
        [
            (answer(502, bad_json=True, reason="Bad Gateway"), "transient"),
            (answer(400, {"ok": False, "error_code": 400, "description": "Bad Request: message is empty"}), "invalid"),
            (
                answer(400, {"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}),
                "unreachable",
            ),
        ],
    )
    def test_failures(self, bot, response, kind):
        with mock.patch("plane.utils.telegram.client.requests.post", return_value=response):
            with pytest.raises(client.TelegramError) as error:
                client.call("sendMessage", {"chat_id": 1})
        assert error.value.kind == kind
        assert FAKE_TOKEN not in str(error.value)

    def test_the_bot_name_is_asked_once_and_kept(self, bot):
        reply = answer(200, {"ok": True, "result": {"username": "eaglelion_bot"}})
        with mock.patch("plane.utils.telegram.client.requests.post", return_value=reply) as post:
            assert client.bot_username() == "eaglelion_bot"
            assert client.bot_username() == "eaglelion_bot"
        assert post.call_count == 1

    def test_no_bot_name_when_telegram_refuses(self, bot):
        refused = answer(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})
        with mock.patch("plane.utils.telegram.client.requests.post", return_value=refused):
            assert client.bot_username() == ""
        empty = answer(200, {"ok": True, "result": {}})
        with mock.patch("plane.utils.telegram.client.requests.post", return_value=empty):
            assert client.bot_username() == ""
        assert cache.get("telegram:bot_username") is None


@pytest.mark.unit
class TestOpenApiHooks:
    def test_only_public_api_paths_without_put_or_server_routes(self):
        endpoints = [
            ("/api/v1/workspaces/{slug}/projects/", "", "GET", None),
            ("/api/v1/workspaces/{slug}/projects/{pk}/", "", "PUT", None),
            ("/api/v1/assets/user-assets/server/", "", "POST", None),
            ("/api/workspaces/{slug}/", "", "GET", None),
        ]
        assert [item[0] for item in preprocess_filter_api_v1_paths(endpoints)] == [
            "/api/v1/workspaces/{slug}/projects/"
        ]

    def test_summaries(self):
        assert generate_operation_summary("GET", "/api/v1/work-items/", "Work Items") == "Retrieve Work Items"
        assert generate_operation_summary("POST", "/api/v1/cycles/{id}/archive/", "Cycles") == "Archive Cycle"
        assert generate_operation_summary("DELETE", "/api/v1/cycles/{id}/archive/", "Cycles") == "Unarchive Cycle"
        assert generate_operation_summary("POST", "/api/v1/cycles/{id}/transfer/", "Cycles") == "Transfer Cycle"
        assert generate_operation_summary("OPTIONS", "/{id}/", "Things") == "OPTIONS Things"
