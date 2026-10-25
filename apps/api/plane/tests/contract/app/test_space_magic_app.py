"""Sign-in codes on public pages: sending a code, signing in or up with it, and every refusal."""

import uuid
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES
from plane.license.models import Instance
from plane.settings.redis import redis_instance


@pytest.fixture
def instance(db):
    Instance.objects.all().delete()
    return Instance.objects.create(
        instance_name="Test",
        instance_id=str(uuid.uuid4()),
        current_version="1.0.0",
        domain="http://localhost",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture(autouse=True)
def fresh_limits():
    cache.clear()
    yield
    cache.clear()


def error(response):
    return parse_qs(urlparse(response["Location"]).query).get("error_code", [None])[0]


def send_code(email):
    redis_instance().delete(f"magic_{email}")
    with mock.patch("plane.authentication.views.space.magic.magic_link.delay") as mail:
        response = APIClient().post("/auth/spaces/magic-generate/", {"email": email}, format="json")
    assert response.status_code == 200, response.data
    return mail.call_args.args[2]


@pytest.mark.contract
class TestSendingCodes:
    @pytest.mark.django_db
    def test_a_code_is_mailed(self, instance):
        token = send_code("reader@example.com")
        assert len(token) == 6 and token.isdigit()

    @pytest.mark.django_db
    def test_bad_email_or_no_instance(self, instance):
        for url in ("/auth/spaces/magic-generate/", "/auth/magic-generate/"):
            bad = APIClient().post(url, {"email": "nope"}, format="json")
            assert bad.status_code == 400 and bad.data["error_code"] == AUTHENTICATION_ERROR_CODES["INVALID_EMAIL"]
        Instance.objects.update(is_setup_done=False)
        refused = APIClient().post("/auth/spaces/magic-generate/", {"email": "a@example.com"}, format="json")
        assert refused.status_code == 400
        assert refused.data["error_code"] == AUTHENTICATION_ERROR_CODES["INSTANCE_NOT_CONFIGURED"]


@pytest.mark.contract
@pytest.mark.parametrize("route", ["magic-sign-in", "magic-sign-up"])
class TestUsingCodes:
    @pytest.mark.django_db
    def test_the_right_code_signs_in(self, instance, route, create_user):
        token = send_code(create_user.email)
        client = Client()
        response = client.post(
            f"/auth/spaces/{route}/", {"email": create_user.email, "code": token, "next_path": "/board"}
        )
        assert response.status_code == 302 and error(response) is None
        assert response["Location"].endswith("/board")
        assert client.session["_auth_user_id"] == str(create_user.id)

    @pytest.mark.django_db
    def test_a_wrong_code_does_not(self, instance, route, create_user):
        send_code(create_user.email)
        client = Client()
        response = client.post(f"/auth/spaces/{route}/", {"email": create_user.email, "code": "000000"})
        assert error(response) is not None
        assert "_auth_user_id" not in client.session

    @pytest.mark.django_db
    def test_email_and_code_are_required(self, instance, route):
        response = Client().post(f"/auth/spaces/{route}/", {"email": "", "code": ""})
        expected = (
            "MAGIC_SIGN_IN_EMAIL_CODE_REQUIRED" if route == "magic-sign-in" else "MAGIC_SIGN_UP_EMAIL_CODE_REQUIRED"
        )
        assert error(response) == str(AUTHENTICATION_ERROR_CODES[expected])

    @pytest.mark.django_db
    def test_attempts_are_limited(self, instance, route, create_user):
        with mock.patch("plane.authentication.views.space.magic.authentication_throttle_allows", return_value=False):
            response = Client().post(f"/auth/spaces/{route}/", {"email": create_user.email, "code": "1"})
        assert error(response) == str(AUTHENTICATION_ERROR_CODES["RATE_LIMIT_EXCEEDED"])

    @pytest.mark.django_db
    def test_redirects_stay_on_our_site(self, instance, route, create_user):
        token = send_code(create_user.email)
        response = Client().post(
            f"/auth/spaces/{route}/",
            {"email": create_user.email, "code": token, "next_path": "https://evil.example.com/steal"},
        )
        assert "evil.example.com" not in response["Location"]
