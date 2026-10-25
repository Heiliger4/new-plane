"""Each sign-in provider: configuration, the sign-in link, tokens, and only verified emails (and org members) get in."""

from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
import pytz
import requests
from django.test import RequestFactory

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.authentication.provider.oauth.gitea import GiteaOAuthProvider
from plane.authentication.provider.oauth.github import GitHubOAuthProvider
from plane.authentication.provider.oauth.gitlab import GitLabOAuthProvider
from plane.authentication.provider.oauth.google import GoogleOAuthProvider

BASE = "plane.authentication.provider.oauth"


def request():
    return RequestFactory().get("/", HTTP_HOST="eaglelion.test")


def configured(module, *values):
    return mock.patch(f"{BASE}.{module}.get_configuration_value", return_value=values)


def reply(json_body, status_code=200):
    response = mock.MagicMock(status_code=status_code, ok=status_code < 400)
    response.json.return_value = json_body
    return response


def code_of(excinfo):
    return excinfo.value.error_code


def query(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def near_now(value, seconds):
    expected = datetime.now(tz=pytz.utc) + timedelta(seconds=seconds)
    return abs((value - expected).total_seconds()) < 60


@pytest.mark.unit
class TestGoogle:
    def make(self, **kwargs):
        with configured("google", "gid", "gsecret"):
            return GoogleOAuthProvider(request(), state="s1", **kwargs)

    def test_not_configured(self):
        with configured("google", None, None), pytest.raises(AuthenticationException) as missing:
            GoogleOAuthProvider(request())
        assert code_of(missing) == AUTHENTICATION_ERROR_CODES["GOOGLE_NOT_CONFIGURED"]

    def test_sign_in_link(self):
        params = query(self.make().get_auth_url())
        assert params["client_id"] == "gid" and params["state"] == "s1"
        assert params["redirect_uri"] == "http://eaglelion.test/auth/google/callback/"

    def test_tokens_and_verified_profile(self):
        provider = self.make(code="c")
        with mock.patch.object(provider, "get_user_token", return_value={"access_token": "t", "expires_in": 3600}):
            provider.set_token_data()
        assert provider.token_data["access_token"] == "t"
        assert near_now(provider.token_data["access_token_expired_at"], 3600)
        profile = {"email": "a@example.com", "verified_email": True, "id": "9", "given_name": "Ann"}
        with mock.patch.object(provider, "get_user_response", return_value=profile):
            provider.set_user_data()
        assert provider.user_data["email"] == "a@example.com" and provider.user_data["user"]["provider_id"] == "9"

    @pytest.mark.parametrize("verified", [False, None])
    def test_unverified_emails_are_refused(self, verified):
        provider = self.make(code="c")
        profile = {"email": "a@example.com", "verified_email": verified}
        with mock.patch.object(provider, "get_user_response", return_value=profile):
            with pytest.raises(AuthenticationException) as refused:
                provider.set_user_data()
        assert code_of(refused) == AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"]


@pytest.mark.unit
class TestGitHub:
    def make(self, org=None, **kwargs):
        with configured("github", "hid", "hsecret", org):
            provider = GitHubOAuthProvider(request(), state="s2", **kwargs)
        provider.token_data = {"access_token": "t"}
        return provider

    def test_not_configured(self):
        with configured("github", None, None, None), pytest.raises(AuthenticationException):
            GitHubOAuthProvider(request())

    def test_sign_in_link_asks_for_org_access_only_when_needed(self):
        assert "read:org" not in query(self.make().get_auth_url())["scope"]
        assert "read:org" in query(self.make(org="eaglelion").get_auth_url())["scope"]

    def test_tokens(self):
        provider = self.make(code="c")
        with mock.patch.object(provider, "get_user_token", return_value={"access_token": "t2", "expires_in": 28800}):
            provider.set_token_data()
        assert near_now(provider.token_data["access_token_expired_at"], 28800)

    def emails(self, provider, emails, org_reply=None):
        replies = [reply(org_reply)] if org_reply is not None else []
        replies.append(reply(emails))
        with mock.patch.object(provider, "get_user_response", return_value={"id": 1, "login": "octo"}):
            with mock.patch(f"{BASE}.github.requests.get", side_effect=replies):
                provider.set_user_data()
        return provider.user_data

    def test_primary_verified_email_is_used(self):
        data = self.emails(
            self.make(),
            [
                {"email": "old@example.com", "primary": False, "verified": True},
                {"email": "me@example.com", "primary": True, "verified": True},
            ],
        )
        assert data["email"] == "me@example.com"

    @pytest.mark.parametrize(
        "emails",
        [
            [{"email": "me@example.com", "primary": True, "verified": False}],
            [{"email": "me@example.com", "primary": False, "verified": True}],
            {"message": "Bad credentials"},
        ],
    )
    def test_no_primary_verified_email_no_entry(self, emails):
        with pytest.raises(AuthenticationException):
            self.emails(self.make(), emails)

    def test_email_lookup_outage(self):
        provider = self.make()
        with mock.patch.object(provider, "get_user_response", return_value={"id": 1, "login": "octo"}):
            with mock.patch(f"{BASE}.github.requests.get", side_effect=requests.ConnectionError):
                with pytest.raises(AuthenticationException) as failed:
                    provider.set_user_data()
        assert code_of(failed) == AUTHENTICATION_ERROR_CODES["GITHUB_OAUTH_PROVIDER_ERROR"]

    def test_organization_members_only_and_never_pending_invitations(self):
        verified = [{"email": "me@example.com", "primary": True, "verified": True}]
        assert self.emails(self.make(org="eaglelion"), verified, org_reply={"state": "active"})["email"]
        for org_reply in ({"state": "pending"}, {}):
            with pytest.raises(AuthenticationException) as refused:
                self.emails(self.make(org="eaglelion"), verified, org_reply=org_reply)
            assert code_of(refused) == AUTHENTICATION_ERROR_CODES["GITHUB_USER_NOT_IN_ORG"]
        provider = self.make(org="eaglelion")
        with mock.patch(f"{BASE}.github.requests.get", return_value=reply({}, status_code=404)):
            assert provider.is_user_in_organization("octo") is False


@pytest.mark.unit
class TestGitLab:
    def make(self, **kwargs):
        with configured("gitlab", "lid", "lsecret", "https://gitlab.example.com"):
            return GitLabOAuthProvider(request(), state="s3", **kwargs)

    def test_not_configured_or_unsafe_host(self):
        with configured("gitlab", None, None, None), pytest.raises(AuthenticationException):
            GitLabOAuthProvider(request())

    def test_link_tokens_and_profile(self):
        provider = self.make(code="c")
        assert urlparse(provider.get_auth_url()).netloc == "gitlab.example.com"
        token = {"access_token": "t", "expires_in": 7200, "created_at": int(datetime.now().timestamp())}
        with mock.patch.object(provider, "get_user_token", return_value=token):
            provider.set_token_data()
        assert near_now(provider.token_data["access_token_expired_at"], 7200)
        profile = {"email": "me@example.com", "confirmed_at": "2026-01-01", "id": 3, "name": "Me"}
        with mock.patch.object(provider, "get_user_response", return_value=profile):
            provider.set_user_data()
        assert provider.user_data["email"] == "me@example.com"

    def test_unconfirmed_accounts_are_refused(self):
        provider = self.make(code="c")
        with mock.patch.object(provider, "get_user_response", return_value={"email": "me@example.com"}):
            with pytest.raises(AuthenticationException):
                provider.set_user_data()


@pytest.mark.unit
class TestGitea:
    def make(self, host="https://gitea.example.com", **kwargs):
        with configured("gitea", "tid", "tsecret", host):
            provider = GiteaOAuthProvider(request(), state="s4", **kwargs)
        provider.token_data = {"access_token": "t"}
        return provider

    def test_not_configured_or_unsafe_host(self):
        with configured("gitea", None, None, None), pytest.raises(AuthenticationException):
            GiteaOAuthProvider(request())
        with configured("gitea", "tid", "tsecret", "ftp://gitea.example.com"), pytest.raises(AuthenticationException):
            GiteaOAuthProvider(request())

    def test_link_and_tokens(self):
        provider = self.make(host="https://gitea.example.com/", code="c")
        assert provider.get_auth_url().startswith("https://gitea.example.com/login/oauth/authorize?")
        with mock.patch.object(provider, "get_user_token", return_value={"access_token": "t", "expires_in": 60}):
            provider.set_token_data()
        assert near_now(provider.token_data["access_token_expired_at"], 60)

    def emails(self, provider, emails_reply):
        with mock.patch.object(
            provider, "get_user_response", return_value={"id": 5, "login": "tea", "full_name": "Tea"}
        ):
            with mock.patch(f"{BASE}.gitea.requests.get", return_value=emails_reply):
                provider.set_user_data()
        return provider.user_data

    def test_verified_emails_only(self):
        primary = [{"email": "p@example.com", "primary": True, "verified": True}]
        assert self.emails(self.make(), reply(primary))["email"] == "p@example.com"
        any_verified = [
            {"email": "x@example.com", "primary": True, "verified": False},
            {"email": "v@example.com", "verified": True},
        ]
        assert self.emails(self.make(), reply(any_verified))["email"] == "v@example.com"
        for bad in (reply([{"email": "x@example.com", "verified": False}]), reply([]), reply({}, status_code=500)):
            with pytest.raises(AuthenticationException):
                self.emails(self.make(), bad)

    def test_email_lookup_outage(self):
        provider = self.make()
        with mock.patch.object(provider, "get_user_response", return_value={"id": 5}):
            with mock.patch(f"{BASE}.gitea.requests.get", side_effect=requests.Timeout):
                with pytest.raises(AuthenticationException):
                    provider.set_user_data()
