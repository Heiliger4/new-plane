"""Strict two-factor authentication with an authenticator app, and the logo embedded in emails."""

from uuid import uuid4

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.test import Client, override_settings

from plane.db.models import User, UserTwoFactor, WorkspaceMember
from plane.utils import totp

STATUS = "/api/users/me/two-factor/"


@pytest.fixture(autouse=True)
def strict_two_factor():
    # the instance-wide "everyone" rule; the per-workspace rule is tested in test_security_features_app.py
    with override_settings(TWO_FACTOR_REQUIRED=True, TWO_FACTOR_REQUIRED_FOR_EVERYONE=True):
        yield
    cache.clear()


def person(workspace=None, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"p-{uid}@eaglelionsystems.com", username=f"p_{uid}", first_name="P")
    if workspace:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def signed_in(user):
    client = Client()
    client.force_login(user)
    return client


def enrol(client, step=None):
    secret = client.post(f"{STATUS}setup/").json()["secret"]
    response = client.post(
        f"{STATUS}verify/",
        {"code": totp.code_at(secret, step if step is not None else totp.current_step())},
        content_type="application/json",
    )
    return secret, response


@pytest.mark.contract
class TestStrictTwoFactor:
    @pytest.mark.django_db
    def test_a_session_is_held_until_the_authenticator_is_set_up(self):
        client = signed_in(person())
        # account-wide data waits for the code (workspace routes follow each workspace's rule)
        blocked = client.get("/api/users/me/activities/")
        assert blocked.status_code == 403 and blocked.json()["code"] == "TWO_FACTOR_REQUIRED"
        assert client.get(STATUS).json()["enrolled"] is False

        secret, response = enrol(client)
        assert response.status_code == 200
        assert len(response.json()["recovery_codes"]) == 8
        assert client.get("/api/users/me/").status_code == 200

    @pytest.mark.django_db
    def test_every_new_sign_in_needs_a_code(self):
        user = person()
        # one fixed 30-second step for the whole test, so crossing a step boundary mid-test can't change the codes
        step = totp.current_step()
        secret, _ = enrol(signed_in(user), step)
        later = signed_in(user)
        assert later.get("/api/users/me/activities/").status_code == 403
        # the code already used can't be used again
        reused = later.post(f"{STATUS}verify/", {"code": totp.code_at(secret, step)}, content_type="application/json")
        assert reused.status_code == 400
        # the next one works
        fresh = later.post(
            f"{STATUS}verify/", {"code": totp.code_at(secret, step + 1)}, content_type="application/json"
        )
        assert fresh.status_code == 200
        assert later.get("/api/users/me/").status_code == 200

    @pytest.mark.django_db
    def test_a_recovery_code_works_once(self):
        user = person()
        _, response = enrol(signed_in(user))
        code = response.json()["recovery_codes"][0]
        first = signed_in(user)
        assert first.post(f"{STATUS}verify/", {"code": code}, content_type="application/json").status_code == 200
        second = signed_in(user)
        assert second.post(f"{STATUS}verify/", {"code": code}, content_type="application/json").status_code == 400

    @pytest.mark.django_db
    def test_wrong_codes_lock_it_for_a_while(self):
        user = person()
        enrol(signed_in(user))
        client = signed_in(user)
        for _ in range(5):
            client.post(f"{STATUS}verify/", {"code": "000000"}, content_type="application/json")
        assert client.post(f"{STATUS}verify/", {"code": "000000"}, content_type="application/json").status_code == 429

    @pytest.mark.django_db
    def test_the_secret_is_stored_encrypted(self):
        user = person()
        secret, _ = enrol(signed_in(user))
        assert secret not in UserTwoFactor.objects.get(user=user).secret

    @pytest.mark.django_db
    def test_an_admin_resets_a_lost_authenticator(self, workspace, create_user):
        member = person(workspace)
        enrol(signed_in(member))
        admin = signed_in(create_user)
        # the admin confirms their own session first
        enrol(admin)
        reset = admin.delete(f"/api/workspaces/{workspace.slug}/members/{member.id}/two-factor/")
        assert reset.status_code == 204
        assert not UserTwoFactor.objects.filter(user=member).exists()

    @pytest.mark.django_db
    def test_it_can_be_switched_off(self):
        with override_settings(TWO_FACTOR_REQUIRED=False):
            assert signed_in(person()).get("/api/users/me/").status_code == 200


@pytest.mark.contract
class TestEmailLogo:
    @override_settings(EMAIL_BACKEND="plane.utils.email_backend.BrandedLocmemEmailBackend")
    def test_the_logo_is_embedded_in_emails_that_show_it(self):
        message = EmailMultiAlternatives("Hi", "Hi", "from@eaglelionsystems.com", ["to@eaglelionsystems.com"])
        message.attach_alternative('<img src="cid:eaglelion-logo" />', "text/html")
        message.send()
        sent = mail.outbox[-1].message()
        assert "Content-ID: <eaglelion-logo>" in sent.as_string()
        assert sent.get_content_subtype() == "related"


PASSWORD = "A-strong-pass-123!"


@pytest.fixture
def instance(db):
    from django.utils import timezone

    from plane.license.models import Instance

    Instance.objects.update_or_create(
        id=Instance.objects.first().id if Instance.objects.exists() else uuid4(),
        defaults={
            "instance_name": "Test",
            "instance_id": str(uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Linux x86_64) Chrome/130")


def with_password(user):
    user.set_password(PASSWORD)
    user.save()
    return user


@pytest.mark.contract
class TestSignInGoesStraightToTwoFactor:
    """Signing in when two-factor applies lands on the two-factor page directly, not on the app first."""

    @pytest.mark.django_db
    def test_a_password_sign_in_lands_on_the_two_factor_page(self, instance, workspace):
        user = with_password(person(workspace))
        response = browser().post(
            "/auth/sign-in/", {"email": user.email, "password": PASSWORD, "next_path": f"/{workspace.slug}/projects/"}
        )
        assert response.status_code == 302
        assert response["Location"].endswith(f"/two-factor?next_path=%2F{workspace.slug}%2Fprojects%2F")

    @pytest.mark.django_db
    def test_without_two_factor_the_sign_in_goes_to_the_app_as_before(self, instance):
        user = with_password(person())
        with override_settings(TWO_FACTOR_REQUIRED_FOR_EVERYONE=False):
            response = browser().post("/auth/sign-in/", {"email": user.email, "password": PASSWORD})
        assert response.status_code == 302 and "two-factor" not in response["Location"]

    def test_the_way_back_stays_on_this_site(self):
        from plane.authentication.two_factor import confirm_path

        assert confirm_path("") == confirm_path("/") == "/two-factor"
        assert confirm_path("acme") == "/two-factor?next_path=%2Facme"
        for unsafe in ("https://evil.example/x", "//evil.example/x", "/a/../b"):
            assert "evil" not in confirm_path(unsafe) and ".." not in confirm_path(unsafe)


@pytest.mark.contract
class TestTwoFactorPerWorkspace:
    """Two-factor is per workspace: one that doesn't require it works before the code; one that does stays locked."""

    @pytest.fixture
    def two_workspaces(self, db, workspace, create_user):
        from plane.db.models import Workspace

        relaxed = Workspace.objects.create(name="Relaxed", owner=create_user, slug=f"relaxed-{uuid4().hex[:6]}")
        user = with_password(person())
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, require_two_factor=True)
        WorkspaceMember.objects.create(workspace=relaxed, member=user, role=15, require_two_factor=False)
        return {"strict": workspace, "relaxed": relaxed, "user": user}

    @pytest.mark.django_db
    def test_an_unconfirmed_session_uses_only_the_workspaces_that_dont_require_it(self, two_workspaces):
        with override_settings(TWO_FACTOR_REQUIRED_FOR_EVERYONE=False):
            client = signed_in(two_workspaces["user"])
            strict, relaxed = two_workspaces["strict"], two_workspaces["relaxed"]
            assert client.get(f"/api/workspaces/{relaxed.slug}/projects/").status_code == 200
            locked = client.get(f"/api/workspaces/{strict.slug}/projects/")
            assert locked.status_code == 403 and locked.json()["code"] == "TWO_FACTOR_REQUIRED"
            assert client.get(f"/api/users/me/workspaces/{strict.slug}/project-roles/").status_code == 403
            # the account itself is reachable; data across workspaces is not
            assert client.get("/api/users/me/").status_code == 200
            assert client.get("/api/users/me/activities/").status_code == 403
            assert client.get("/api/users/api-tokens/").status_code == 403
            names = [entry["name"] for entry in client.get("/api/users/me/teamspaces/").json()["workspaces"]]
            assert names == [relaxed.name]

            secret, _ = enrol(client)
            assert client.get(f"/api/workspaces/{strict.slug}/projects/").status_code == 200
            assert client.get("/api/users/me/activities/").status_code == 200

    @pytest.mark.django_db
    def test_sign_in_asks_for_the_code_only_on_the_way_into_a_workspace_that_requires_it(
        self, instance, two_workspaces
    ):
        user, strict, relaxed = two_workspaces["user"], two_workspaces["strict"], two_workspaces["relaxed"]
        with override_settings(TWO_FACTOR_REQUIRED_FOR_EVERYONE=False):
            into_relaxed = browser().post(
                "/auth/sign-in/", {"email": user.email, "password": PASSWORD, "next_path": f"/{relaxed.slug}/"}
            )
            into_strict = browser().post(
                "/auth/sign-in/", {"email": user.email, "password": PASSWORD, "next_path": f"/{strict.slug}/"}
            )
        assert "two-factor" not in into_relaxed["Location"]
        assert into_strict["Location"].endswith(f"/two-factor?next_path=%2F{strict.slug}%2F")

    @pytest.mark.django_db
    def test_profile_pictures_show_before_the_code_but_locked_workspace_files_dont(self, two_workspaces):
        from plane.db.models import FileAsset

        user, strict = two_workspaces["user"], two_workspaces["strict"]
        avatar = FileAsset.objects.create(asset="a.jpg", entity_type="USER_AVATAR", is_uploaded=True, attributes={})
        other = FileAsset.objects.create(asset="b.jpg", entity_type="ISSUE_ATTACHMENT", is_uploaded=True, attributes={})
        locked = FileAsset.objects.create(
            asset="c.jpg", entity_type="WORKSPACE_LOGO", workspace=strict, is_uploaded=True, attributes={}
        )
        with override_settings(TWO_FACTOR_REQUIRED_FOR_EVERYONE=False):
            client = signed_in(user)
            # a profile picture isn't held for the code (whatever the storage then answers)
            assert client.get(f"/api/assets/v2/static/{avatar.id}/").status_code != 403
            for held in (other, locked):
                response = client.get(f"/api/assets/v2/static/{held.id}/")
                assert response.status_code == 403 and response.json()["code"] == "TWO_FACTOR_REQUIRED"
