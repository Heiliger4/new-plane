"""OAuth sign-in for the app and the public space: start, state check, missing code, success and provider errors."""

import uuid
from importlib import import_module
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import Client
from django.utils import timezone

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.license.models import Instance

PROVIDERS = {
    "google": ("GoogleOAuthProvider", "GOOGLE_OAUTH_PROVIDER_ERROR"),
    "github": ("GitHubOAuthProvider", "GITHUB_OAUTH_PROVIDER_ERROR"),
    "gitlab": ("GitLabOAuthProvider", "GITLAB_OAUTH_PROVIDER_ERROR"),
    "gitea": ("GiteaOAuthProvider", "GITEA_OAUTH_PROVIDER_ERROR"),
}
CASES = [(name, surface) for name in PROVIDERS for surface in ("app", "space")]


def urls(name, surface):
    prefix = "/auth/spaces/" if surface == "space" else "/auth/"
    return f"{prefix}{name}/", f"{prefix}{name}/callback/"


def patch_provider(name, surface, **behaviour):
    module = import_module(f"plane.authentication.views.{surface}.{name}")
    fake = mock.MagicMock(**behaviour)
    return mock.patch.object(module, PROVIDERS[name][0], return_value=fake), fake


def query(response):
    return parse_qs(urlparse(response["Location"]).query)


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


@pytest.mark.contract
class TestStart:
    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_redirects_to_the_provider_with_a_fresh_state(self, instance, name, surface):
        start, _ = urls(name, surface)
        patcher, fake = patch_provider(name, surface)
        fake.get_auth_url.return_value = "https://provider.test/authorize"
        client = Client()
        with patcher as provider:
            response = client.get(start, {"next_path": "/workspace/projects"})
        assert response.status_code == 302 and response["Location"] == "https://provider.test/authorize"
        state = client.session["state"]
        assert len(state) == 32 and provider.call_args.kwargs["state"] == state

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_not_configured(self, instance, name, surface):
        start, _ = urls(name, surface)
        patcher, _ = patch_provider(name, surface)
        error = AuthenticationException(
            error_code=AUTHENTICATION_ERROR_CODES[PROVIDERS[name][1]], error_message=PROVIDERS[name][1]
        )
        with patcher as provider:
            provider.side_effect = error
            response = Client().get(start)
        assert response.status_code == 302
        assert query(response)["error_code"] == [str(AUTHENTICATION_ERROR_CODES[PROVIDERS[name][1]])]

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_instance_not_set_up(self, instance, name, surface):
        Instance.objects.update(is_setup_done=False)
        start, _ = urls(name, surface)
        response = Client().get(start, {"next_path": "/x"})
        assert query(response)["error_code"] == [str(AUTHENTICATION_ERROR_CODES["INSTANCE_NOT_CONFIGURED"])]


@pytest.mark.contract
class TestCallback:
    def client_with_state(self, state="expected"):
        client = Client()
        session = client.session
        session["state"] = state
        session["host"] = "http://localhost:3000"
        session.save()
        return client

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_wrong_state_is_refused(self, instance, name, surface):
        _, callback = urls(name, surface)
        patcher, _ = patch_provider(name, surface)
        with patcher as provider:
            response = self.client_with_state().get(callback, {"code": "c", "state": "forged"})
        provider.assert_not_called()
        assert query(response)["error_code"] == [str(AUTHENTICATION_ERROR_CODES[PROVIDERS[name][1]])]

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_missing_code_is_refused(self, instance, name, surface):
        _, callback = urls(name, surface)
        patcher, _ = patch_provider(name, surface)
        with patcher as provider:
            response = self.client_with_state().get(callback, {"state": "expected"})
        provider.assert_not_called()
        assert "error_code" in query(response)

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_success_signs_in(self, instance, name, surface, create_user):
        _, callback = urls(name, surface)
        patcher, fake = patch_provider(name, surface)
        fake.authenticate.return_value = create_user
        client = self.client_with_state()
        with patcher:
            response = client.get(callback, {"code": "c", "state": "expected"})
        assert response.status_code == 302 and "error_code" not in query(response)
        assert client.session["_auth_user_id"] == str(create_user.id)

    @pytest.mark.django_db
    @pytest.mark.parametrize("name,surface", CASES)
    def test_provider_errors_are_shown_not_raised(self, instance, name, surface):
        _, callback = urls(name, surface)
        patcher, fake = patch_provider(name, surface)
        fake.authenticate.side_effect = AuthenticationException(
            error_code=AUTHENTICATION_ERROR_CODES["SIGNUP_DISABLED"], error_message="SIGNUP_DISABLED"
        )
        client = self.client_with_state()
        with patcher:
            response = client.get(callback, {"code": "c", "state": "expected"})
        assert query(response)["error_code"] == [str(AUTHENTICATION_ERROR_CODES["SIGNUP_DISABLED"])]
        assert "_auth_user_id" not in client.session
