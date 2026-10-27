"""
Nobody can find out which addresses have accounts: the email check, sign-in (app, spaces, Super Admin) and sign-up
answer the same way for every address. Signing up first proves the address with an emailed code.
"""

# Python imports
import uuid
from unittest import mock

# Third party imports
import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from rest_framework.test import APIClient

# Module imports
from plane.bgtasks.signup_verification_task import signup_verification_email
from plane.db.models import User, Workspace, WorkspaceMember, WorkspaceMemberInvite
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration

PASSWORD = "Correct-horse-battery-42!"


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def instance(db):
    Instance.objects.update_or_create(
        id=Instance.objects.first().id if Instance.objects.exists() else uuid.uuid4(),
        defaults={
            "instance_name": "Test",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    return Instance.objects.first()


def make_user(prefix="u", **fields):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@example.com", username=f"{prefix}_{uid}", **fields)
    user.set_password(PASSWORD)
    user.save()
    return user


def unknown_email():
    return f"nobody-{uuid.uuid4().hex[:8]}@example.com"


def invitation(email=None):
    """A pending workspace invitation (to a new address unless one is given)."""
    owner = make_user("owner")
    workspace = Workspace.objects.create(name="Invites", slug=f"invites-{uuid.uuid4().hex[:8]}", owner=owner)
    return WorkspaceMemberInvite.objects.create(
        workspace=workspace, email=email or unknown_email(), token=uuid.uuid4().hex
    )


def invited_email():
    """An address with a pending workspace invitation: the only kind that can make its own account (in the web app)."""
    return invitation().email


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Linux x86_64) Chrome/130")


def error_of(response):
    """The error code a sign-in redirect carries, without the address echoed back."""
    location = response["Location"]
    return location.split("error_code=")[1].split("&")[0] if "error_code=" in location else ""


def verified_token(email):
    with mock.patch.object(signup_verification_email, "delay") as email_task:
        response = APIClient().post("/auth/sign-up/send-code/", {"email": email}, format="json")
    assert response.status_code == 200
    _address, kind, code, _minutes = email_task.call_args.args
    assert kind == "code"
    response = APIClient().post("/auth/sign-up/verify-code/", {"email": email, "code": code}, format="json")
    assert response.status_code == 200
    return response.json()["token"]


@pytest.mark.contract
class TestNoAccountDisclosure:
    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["/auth/email-check/", "/auth/spaces/email-check/"])
    def test_the_email_check_answers_the_same_for_every_address(self, instance, path):
        user = make_user("known")
        passwordless = make_user("codes", is_password_autoset=True)
        answers = {
            APIClient().post(path, {"email": email}, format="json").content
            for email in (user.email, passwordless.email, unknown_email())
        }
        assert len(answers) == 1 and b"existing" not in answers.pop()

    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["/auth/sign-in/", "/auth/spaces/sign-in/"])
    def test_no_account_and_a_wrong_password_fail_the_same_way(self, instance, path):
        user = make_user("known")
        with mock.patch("plane.authentication.views.app.email.authentication_throttle_allows", return_value=True):
            wrong = browser().post(path, {"email": user.email, "password": "Wrong-password-42!"})
            missing = browser().post(path, {"email": unknown_email(), "password": "Wrong-password-42!"})
        assert error_of(wrong) == error_of(missing) == "5065"  # AUTHENTICATION_FAILED_SIGN_IN

    @pytest.mark.django_db
    def test_god_mode_sign_in_fails_the_same_way_for_every_reason(self, instance):
        admin = make_user("admin")
        InstanceAdmin.objects.create(user=admin, role=20, instance=instance)
        member = make_user("member")
        deactivated = make_user("gone", is_active=False)
        bot = make_user("bot", is_bot=True)
        attempts = [
            (admin.email, "Wrong-password-42!"),
            (unknown_email(), PASSWORD),
            (member.email, PASSWORD),  # right password, not an admin
            (deactivated.email, "Wrong-password-42!"),
            (bot.email, PASSWORD),
        ]
        errors = {
            error_of(browser().post("/api/instances/admins/sign-in/", {"email": email, "password": password}))
            for email, password in attempts
        }
        assert errors == {"5175"}  # ADMIN_AUTHENTICATION_FAILED


@pytest.mark.contract
class TestVerifiedSignUp:
    @pytest.mark.django_db
    def test_asking_for_a_code_answers_the_same_and_emails_what_applies(self, instance):
        existing = make_user("known")
        invited = invited_email()
        uninvited = unknown_email()
        with mock.patch.object(signup_verification_email, "delay") as email_task:
            answers = {
                APIClient().post("/auth/sign-up/send-code/", {"email": email}, format="json").content
                for email in (existing.email, invited, uninvited)
            }
        assert len(answers) == 1
        sent = {call.args[0]: call.args for call in email_task.call_args_list}
        assert sent[existing.email][1:] == ("existing",)  # no code for an address that has an account
        assert sent[invited][1] == "code" and len(sent[invited][2]) == 6
        assert sent[uninvited][1:] == ("not_allowed",)  # accounts come from admins (or an invitation)

    @pytest.mark.django_db
    def test_sign_up_stays_closed_whatever_the_setting_says(self, instance):
        # Super Admin's ENABLE_SIGNUP can't open it: accounts are made by admins
        InstanceConfiguration.objects.update_or_create(key="ENABLE_SIGNUP", defaults={"value": "1"})
        email = unknown_email()
        with mock.patch.object(signup_verification_email, "delay") as email_task:
            response = APIClient().post("/auth/sign-up/send-code/", {"email": email}, format="json")
        assert response.status_code == 200
        assert email_task.call_args.args == (email, "not_allowed")

    @pytest.mark.django_db
    def test_signing_up_needs_a_verified_address(self, instance):
        path = "/auth/sign-up/"
        email = invited_email()
        refused = browser().post(path, {"email": email, "password": PASSWORD})
        assert error_of(refused) == "5057"  # EMAIL_VERIFICATION_REQUIRED
        assert not User.objects.filter(email=email).exists()

        token = verified_token(email)
        signed_up = browser().post(path, {"email": email, "password": PASSWORD, "verification_token": token})
        assert "error_code" not in signed_up["Location"]
        assert User.objects.filter(email=email).exists()

        # the token works once
        again = browser().post(path, {"email": email, "password": PASSWORD, "verification_token": token})
        assert error_of(again) == "5057"

    @pytest.mark.django_db
    def test_no_account_is_ever_made_on_the_public_site(self, instance):
        # even an invited, confirmed address: invitations are accepted in the web app
        email = invited_email()
        token = verified_token(email)
        refused = browser().post(
            "/auth/spaces/sign-up/", {"email": email, "password": PASSWORD, "verification_token": token}
        )
        assert "error_code" in refused["Location"]
        assert not User.objects.filter(email=email).exists()

    @pytest.mark.django_db
    def test_a_token_is_only_good_for_its_own_address(self, instance):
        token = verified_token(invited_email())
        other = invited_email()
        response = browser().post("/auth/sign-up/", {"email": other, "password": PASSWORD, "verification_token": token})
        assert error_of(response) == "5057"
        assert not User.objects.filter(email=other).exists()

    @pytest.mark.django_db
    def test_an_address_with_an_account_never_gets_a_working_code(self, instance):
        existing = make_user("known")
        with mock.patch.object(signup_verification_email, "delay"):
            APIClient().post("/auth/sign-up/send-code/", {"email": existing.email}, format="json")
        outcomes = [
            APIClient().post("/auth/sign-up/verify-code/", {"email": existing.email, "code": code}, format="json")
            for code in ("000000", "123456", "999999", "424242", "111111")
        ]
        assert {response.json()["code"] for response in outcomes} <= {"INVALID_CODE", "CODE_LOCKED"}
        assert outcomes[-1].json()["code"] == "CODE_LOCKED"

    @pytest.mark.django_db
    def test_codes_can_be_asked_for_once_a_minute(self, instance):
        email = unknown_email()
        with mock.patch.object(signup_verification_email, "delay"):
            first = APIClient().post("/auth/sign-up/send-code/", {"email": email}, format="json")
            second = APIClient().post("/auth/sign-up/send-code/", {"email": email}, format="json")
        assert first.status_code == 200 and second.status_code == 429


@pytest.mark.contract
class TestSignUpFromAnInvitation:
    @pytest.mark.django_db
    def test_the_invitation_link_signs_a_newcomer_up_into_the_workspace(self, instance):
        invite = invitation()
        response = browser().post(
            "/auth/sign-up/",
            {
                "email": invite.email,
                "password": PASSWORD,
                "invitation_id": str(invite.id),
                "invitation_token": invite.token,
            },
        )
        assert "error_code" not in response["Location"], response["Location"]
        assert response["Location"].rstrip("/").endswith(f"/{invite.workspace.slug}")
        user = User.objects.get(email=invite.email)
        assert WorkspaceMember.objects.filter(workspace=invite.workspace, member=user, is_active=True).exists()
        assert not WorkspaceMemberInvite.objects.filter(pk=invite.pk).exists()  # used up

    @pytest.mark.django_db
    def test_an_invitation_only_proves_its_own_address(self, instance):
        invite = invitation()
        other = invited_email()
        for body in (
            {"email": other, "invitation_id": str(invite.id), "invitation_token": invite.token},
            {"email": invite.email, "invitation_id": str(invite.id), "invitation_token": "wrong"},
            {"email": invite.email, "invitation_id": "not-an-id", "invitation_token": invite.token},
        ):
            response = browser().post("/auth/sign-up/", {**body, "password": PASSWORD})
            assert error_of(response) == "5057"  # EMAIL_VERIFICATION_REQUIRED
        assert not User.objects.filter(email__in=[other, invite.email]).exists()

    @pytest.mark.django_db
    def test_only_the_invited_person_learns_whether_the_address_has_an_account(self, instance):
        newcomer = invitation()
        member = invitation(make_user("member").email)
        for invite, has_account in ((newcomer, False), (member, True)):
            path = f"/api/workspaces/{invite.workspace.slug}/invitations/{invite.id}/join/"
            assert APIClient().get(path, {"token": invite.token}).json()["has_account"] is has_account
            assert "has_account" not in APIClient().get(path).json()
            assert "has_account" not in APIClient().get(path, {"token": "wrong"}).json()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    ("kind", "code", "subject"),
    [
        ("code", "482913", "Your Eaglelion sign-up code is 482913"),
        ("existing", None, "You already have an Eaglelion account"),
        ("not_allowed", None, "Eaglelion accounts are created by invitation"),
    ],
)
def test_the_sign_up_emails_render(kind, code, subject):
    from django.core import mail
    from django.core.mail import get_connection

    configuration = ("smtp.test", "", "", "587", "1", "0", "Eaglelion <no-reply@example.com>")
    with (
        mock.patch("plane.bgtasks.forgot_password_task.get_email_configuration", return_value=configuration),
        mock.patch(
            "plane.bgtasks.forgot_password_task.get_connection",
            return_value=get_connection("django.core.mail.backends.locmem.EmailBackend"),
        ),
    ):
        signup_verification_email("someone@example.com", kind, code, 10 if code else None)
    message = mail.outbox[-1]
    assert message.subject == subject and message.to == ["someone@example.com"]
    html = message.alternatives[0][0]
    assert ("482913" in html) == (code is not None)
    assert "Plane" not in html and "{{" not in html


@pytest.mark.contract
class TestEmailChange:
    @pytest.mark.django_db
    def test_asking_for_a_code_doesnt_tell_whether_the_new_address_is_taken(self, instance):
        from plane.bgtasks.user_email_update_task import send_email_update_magic_code

        user = make_user("mover")
        taken = make_user("taken").email
        free = unknown_email()
        client = APIClient()
        client.force_authenticate(user=user)
        with (
            mock.patch.object(send_email_update_magic_code, "delay") as code_email,
            mock.patch.object(signup_verification_email, "delay") as notice,
        ):
            answers = {
                client.post("/api/users/me/email/generate-code/", {"email": email}, format="json").content
                for email in (taken, free)
            }
        assert len(answers) == 1
        assert notice.call_args.args == (taken, "email_change_taken")
        assert code_email.call_args.args[0] == free

    @pytest.mark.django_db
    def test_the_code_cant_be_guessed_and_the_right_one_changes_the_address(self, instance):
        from plane.bgtasks.user_email_update_task import send_email_update_magic_code

        user = make_user("mover")
        new = unknown_email()
        client = APIClient()
        client.force_authenticate(user=user)
        with mock.patch.object(send_email_update_magic_code, "delay") as code_email:
            client.post("/api/users/me/email/generate-code/", {"email": new}, format="json")
        code = code_email.call_args.args[1]
        wrong = "000000" if code != "000000" else "111111"
        statuses = [
            client.patch("/api/users/me/email/", {"email": new, "code": wrong}, format="json").status_code
            for _ in range(5)
        ]
        assert statuses == [400, 400, 400, 400, 429]
        # the code is now void, even the right one
        assert client.patch("/api/users/me/email/", {"email": new, "code": code}, format="json").status_code == 400

        with mock.patch.object(send_email_update_magic_code, "delay") as code_email:
            client.post("/api/users/me/email/generate-code/", {"email": new}, format="json")
        with mock.patch("plane.app.views.user.base.send_email_update_confirmation"):
            response = client.patch(
                "/api/users/me/email/", {"email": new, "code": code_email.call_args.args[1]}, format="json"
            )
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.email == new
