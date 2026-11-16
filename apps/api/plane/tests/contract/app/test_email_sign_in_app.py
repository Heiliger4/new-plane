"""Email and password sign-in, sign-up and sign-out, in the app and on public pages."""

import uuid
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from plane.authentication import login_guard, signup_verification
from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES
from plane.db.models import User, Workspace, WorkspaceMemberInvite
from plane.license.models import Instance

PASSWORD = "v8#Lq!mZ2r@Kp9wX"
SURFACES = ["/auth/", "/auth/spaces/"]


@pytest.fixture(autouse=True)
def fresh_limits():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def instance(db):
    Instance.objects.all().delete()
    return Instance.objects.create(
        instance_name="T",
        instance_id=uuid.uuid4().hex,
        current_version="1",
        last_checked_at=timezone.now(),
        is_setup_done=True,
    )


@pytest.fixture
def member(db):
    user = User.objects.create(email="member@eaglelion.test", username="member_sign_in", is_password_autoset=False)
    user.set_password(PASSWORD)
    user.save()
    return user


def invited(email):
    """A pending workspace invitation for `email`: only then can it make its own account (in the web app)."""
    owner = User.objects.create(email=f"owner-{uuid.uuid4().hex[:6]}@eaglelion.test", username=uuid.uuid4().hex)
    workspace = Workspace.objects.create(name="Invites", slug=f"invites-{uuid.uuid4().hex[:6]}", owner=owner)
    WorkspaceMemberInvite.objects.create(workspace=workspace, email=email, token=uuid.uuid4().hex)
    return email


def error(response):
    return parse_qs(urlparse(response["Location"]).query).get("error_code", [None])[0]


def code_for(name):
    return str(AUTHENTICATION_ERROR_CODES[name])


def verified_token(email):
    code = signup_verification.codes.issue_code(email)
    status, token = signup_verification.codes.verify_code(email, code)
    assert status == "ok"
    return token


@pytest.mark.contract
@pytest.mark.parametrize("prefix", SURFACES)
class TestSignIn:
    @pytest.mark.django_db
    def test_the_right_password_signs_in(self, instance, member, prefix):
        client = Client()
        response = client.post(f"{prefix}sign-in/", {"email": " Member@Eaglelion.test ", "password": PASSWORD})
        assert response.status_code == 302 and error(response) is None
        assert client.session["_auth_user_id"] == str(member.id)

    @pytest.mark.django_db
    def test_a_wrong_password_or_unknown_address_look_the_same(self, instance, member, prefix):
        wrong = Client().post(f"{prefix}sign-in/", {"email": member.email, "password": "nope"})
        unknown = Client().post(f"{prefix}sign-in/", {"email": "nobody@eaglelion.test", "password": "nope"})
        assert error(wrong) is not None and error(wrong) == error(unknown)

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "body, expected",
        [
            ({"email": "", "password": ""}, "REQUIRED_EMAIL_PASSWORD_SIGN_IN"),
            ({"email": "not-an-email", "password": "x"}, "INVALID_EMAIL_SIGN_IN"),
        ],
    )
    def test_bad_input(self, instance, prefix, body, expected):
        assert error(Client().post(f"{prefix}sign-in/", body)) == code_for(expected)

    @pytest.mark.django_db
    def test_too_many_wrong_passwords_lock_the_account(self, instance, member, prefix):
        for _ in range(login_guard.MAX_FAILURES):
            login_guard.record_failure(member.email)
        locked = Client().post(f"{prefix}sign-in/", {"email": member.email, "password": PASSWORD})
        assert error(locked) == code_for("RATE_LIMIT_EXCEEDED")

    @pytest.mark.django_db
    def test_attempts_from_one_address_are_limited(self, instance, member, prefix):
        surface = "space" if "spaces" in prefix else "app"
        target = f"plane.authentication.views.{surface}.email.authentication_throttle_allows"
        with mock.patch(target, return_value=False):
            response = Client().post(f"{prefix}sign-in/", {"email": member.email, "password": PASSWORD})
        assert error(response) == code_for("RATE_LIMIT_EXCEEDED")

    @pytest.mark.django_db
    def test_instance_not_set_up(self, instance, member, prefix):
        Instance.objects.update(is_setup_done=False)
        response = Client().post(f"{prefix}sign-in/", {"email": member.email, "password": PASSWORD})
        assert error(response) == code_for("INSTANCE_NOT_CONFIGURED")

    @pytest.mark.django_db
    def test_redirects_stay_on_our_site(self, instance, member, prefix):
        response = Client().post(
            f"{prefix}sign-in/", {"email": member.email, "password": PASSWORD, "next_path": "https://evil.example/x"}
        )
        # wherever it lands, it is on our own site (a path, never another host)
        assert urlparse(response["Location"]).hostname in ("localhost", "testserver", None)


@pytest.mark.contract
class TestSignInFromTheForm:
    """The app's sign-in form posts with fetch and asks for JSON, so a wrong password shows without a page load."""

    JSON = {"HTTP_ACCEPT": "application/json"}

    @pytest.mark.django_db
    def test_a_wrong_password_comes_back_as_an_error(self, instance, member):
        response = Client().post("/auth/sign-in/", {"email": member.email, "password": "nope"}, **self.JSON)
        assert response.status_code == 400
        assert response.json()["error_code"] == code_for("AUTHENTICATION_FAILED_SIGN_IN")

    @pytest.mark.django_db
    def test_the_right_password_signs_in_and_says_where_to_go(self, instance, member):
        client = Client()
        response = client.post("/auth/sign-in/", {"email": member.email, "password": PASSWORD}, **self.JSON)
        assert response.status_code == 200
        assert urlparse(response.json()["redirect_url"]).hostname in ("localhost", "testserver", None)
        assert client.session["_auth_user_id"] == str(member.id)

    @pytest.mark.django_db
    def test_a_locked_account_comes_back_as_an_error(self, instance, member):
        for _ in range(login_guard.MAX_FAILURES):
            login_guard.record_failure(member.email)
        response = Client().post("/auth/sign-in/", {"email": member.email, "password": PASSWORD}, **self.JSON)
        assert response.status_code == 400
        assert response.json()["error_code"] == code_for("RATE_LIMIT_EXCEEDED")

    @pytest.mark.django_db
    def test_without_asking_for_json_it_still_redirects(self, instance, member):
        response = Client().post("/auth/sign-in/", {"email": member.email, "password": "nope"})
        assert response.status_code == 302
        assert error(response) == code_for("AUTHENTICATION_FAILED_SIGN_IN")


@pytest.mark.contract
@pytest.mark.parametrize("prefix", SURFACES)
class TestSignUp:
    @pytest.mark.django_db
    def test_a_confirmed_invited_address_gets_an_account_in_the_app_only(self, instance, prefix):
        email = invited(f"new-{uuid.uuid4().hex[:6]}@eaglelion.test")
        client = Client()
        response = client.post(
            f"{prefix}sign-up/", {"email": email, "password": PASSWORD, "verification_token": verified_token(email)}
        )
        if prefix == "/auth/spaces/":
            # nobody makes an account on the public site, not even an invited address
            assert error(response) == code_for("SIGNUP_DISABLED")
            assert not User.objects.filter(email=email).exists()
            return
        assert response.status_code == 302 and error(response) is None
        user = User.objects.get(email=email)
        assert client.session["_auth_user_id"] == str(user.id) and user.check_password(PASSWORD)

    @pytest.mark.django_db
    def test_an_address_without_an_invitation_gets_no_account(self, instance, prefix):
        # accounts are made by admins: a confirmed address alone is not enough, whatever ENABLE_SIGNUP says
        email = f"new-{uuid.uuid4().hex[:6]}@eaglelion.test"
        response = Client().post(
            f"{prefix}sign-up/", {"email": email, "password": PASSWORD, "verification_token": verified_token(email)}
        )
        assert error(response) == code_for("SIGNUP_DISABLED")
        assert not User.objects.filter(email=email).exists()

    @pytest.mark.django_db
    def test_the_address_must_be_confirmed_first(self, instance, prefix):
        response = Client().post(f"{prefix}sign-up/", {"email": "x@eaglelion.test", "password": PASSWORD})
        assert error(response) == code_for("EMAIL_VERIFICATION_REQUIRED")
        assert not User.objects.filter(email="x@eaglelion.test").exists()

    @pytest.mark.django_db
    def test_existing_accounts_and_weak_passwords(self, instance, member, prefix):
        taken = Client().post(
            f"{prefix}sign-up/",
            {"email": member.email, "password": PASSWORD, "verification_token": verified_token(member.email)},
        )
        assert error(taken) == code_for("USER_ALREADY_EXIST")
        email = invited("weak@eaglelion.test")
        weak = Client().post(
            f"{prefix}sign-up/", {"email": email, "password": "password", "verification_token": verified_token(email)}
        )
        # the public site refuses any new account before looking at the password
        assert error(weak) == code_for("PASSWORD_TOO_WEAK" if prefix == "/auth/" else "SIGNUP_DISABLED")

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "body, expected",
        [
            ({"email": "", "password": ""}, "REQUIRED_EMAIL_PASSWORD_SIGN_UP"),
            ({"email": "not-an-email", "password": "x"}, "INVALID_EMAIL_SIGN_UP"),
        ],
    )
    def test_bad_input(self, instance, prefix, body, expected):
        assert error(Client().post(f"{prefix}sign-up/", body)) == code_for(expected)

    @pytest.mark.django_db
    def test_instance_not_set_up(self, instance, prefix):
        Instance.objects.update(is_setup_done=False)
        response = Client().post(f"{prefix}sign-up/", {"email": "a@eaglelion.test", "password": PASSWORD})
        assert error(response) == code_for("INSTANCE_NOT_CONFIGURED")


@pytest.mark.contract
@pytest.mark.parametrize("prefix", SURFACES)
class TestSignOut:
    @pytest.mark.django_db
    def test_signing_out_ends_the_session(self, instance, member, prefix):
        client = Client()
        client.post(f"{prefix}sign-in/", {"email": member.email, "password": PASSWORD})
        assert "_auth_user_id" in client.session
        response = client.post(f"{prefix}sign-out/")
        assert response.status_code == 302
        assert "_auth_user_id" not in client.session
        member.refresh_from_db()
        assert member.last_logout_time is not None

    @pytest.mark.django_db
    def test_signing_out_without_a_session_just_redirects(self, instance, prefix):
        assert Client().post(f"{prefix}sign-out/").status_code == 302
