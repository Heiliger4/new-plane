"""How the assistant reads Gemini's quota answers and explains why no model can answer."""

from unittest import mock

import pytest
from django.core.cache import cache

from plane.utils.ceo_assistant import assistant


@pytest.fixture(autouse=True)
def clean_rests():
    for model in assistant.MODELS:
        cache.delete(assistant.REST_CACHE_KEY.format(model=model))
    yield
    for model in assistant.MODELS:
        cache.delete(assistant.REST_CACHE_KEY.format(model=model))


def quota_answer(details=None, bad_json=False):
    response = mock.Mock()
    if bad_json:
        response.json.side_effect = ValueError()
    else:
        response.json.return_value = {"error": {"details": details}}
    return response


@pytest.mark.unit
class TestQuotaAnswers:
    def test_retry_delay_and_daily_quota(self):
        details = [
            "not a dict",
            {"retryDelay": "12.5s"},
            {"retryDelay": "soon s"},
            {"violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]},
        ]
        assert assistant.quota_rest_seconds(quota_answer(details)) == (12.5, True)
        assert assistant.quota_rest_seconds(quota_answer(bad_json=True)) == (60, False)
        assert assistant.quota_rest_seconds(quota_answer("odd")) == (60, False)

    def test_busy_models_or_a_used_up_day(self):
        assert "busy" in assistant.unavailable_message()
        for model in assistant.MODELS:
            assistant.rest_model(model, 5 * 3600, "daily_quota")
        message = assistant.unavailable_message()
        assert "used up today's free Gemini allowance" in message and "5 hours" in message
        assert assistant.model_order() == []
        assistant.rest_model(assistant.MODELS[0], 60, "timeout")
        assert "busy" in assistant.unavailable_message()
