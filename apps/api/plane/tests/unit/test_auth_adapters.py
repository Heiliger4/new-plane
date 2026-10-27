"""Sign-in adapters: who may sign up or in, password strength, OAuth tokens and accounts, provider avatars."""

from unittest import mock

import pytest
import requests
from django.test import RequestFactory
from django.utils import timezone

from plane.authentication.adapter.base import Adapter
from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.authentication.adapter.oauth import OauthAdapter
from plane.db.models import Account, FileAsset, Profile, User, WorkspaceMemberInvite


def request(path="/"):
    return RequestFactory().get(path, HTTP_USER_AGENT="pytest", REMOTE_ADDR="10.0.0.1")


@pytest.fixture
def invite(workspace):
    """Only an address with a pending invitation makes its own account (admins make everyone else's)."""

    def make(email):
        WorkspaceMemberInvite.objects.create(workspace=workspace, email=email, token=email)

    return make


class Fixed(Adapter):
    """An adapter with the provider data already in hand."""

    def __init__(self, email, code="", autoset=True, callback=None, path="/", **user):
        super().__init__(request=request(path), provider="magic-code", callback=callback)
        self.code = code
        self.set_user_data({"email": email, "user": {"is_password_autoset": autoset, **user}})


def error_of(excinfo):
    return excinfo.value.error_code


@pytest.mark.unit
class TestSignUpAndSignIn:
    @pytest.mark.django_db
    def test_new_people_get_an_account_and_profile(self, invite):
        invite("new.person@example.com")
        seen = []
        user = Fixed(
            " New.Person@Example.com ", first_name="New", callback=lambda u, s, r: seen.append(s)
        ).complete_login_or_signup()
        assert user.email == "new.person@example.com" and user.first_name == "New"
        assert user.is_password_autoset and user.is_email_verified
        assert Profile.objects.filter(user=user).exists()
        assert user.last_login_ip == "10.0.0.1" and user.last_login_uagent == "pytest"
        assert seen == [True]

    @pytest.mark.django_db
    def test_returning_people_sign_in(self, create_user):
        seen = []
        user = Fixed(create_user.email, callback=lambda u, s, r: seen.append(s)).complete_login_or_signup()
        assert user.pk == create_user.pk and seen == [False]

    @pytest.mark.django_db
    def test_passwords_must_be_strong(self, invite):
        invite("weak@example.com")
        invite("strong@example.com")
        with pytest.raises(AuthenticationException) as weak:
            Fixed("weak@example.com", code="password", autoset=False).complete_login_or_signup()
        assert error_of(weak) == AUTHENTICATION_ERROR_CODES["PASSWORD_TOO_WEAK"]
        user = Fixed("strong@example.com", code="v8#Lq!mZ2r@Kp9wX", autoset=False).complete_login_or_signup()
        assert user.check_password("v8#Lq!mZ2r@Kp9wX") and not user.is_password_autoset

    @pytest.mark.django_db
    @pytest.mark.parametrize("email", ["", None, "not-an-email"])
    def test_bad_emails(self, email):
        with pytest.raises(AuthenticationException) as bad:
            Fixed(email).complete_login_or_signup()
        assert error_of(bad) == AUTHENTICATION_ERROR_CODES["INVALID_EMAIL"]

    @pytest.mark.django_db
    def test_sign_up_needs_an_invitation_whatever_the_setting_says(self, monkeypatch, invite):
        # accounts are made by admins: ENABLE_SIGNUP can't open sign-up
        monkeypatch.setenv("ENABLE_SIGNUP", "1")
        with pytest.raises(AuthenticationException) as closed:
            Fixed("stranger@example.com").complete_login_or_signup()
        assert error_of(closed) == AUTHENTICATION_ERROR_CODES["SIGNUP_DISABLED"]
        invite("invited@example.com")
        assert Fixed("invited@example.com").complete_login_or_signup().email == "invited@example.com"

    @pytest.mark.django_db
    def test_the_public_site_never_makes_an_account(self, invite, create_user):
        invite("invited@example.com")
        with pytest.raises(AuthenticationException) as refused:
            Fixed("invited@example.com", path="/auth/spaces/magic-sign-in/").complete_login_or_signup()
        assert error_of(refused) == AUTHENTICATION_ERROR_CODES["SIGNUP_DISABLED"]
        assert not User.objects.filter(email="invited@example.com").exists()
        # people with an account still sign in there
        user = Fixed(create_user.email, path="/auth/spaces/magic-sign-in/").complete_login_or_signup()
        assert user.pk == create_user.pk

    @pytest.mark.django_db
    def test_deactivated_accounts_are_refused(self, create_user):
        User.objects.filter(pk=create_user.pk).update(is_active=False, last_logout_time=timezone.now())
        with pytest.raises(AuthenticationException) as refused:
            Fixed(create_user.email).complete_login_or_signup()
        assert error_of(refused) == AUTHENTICATION_ERROR_CODES["USER_ACCOUNT_DEACTIVATED"]

    @pytest.mark.django_db
    def test_provisioned_accounts_are_activated_on_first_sign_in(self, create_user):
        User.objects.filter(pk=create_user.pk).update(is_active=False, last_logout_time=None)
        with mock.patch("plane.authentication.adapter.base.user_activation_email.delay") as email:
            user = Fixed(create_user.email).complete_login_or_signup()
        assert user.is_active
        email.assert_called_once()

    @pytest.mark.django_db
    def test_bots_cannot_sign_in(self, create_bot_user):
        with pytest.raises(AuthenticationException) as refused:
            Fixed(create_bot_user.email).complete_login_or_signup()
        assert error_of(refused) == AUTHENTICATION_ERROR_CODES["BOT_USER_LOGIN_FORBIDDEN"]

    @pytest.mark.django_db
    def test_profile_sync_from_the_provider(self, create_user):
        adapter = Fixed(create_user.email, first_name="Synced", last_name="Name", display_name="synced")
        with mock.patch.object(Adapter, "check_sync_enabled", return_value=True):
            user = adapter.complete_login_or_signup()
        assert (user.first_name, user.last_name, user.display_name) == ("Synced", "Name", "synced")

    @pytest.mark.django_db
    def test_sync_is_off_by_default(self, monkeypatch):
        adapter = Fixed("x@example.com")
        adapter.provider = "google"
        monkeypatch.setenv("ENABLE_GOOGLE_SYNC", "0")
        assert adapter.check_sync_enabled() is False
        monkeypatch.setenv("ENABLE_GOOGLE_SYNC", "1")
        assert adapter.check_sync_enabled() is True
        adapter.provider = "magic-code"
        assert adapter.check_sync_enabled() is False


class FakeAvatar:
    def __init__(self, content=b"\x89PNG" + b"0" * 100, content_type="image/png", length=None):
        self.content = content
        self.headers = {"Content-Type": content_type}
        if length is not None:
            self.headers["Content-Length"] = str(length)

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield self.content

    def close(self):
        pass


@pytest.mark.unit
class TestProviderAvatars:
    def fetch(self, response):
        return mock.patch(
            "plane.authentication.adapter.base.pinned_fetch_following_redirects", return_value=(response, None)
        )

    @pytest.mark.django_db
    def test_avatar_is_copied_into_our_storage(self, create_user):
        storage = mock.MagicMock()
        storage.upload_file.return_value = True
        storage.get_object_metadata.return_value = {}
        with self.fetch(FakeAvatar()), mock.patch("plane.authentication.adapter.base.S3Storage", return_value=storage):
            asset = Fixed("a@example.com").download_and_upload_avatar("https://cdn.example.com/a.png", create_user)
        assert asset is not None and asset.entity_type == FileAsset.EntityTypeContext.USER_AVATAR
        assert storage.upload_file.call_args.kwargs["content_type"] == "image/png"

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "response",
        [
            FakeAvatar(content_type="text/html"),
            FakeAvatar(length=10**12),
        ],
    )
    def test_unsafe_or_huge_avatars_are_skipped(self, create_user, response):
        with self.fetch(response):
            assert Fixed("a@example.com").download_and_upload_avatar("https://cdn.example.com/a", create_user) is None

    @pytest.mark.django_db
    def test_streamed_size_is_capped(self, create_user, settings):
        settings.DATA_UPLOAD_MAX_MEMORY_SIZE = 10
        with self.fetch(FakeAvatar()):
            assert Fixed("a@example.com").download_and_upload_avatar("https://cdn.example.com/a", create_user) is None

    @pytest.mark.django_db
    def test_private_addresses_are_refused(self, create_user):
        with mock.patch(
            "plane.authentication.adapter.base.pinned_fetch_following_redirects", side_effect=ValueError("private")
        ):
            assert Fixed("a@example.com").download_and_upload_avatar("http://169.254.169.254/", create_user) is None

    def test_no_avatar_no_fetch(self):
        assert Fixed("a@example.com").download_and_upload_avatar("", None) is None

    @pytest.mark.django_db
    def test_a_failed_upload_keeps_nothing(self, create_user):
        storage = mock.MagicMock()
        storage.upload_file.return_value = False
        with self.fetch(FakeAvatar()), mock.patch("plane.authentication.adapter.base.S3Storage", return_value=storage):
            assert (
                Fixed("a@example.com").download_and_upload_avatar("https://cdn.example.com/a.png", create_user) is None
            )

    @pytest.mark.django_db
    def test_syncing_replaces_the_old_avatar(self, create_user):
        old = FileAsset.objects.create(
            attributes={"name": "old.png"}, asset="old.png", user=create_user, entity_type="USER_AVATAR"
        )
        User.objects.filter(pk=create_user.pk).update(avatar_asset=old)
        user = User.objects.get(pk=create_user.pk)
        adapter = Fixed(user.email, first_name="New", avatar="https://cdn.example.com/new.png")
        storage = mock.MagicMock()
        with (
            mock.patch("plane.authentication.adapter.base.S3Storage", return_value=storage),
            mock.patch.object(Adapter, "download_and_upload_avatar", return_value=None),
        ):
            adapter.sync_user_data(user)
        storage.delete_files.assert_called_once_with(object_names=["old.png"])
        user.refresh_from_db()
        assert user.avatar_asset_id is None and user.avatar == "https://cdn.example.com/new.png"
        assert user.first_name == "New" and user.display_name  # a display name is made up when none is given
        assert not FileAsset.all_objects.filter(pk=old.pk, deleted_at__isnull=True).exists()

    @pytest.mark.django_db
    def test_new_accounts_take_the_provider_avatar(self, invite):
        invite("pic@example.com")
        adapter = Fixed("pic@example.com", avatar="https://cdn.example.com/me.png")
        with mock.patch.object(Adapter, "download_and_upload_avatar", return_value=None):
            user = adapter.complete_login_or_signup()
        assert user.avatar == "https://cdn.example.com/me.png"


def oauth(provider="github", **kwargs):
    return OauthAdapter(
        request=request(),
        provider=provider,
        client_id="id",
        scope="email",
        redirect_uri="https://eaglelion.test/cb",
        auth_url="https://provider.test/auth",
        token_url="https://provider.test/token",
        userinfo_url="https://provider.test/user",
        client_secret="client-secret",
        code="code",
        **kwargs,
    )


@pytest.mark.unit
class TestOAuth:
    def test_error_codes_per_provider(self):
        assert oauth("google").authentication_error_code() == "GOOGLE_OAUTH_PROVIDER_ERROR"
        assert oauth("gitlab").authentication_error_code() == "GITLAB_OAUTH_PROVIDER_ERROR"
        assert oauth("gitea").authentication_error_code() == "GITEA_OAUTH_PROVIDER_ERROR"
        assert oauth("other").authentication_error_code() == "OAUTH_NOT_CONFIGURED"
        adapter = oauth()
        assert (adapter.get_auth_url(), adapter.get_token_url(), adapter.get_user_info_url()) == (
            "https://provider.test/auth",
            "https://provider.test/token",
            "https://provider.test/user",
        )

    def test_provider_failures_become_sign_in_errors(self):
        adapter = oauth()
        adapter.token_data = {"access_token": "t"}
        with mock.patch("plane.authentication.adapter.oauth.requests.post", side_effect=requests.ConnectionError):
            with pytest.raises(AuthenticationException) as token:
                adapter.get_user_token({"code": "c"})
        assert error_of(token) == AUTHENTICATION_ERROR_CODES["GITHUB_OAUTH_PROVIDER_ERROR"]
        with mock.patch("plane.authentication.adapter.oauth.requests.get", side_effect=requests.Timeout):
            with pytest.raises(AuthenticationException):
                adapter.get_user_response()

    def test_tokens_and_profile_are_fetched(self):
        adapter = oauth()
        adapter.token_data = {"access_token": "t"}
        reply = mock.MagicMock()
        reply.json.return_value = {"ok": True}
        with mock.patch("plane.authentication.adapter.oauth.requests.post", return_value=reply) as post:
            assert adapter.get_user_token({"code": "c"}) == {"ok": True}
        assert post.call_args.kwargs["timeout"] == 15
        with mock.patch("plane.authentication.adapter.oauth.requests.get", return_value=reply) as get:
            assert adapter.get_user_response() == {"ok": True}
        assert get.call_args.kwargs["headers"] == {"Authorization": "Bearer t"}

    @pytest.mark.django_db
    def test_linked_account_is_created_then_updated(self, create_user):
        adapter = oauth()
        adapter.set_user_data({"email": create_user.email, "user": {"provider_id": "42"}})
        adapter.token_data = {"access_token": "first", "refresh_token": "r1"}
        adapter.create_update_account(create_user)
        adapter.token_data = {"access_token": "second", "id_token": "idt"}
        adapter.create_update_account(create_user)
        account = Account.objects.get(user=create_user, provider="github")
        assert account.access_token == "second" and account.refresh_token is None and account.id_token == "idt"
        assert account.provider_account_id == "42"

    @pytest.mark.django_db
    def test_full_sign_in_stores_the_account(self, invite):
        invite("octo@example.com")
        adapter = oauth()
        adapter.set_token_data = lambda: setattr(adapter, "token_data", {"access_token": "tok"})
        adapter.set_user_data = lambda: setattr(
            adapter,
            "user_data",
            {"email": "octo@example.com", "user": {"provider_id": "7", "is_password_autoset": True, "avatar": ""}},
        )
        user = adapter.authenticate()
        assert user.email == "octo@example.com"
        assert Account.objects.get(user=user).access_token == "tok"
