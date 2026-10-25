"""
Session lifetimes (8 hours, Super Admin 15 minutes), the workspace two-factor policy, the six-month activity log, the
home page announcement and resetting a forgotten password with an emailed code.
"""

import uuid as uuid_module
from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone
from freezegun import freeze_time
from rest_framework.test import APIClient

from plane.db.models import (
    FileAsset,
    Session,
    User,
    UserTwoFactor,
    WorkspaceActivityLog,
    WorkspaceAnnouncement,
    WorkspaceAnnouncementRead,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin
from plane.utils import totp
from plane.authentication import password_reset

PASSWORD = "A-strong-pass-123!"
NEW_PASSWORD = "Another-long-passphrase-987!"


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def instance(db):
    Instance.objects.update_or_create(
        id=Instance.objects.first().id if Instance.objects.exists() else uuid_module.uuid4(),
        defaults={
            "instance_name": "Test",
            "instance_id": str(uuid_module.uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )


def person(workspace=None, role=15, password=PASSWORD):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"p-{uid}@example.com", username=f"p_{uid}", first_name="Hana")
    user.set_password(password)
    user.save()
    if workspace:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def browser():
    return Client(HTTP_USER_AGENT="Mozilla/5.0 (X11; Linux x86_64) Chrome/130")


def signed_in(user):
    client = browser()
    client.force_login(user)
    return client


def events(workspace, verb):
    return WorkspaceActivityLog.objects.filter(workspace=workspace, resource_type="account", verb=verb)


# ---------------------------------------------------------------------------------------------- sessions


@pytest.mark.contract
class TestSessionLifetime:
    @pytest.mark.django_db
    def test_a_sign_in_lasts_eight_hours_and_activity_does_not_extend_it(self, workspace, instance):
        user = person(workspace)
        client = browser()
        client.post("/auth/sign-in/", {"email": user.email, "password": PASSWORD})
        row = Session.objects.get(user_id=str(user.id))
        assert abs((row.expire_date - timezone.now()) - timedelta(hours=8)) < timedelta(minutes=1)
        assert client.cookies["session-id"]["max-age"] <= 8 * 3600

        with freeze_time(timezone.now() + timedelta(hours=7)):
            assert client.get("/api/users/me/").status_code == 200
            # saving the session later (e.g. confirming two-factor) keeps the same end
            Session.objects.filter(pk=row.pk).update(expire_date=row.expire_date)
        with freeze_time(timezone.now() + timedelta(hours=8, minutes=1)):
            # the backend refuses it; the app then sends people to the sign-in page as for any signed-out visit
            assert client.get("/api/users/me/").status_code == 401

    @pytest.mark.django_db
    def test_god_mode_lasts_fifteen_minutes_is_enforced_and_recorded(self, workspace, instance):
        admin = person(workspace, role=20)
        InstanceAdmin.objects.create(user=admin, role=20, instance=Instance.objects.first())
        client = browser()
        client.post("/api/instances/admins/sign-in/", {"email": admin.email, "password": PASSWORD})
        session = client.get("/api/instances/admins/session/").json()
        assert session["is_authenticated"] is True
        assert (
            timedelta(minutes=14)
            < (timezone.datetime.fromisoformat(session["expires_at"]) - timezone.now())
            <= timedelta(minutes=15)
        )
        assert events(workspace, "god-mode-sign-in").exists()

        # changes made in Super Admin are recorded
        response = client.patch("/api/instances/", {"instance_name": "Eaglelion"}, content_type="application/json")
        assert response.status_code == 200
        assert events(workspace, "god-mode-change").exists()

        with freeze_time(timezone.now() + timedelta(minutes=16)):
            # whatever the browser still sends, privileged access has ended
            assert client.get("/api/instances/admins/me/").status_code in (401, 403)
            assert client.get("/api/instances/admins/session/").json()["is_authenticated"] is False
        assert events(workspace, "god-mode-expired").count() == 1

    @pytest.mark.django_db
    def test_instance_details_are_only_for_instance_admins(self, workspace, instance):
        Instance.objects.update(whitelist_emails="allowed@example.test", domain="internal.example.test")
        # signed out, as the sign-in page asks: only whether the instance is set up
        public = browser().get("/api/instances/").json()["instance"]
        assert set(public) == {"is_setup_done", "is_activated", "workspaces_exist"}

        admin = person(workspace, role=20)
        InstanceAdmin.objects.create(user=admin, role=20, instance=Instance.objects.first())
        client = browser()
        client.post("/api/instances/admins/sign-in/", {"email": admin.email, "password": PASSWORD})
        full = client.get("/api/instances/").json()["instance"]
        assert full["whitelist_emails"] == "allowed@example.test" and full["instance_id"]

    @pytest.mark.django_db
    def test_god_mode_length_is_configurable(self, workspace, instance, settings):
        settings.ADMIN_SESSION_COOKIE_AGE = 120
        admin = person(workspace, role=20)
        InstanceAdmin.objects.create(user=admin, role=20, instance=Instance.objects.first())
        client = browser()
        client.post("/api/instances/admins/sign-in/", {"email": admin.email, "password": PASSWORD})
        expires = timezone.datetime.fromisoformat(client.get("/api/instances/admins/session/").json()["expires_at"])
        assert expires - timezone.now() <= timedelta(minutes=2)


# ---------------------------------------------------------------------------------------------- two-factor


def enrol(client):
    secret = client.post("/api/users/me/two-factor/setup/").json()["secret"]
    client.post(
        "/api/users/me/two-factor/verify/",
        {"code": totp.code_at(secret, totp.current_step())},
        content_type="application/json",
    )
    return secret


@pytest.mark.contract
class TestWorkspaceTwoFactor:
    @pytest.fixture(autouse=True)
    def two_factor_on(self, settings):
        settings.TWO_FACTOR_REQUIRED = True
        settings.TWO_FACTOR_REQUIRED_FOR_EVERYONE = False

    def url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/security/"

    def require(self, workspace, member, value=True):
        WorkspaceMember.objects.filter(workspace=workspace, member=member).update(require_two_factor=value)

    @pytest.mark.django_db
    def test_nobody_is_asked_for_a_code_unless_an_admin_requires_it(self, workspace):
        member = person(workspace)
        client = signed_in(member)
        enrol(client)
        # set up an authenticator, but nobody requires it: a new sign-in isn't asked for a code
        again = signed_in(member)
        assert again.get("/api/users/me/").status_code == 200
        assert again.get("/api/users/me/two-factor/").json()["required"] is False

    @pytest.mark.django_db
    def test_a_required_member_is_held_until_they_confirm_including_open_sessions(self, workspace):
        member = person(workspace)
        client = signed_in(member)
        assert client.get("/api/users/me/").status_code == 200
        self.require(workspace, member)
        blocked = client.get(f"/api/workspaces/{workspace.slug}/projects/")
        assert blocked.status_code == 403 and blocked.json()["code"] == "TWO_FACTOR_REQUIRED"
        status = client.get("/api/users/me/two-factor/").json()
        assert status["required"] is True and status["required_by"] == [workspace.name]
        enrol(client)
        assert client.get(f"/api/workspaces/{workspace.slug}/projects/").status_code == 200
        # no longer required: not asked again
        self.require(workspace, member, False)
        assert signed_in(member).get("/api/users/me/").status_code == 200

    @pytest.mark.django_db
    def test_admins_require_it_one_by_one_or_in_bulk_and_it_is_logged(self, workspace, create_user):
        hana, dawit, sara = person(workspace), person(workspace), person(workspace)
        admin = signed_in(create_user)
        url = self.url(workspace)

        state = admin.get(url).json()
        assert state["members_total"] == 4 and state["members_required"] == 0
        assert {m["id"] for m in state["members"]} >= {str(hana.id), str(dawit.id), str(sara.id)}

        one = admin.patch(url, {"member_ids": [str(hana.id)], "require": True}, content_type="application/json")
        assert one.status_code == 200 and one.json()["changed"] == 1
        required = {m["id"] for m in one.json()["members"] if m["required"]}
        assert required == {str(hana.id)}

        bulk = admin.patch(
            url,
            {"member_ids": [str(hana.id), str(dawit.id), str(sara.id)], "require": True},
            content_type="application/json",
        )
        assert bulk.json()["changed"] == 2 and bulk.json()["members_required"] == 3
        assert events(workspace, "two-factor-required").count() == 3

        off = admin.patch(url, {"all": True, "require": False}, content_type="application/json")
        assert off.json()["members_required"] == 0 and off.json()["changed"] == 3
        assert events(workspace, "two-factor-not-required").count() == 3

    @pytest.mark.django_db
    def test_admins_cant_lock_themselves_out_and_members_cant_change_it(self, workspace, create_user):
        member = person(workspace)
        url = self.url(workspace)
        assert (
            client_for(member).patch(url, {"member_ids": [str(member.id)], "require": True}, format="json").status_code
            == 403
        )

        admin = signed_in(create_user)
        refused = admin.patch(url, {"all": True, "require": True}, content_type="application/json")
        assert refused.status_code == 400 and refused.json()["code"] == "ADMIN_TWO_FACTOR_REQUIRED"
        assert not WorkspaceMember.objects.filter(workspace=workspace, require_two_factor=True).exists()
        # others can be required without the admin's own authenticator
        others = admin.patch(url, {"member_ids": [str(member.id)], "require": True}, content_type="application/json")
        assert others.status_code == 200
        enrol(admin)
        assert admin.patch(url, {"all": True, "require": True}, content_type="application/json").status_code == 200

    @pytest.mark.django_db
    def test_bad_requests_and_people_outside_the_workspace_are_refused(self, workspace, create_user):
        admin = signed_in(create_user)
        url = self.url(workspace)
        outsider = person()
        for body in (
            {"member_ids": [str(outsider.id)], "require": True},
            {"member_ids": [], "require": True},
            {"member_ids": "everyone", "require": True},
            {"all": True, "require": "yes"},
        ):
            assert admin.patch(url, body, content_type="application/json").status_code == 400


# ---------------------------------------------------------------------------------------------- activity log


@pytest.mark.contract
class TestSixMonthLog:
    def entry(self, workspace, actor, when):
        return WorkspaceActivityLog.objects.create(
            workspace=workspace,
            actor=actor,
            action="create",
            resource_type="project",
            resource_name="Wallet",
            method="POST",
            path="/x",
            status_code=201,
            created_at=when,
        )

    @pytest.mark.django_db
    def test_six_months_are_shown_by_month_then_day(self, workspace, create_user, session_client):
        from plane.bgtasks.activity_log_task import trim_activity_logs

        with freeze_time("2026-02-10 09:00:00"):
            now = timezone.now()
            self.entry(workspace, create_user, now)
            self.entry(workspace, create_user, now - timedelta(days=12))  # 29 January, across the year end
            self.entry(workspace, create_user, now - timedelta(days=50))  # 22 December 2025
            self.entry(workspace, create_user, now - timedelta(days=170))  # 24 August 2025
            old = self.entry(workspace, create_user, now - timedelta(days=200))  # older than six months
            data = session_client.get(f"/api/workspaces/{workspace.slug}/activity-log/").data
            assert [day["date"] for day in data["days"]] == ["2026-02-10", "2026-01-29", "2025-12-22", "2025-08-24"]
            months = [(month["month"], month["total"]) for month in data["months"]]
            assert months == [
                ("2026-02", 1),
                ("2026-01", 1),
                ("2025-12", 1),
                ("2025-11", 0),
                ("2025-10", 0),
                ("2025-09", 0),
                ("2025-08", 1),
            ]
            assert data["since"] == "2025-08-10"
            # a day from the oldest month opens like any other
            day = session_client.get(f"/api/workspaces/{workspace.slug}/activity-log/", {"date": "2025-08-24"}).data
            assert day["total"] == 1
            trim_activity_logs()
        assert not WorkspaceActivityLog.objects.filter(pk=old.pk).exists()
        assert WorkspaceActivityLog.objects.filter(workspace=workspace).count() == 4

    @pytest.mark.django_db
    def test_last_seen_shows_when_the_account_was_created(self, workspace, create_user, session_client):
        newcomer = person(workspace)
        User.objects.filter(pk=newcomer.pk).update(date_joined=timezone.now() - timedelta(days=40), last_login=None)
        members = session_client.get(f"/api/workspaces/{workspace.slug}/activity-log/").data["members"]
        row = next(member for member in members if member["id"] == str(newcomer.id))
        assert row["last_login"] is None
        assert (timezone.now() - row["account_created"]).days == 40


# ---------------------------------------------------------------------------------------------- announcement


@pytest.mark.contract
class TestAnnouncement:
    def url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/announcement/"

    @pytest.mark.django_db
    def test_admins_set_it_up_and_members_see_it_only_while_it_is_on(self, workspace, session_client):
        member = client_for(person(workspace))
        assert member.get(self.url(workspace)).data == {"shown": None, "settings": None}

        # can't be switched on without a title
        refused = session_client.patch(self.url(workspace), {"is_enabled": True}, format="json")
        assert refused.status_code == 400

        saved = session_client.patch(
            self.url(workspace),
            {"format": "text", "kind": "critical", "title": "Rotate your passwords", "description": "By Friday."},
            format="json",
        )
        assert saved.status_code == 200 and saved.data["is_enabled"] is False
        assert member.get(self.url(workspace)).data["shown"] is None

        session_client.patch(self.url(workspace), {"is_enabled": True}, format="json")
        shown = member.get(self.url(workspace)).data["shown"]
        assert shown["kind"] == "critical" and shown["title"] == "Rotate your passwords"

        # switching it off hides it but keeps what was written
        session_client.patch(self.url(workspace), {"is_enabled": False}, format="json")
        assert member.get(self.url(workspace)).data["shown"] is None
        assert session_client.get(self.url(workspace)).data["settings"]["title"] == "Rotate your passwords"

        for kind in ("info", "success", "critical"):
            assert session_client.patch(self.url(workspace), {"kind": kind}, format="json").status_code == 200
        assert session_client.patch(self.url(workspace), {"kind": "purple"}, format="json").status_code == 400
        assert member.patch(self.url(workspace), {"is_enabled": True}, format="json").status_code == 403

    @pytest.mark.django_db
    def test_an_image_banner_needs_a_finished_upload(self, workspace, session_client):
        with mock.patch(
            "plane.app.views.workspace.announcement.S3Storage.generate_presigned_post",
            return_value={"url": "http://minio/uploads", "fields": {}},
        ):
            created = session_client.post(
                f"{self.url(workspace)}image/", {"name": "banner.png", "type": "image/png", "size": 2048}, format="json"
            )
        assert created.status_code == 201
        asset_id = created.data["asset_id"]
        assert (
            session_client.post(
                f"{self.url(workspace)}image/", {"name": "x.exe", "type": "application/x-msdownload", "size": 10}
            ).status_code
            == 400
        )

        # not uploaded yet: it can't be used
        response = session_client.patch(
            self.url(workspace), {"format": "image", "image_asset_id": asset_id, "is_enabled": True}, format="json"
        )
        assert response.status_code == 400

        with mock.patch(
            "plane.app.views.workspace.announcement.S3Storage.get_object_metadata", return_value={"ContentLength": 1}
        ):
            assert session_client.patch(f"{self.url(workspace)}image/{asset_id}/").status_code == 200
        response = session_client.patch(
            self.url(workspace), {"format": "image", "image_asset_id": asset_id, "is_enabled": True}, format="json"
        )
        assert response.status_code == 200
        shown = session_client.get(self.url(workspace)).data["shown"]
        assert shown["format"] == "image" and asset_id in shown["image_url"]

        # the image going missing hides the banner instead of showing a broken one
        FileAsset.objects.filter(pk=asset_id).update(is_deleted=True)
        assert session_client.get(self.url(workspace)).data["shown"] is None
        assert WorkspaceAnnouncement.objects.get(workspace=workspace).is_enabled is True

    @pytest.mark.django_db
    def test_input_checks_and_image_previews(self, workspace, session_client):
        url = self.url(workspace)
        for bad in (
            {"format": "video"},
            {"title": "T" * 161},
            {"description": "D" * 1001},
            {"is_enabled": "yes"},
            {"image_asset_id": str(uuid4())},
        ):
            assert session_client.patch(url, bad, format="json").status_code == 400, bad
        assert session_client.patch(url, {"image_asset_id": None}, format="json").status_code == 200
        for size in ("big", 0, 10**12):
            body = {"name": "b.png", "type": "image/png", "size": size}
            assert session_client.post(f"{url}image/", body, format="json").status_code == 400
        with mock.patch(
            "plane.app.views.workspace.announcement.S3Storage.generate_presigned_post",
            return_value={"url": "http://minio/uploads", "fields": {}},
        ):
            asset_id = session_client.post(
                f"{url}image/", {"name": "b.png", "type": "image/png", "size": 10}, format="json"
            ).data["asset_id"]
        with mock.patch("plane.app.views.workspace.announcement.S3Storage.get_object_metadata", return_value=None):
            assert session_client.patch(f"{url}image/{asset_id}/").status_code == 400  # never reached storage
        assert session_client.get(f"{url}image/{asset_id}/").status_code == 404  # not uploaded
        assert session_client.get(f"{url}image/").status_code == 404  # no banner image yet
        member = client_for(person(workspace))
        assert member.get(f"{url}image/{asset_id}/").status_code == 403
        FileAsset.objects.filter(pk=asset_id).update(is_uploaded=True)
        with mock.patch(
            "plane.app.views.workspace.announcement.S3Storage.generate_presigned_url", return_value="http://minio/b"
        ):
            assert session_client.get(f"{url}image/{asset_id}/").status_code == 302

    def switch_on(self, workspace, session_client, title="Rotate your passwords"):
        response = session_client.patch(
            self.url(workspace), {"format": "text", "title": title, "is_enabled": True}, format="json"
        )
        assert response.status_code == 200
        return response.data["updated_at"]

    @pytest.mark.django_db
    def test_marking_it_read_hides_it_for_that_person_only_until_it_changes(self, workspace, session_client):
        self.switch_on(workspace, session_client)
        reader, other = person(workspace), person(workspace, role=5)
        reader_client, other_client = client_for(reader), client_for(other)
        shown = reader_client.get(self.url(workspace)).data["shown"]
        assert shown["title"] == "Rotate your passwords"

        read = reader_client.post(f"{self.url(workspace)}read/", {"updated_at": shown["updated_at"]}, format="json")
        assert read.status_code == 200
        assert reader_client.get(self.url(workspace)).data["shown"] is None
        # other people, guests included, still see it
        assert other_client.get(self.url(workspace)).data["shown"]["title"] == "Rotate your passwords"
        assert other_client.post(f"{self.url(workspace)}read/", {}, format="json").status_code == 200
        assert other_client.get(self.url(workspace)).data["shown"] is None

        # reading it twice keeps one record
        assert reader_client.post(f"{self.url(workspace)}read/", {}, format="json").status_code == 200
        assert WorkspaceAnnouncementRead.objects.filter(workspace=workspace, user=reader).count() == 1

        # an admin's change shows it again
        session_client.patch(self.url(workspace), {"title": "Rotate them today"}, format="json")
        assert reader_client.get(self.url(workspace)).data["shown"]["title"] == "Rotate them today"
        # admins still get the settings whether or not they read it
        assert session_client.post(f"{self.url(workspace)}read/", {}, format="json").status_code == 200
        admin_view = session_client.get(self.url(workspace)).data
        assert admin_view["shown"] is None and admin_view["settings"]["title"] == "Rotate them today"

    @pytest.mark.django_db
    def test_a_change_made_while_reading_still_shows(self, workspace, session_client):
        seen = self.switch_on(workspace, session_client, title="First")
        reader = client_for(person(workspace))
        session_client.patch(self.url(workspace), {"title": "Second"}, format="json")
        # the reader marks the version they saw; the newer one still reaches them
        assert reader.post(f"{self.url(workspace)}read/", {"updated_at": seen}, format="json").status_code == 200
        assert reader.get(self.url(workspace)).data["shown"]["title"] == "Second"
        # a time in the future never hides later changes
        future = (timezone.now() + timedelta(days=30)).isoformat()
        assert reader.post(f"{self.url(workspace)}read/", {"updated_at": future}, format="json").status_code == 200
        assert reader.get(self.url(workspace)).data["shown"] is None
        session_client.patch(self.url(workspace), {"title": "Third"}, format="json")
        assert reader.get(self.url(workspace)).data["shown"]["title"] == "Third"
        # a time without a zone is taken as UTC
        naive = timezone.now().replace(tzinfo=None).isoformat()
        assert reader.post(f"{self.url(workspace)}read/", {"updated_at": naive}, format="json").status_code == 200
        assert reader.get(self.url(workspace)).data["shown"] is None

    @pytest.mark.django_db
    def test_read_input_checks(self, workspace, session_client):
        url = f"{self.url(workspace)}read/"
        member = client_for(person(workspace))
        assert member.post(url, {}, format="json").status_code == 404  # nothing to read yet
        self.switch_on(workspace, session_client)
        assert member.post(url, {"updated_at": "yesterday"}, format="json").status_code == 400
        assert client_for(person()).post(url, {}, format="json").status_code == 403  # not a member


# ---------------------------------------------------------------------------------------------- password reset


@pytest.mark.contract
class TestPasswordResetWithCode:
    @pytest.fixture(autouse=True)
    def smtp(self):
        with mock.patch(
            "plane.authentication.views.app.password_management.get_configuration_value",
            return_value=("smtp.example.com",),
        ):
            yield

    def ask(self, client, email):
        with mock.patch("plane.authentication.views.app.password_management.password_reset_code.delay") as send:
            response = client.post("/auth/forgot-password/", {"email": email}, format="json")
        return response, (send.call_args.args[1] if send.called else None)

    def verify(self, client, email, code):
        return client.post("/auth/forgot-password/verify/", {"email": email, "code": code}, format="json")

    def complete(self, client, email, token, password=NEW_PASSWORD):
        with mock.patch("plane.authentication.views.app.password_management.password_reset_done.delay"):
            return client.post(
                "/auth/forgot-password/complete/",
                {"email": email, "token": token, "password": password, "confirm_password": password},
                format="json",
            )

    @pytest.mark.django_db
    def test_the_whole_reset_signs_out_every_session(self, workspace, instance):
        user = person(workspace)
        signed_in(user)  # an open session elsewhere
        assert Session.objects.filter(user_id=str(user.id)).exists()
        client = APIClient()
        response, code = self.ask(client, user.email)
        assert response.status_code == 200 and len(code) == 6

        verified = self.verify(client, user.email, code)
        assert verified.status_code == 200
        # the code can't be used twice
        assert self.verify(client, user.email, code).json()["code"] == "CODE_EXPIRED"

        token = verified.json()["token"]
        assert self.complete(client, user.email, token, "password").json()["code"] == "PASSWORD_TOO_WEAK"
        assert self.complete(client, user.email, token).status_code == 200
        # the reset token works once
        assert self.complete(client, user.email, token).json()["code"] == "RESET_EXPIRED"

        user.refresh_from_db()
        assert user.check_password(NEW_PASSWORD)
        assert not Session.objects.filter(user_id=str(user.id)).exists()
        assert events(workspace, "password-reset").exists()

    @pytest.mark.django_db
    def test_unknown_addresses_get_the_same_answer(self, instance):
        user = person()
        client = APIClient()
        known, code = self.ask(client, user.email)
        unknown, no_code = self.ask(client, "nobody-here@example.com")
        assert known.status_code == unknown.status_code == 200
        assert known.json() == unknown.json()
        assert code and no_code is None
        # without a code nothing can be changed
        assert self.complete(client, "nobody-here@example.com", "guess").json()["code"] == "RESET_EXPIRED"
        assert self.complete(client, user.email, "guess").json()["code"] == "RESET_EXPIRED"
        # nor do wrong codes tell the two apart: both are "wrong", then both lock after the same number of tries
        wrong = "000000" if code != "000000" else "111111"
        # (the per-address code limits are under test here, not the per-IP request limit)
        with mock.patch("plane.authentication.rate_limit.AuthenticationThrottle.allow_request", return_value=True):
            for attempt in range(password_reset.MAX_ATTEMPTS):
                known_try = self.verify(client, user.email, wrong)
                unknown_try = self.verify(client, "nobody-here@example.com", wrong)
                assert known_try.status_code == unknown_try.status_code
                assert known_try.json() == unknown_try.json()
                expected = "CODE_LOCKED" if attempt == password_reset.MAX_ATTEMPTS - 1 else "INVALID_CODE"
                assert known_try.json()["code"] == expected

    @pytest.mark.django_db
    def test_wrong_codes_lock_the_code_and_old_codes_expire(self, instance):
        user = person()
        client = APIClient()
        _, code = self.ask(client, user.email)
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(4):
            assert self.verify(client, user.email, wrong).json()["code"] == "INVALID_CODE"
        assert self.verify(client, user.email, wrong).json()["code"] == "CODE_LOCKED"
        # even the right code no longer works
        assert self.verify(client, user.email, code).json()["code"] == "CODE_EXPIRED"

        with freeze_time(timezone.now() + timedelta(minutes=2)):
            _, fresh = self.ask(client, user.email)
        with freeze_time(timezone.now() + timedelta(minutes=13)):
            assert self.verify(client, user.email, fresh).json()["code"] == "CODE_EXPIRED"

    @pytest.mark.django_db
    def test_codes_can_only_be_resent_after_a_wait(self, instance):
        user = person()
        client = APIClient()
        first, _ = self.ask(client, user.email)
        again, code = self.ask(client, user.email)
        assert first.status_code == 200
        assert again.status_code == 429 and code is None
        # the same limit applies to addresses without an account, so it reveals nothing
        self.ask(client, "nobody-here@example.com")
        assert self.ask(client, "nobody-here@example.com")[0].status_code == 429

    @pytest.mark.django_db
    def test_old_reset_links_no_longer_change_passwords(self, instance):
        user = person()
        response = Client().post("/auth/reset-password/abc/def/", {"password": NEW_PASSWORD})
        assert response.status_code == 302 and "forgot-password" in response["Location"]
        user.refresh_from_db()
        assert user.check_password(PASSWORD)

    @pytest.mark.django_db
    def test_two_factor_still_applies_after_a_reset(self, workspace, instance, settings):
        settings.TWO_FACTOR_REQUIRED = True
        user = person(workspace)
        WorkspaceMember.objects.filter(workspace=workspace, member=user).update(require_two_factor=True)
        UserTwoFactor.objects.create(user=user, secret="x", confirmed_at=timezone.now())
        client = APIClient()
        _, code = self.ask(client, user.email)
        token = self.verify(client, user.email, code).json()["token"]
        assert self.complete(client, user.email, token).status_code == 200
        web = browser()
        web.post("/auth/sign-in/", {"email": user.email, "password": NEW_PASSWORD})
        assert web.get(f"/api/workspaces/{workspace.slug}/projects/").json()["code"] == "TWO_FACTOR_REQUIRED"
