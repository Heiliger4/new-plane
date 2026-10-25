"""Contract tests for direct admin user creation and forced password change
(docs/features/admin-user-creation)."""

import time
import uuid
from unittest import mock

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.authentication.middleware.forced_password_change import (
    RESTRICTED_SESSION_KEY,
    RESTRICTED_SESSION_TTL_SECONDS,
)
from plane.db.models import (
    GlobalTeam,
    GlobalTeamMember,
    Profile,
    Project,
    ProjectMember,
    User,
    UserAuditLog,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance

TEMP_PASSWORD = "Temp#Pass1"
NEW_PASSWORD = "Fresh#Pass2"


@pytest.fixture(autouse=True)
def _isolate(db):
    cache.delete_pattern("throttle_*")
    with mock.patch("plane.app.views.workspace.member.direct_user_welcome_email.delay") as welcome:
        yield welcome
    cache.delete_pattern("throttle_*")


@pytest.fixture
def setup_instance(db):
    instance, _ = Instance.objects.update_or_create(
        id=Instance.objects.first().id if Instance.objects.exists() else uuid.uuid4(),
        defaults={
            "instance_name": "Test Instance",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "domain": "http://localhost:8000",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    return instance


def make_user(prefix, password=None):
    uid = uuid.uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    if password:
        user.set_password(password)
        user.save()
    return user


def session_client(user):
    """A client that goes through the real session + middleware stack."""
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def admin_and_workspace(db):
    admin = make_user("admin")
    workspace = Workspace.objects.create(name="WS", owner=admin, slug=f"ws-{uuid.uuid4().hex[:6]}")
    WorkspaceMember.objects.create(workspace=workspace, member=admin, role=20)
    return admin, workspace


def create_payload(**overrides):
    payload = {
        "email": f"new-{uuid.uuid4().hex[:8]}@eaglelionsystems.com",
        "first_name": "New",
        "last_name": "Person",
        "role": 15,
        "password": TEMP_PASSWORD,
        "send_welcome_email": False,
    }
    payload.update(overrides)
    return payload


@pytest.mark.contract
class TestDirectUserCreation:
    def url(self, workspace):
        return f"/api/workspaces/{workspace.slug}/members/create-user/"

    def test_admin_creates_locked_onboarded_member(self, admin_and_workspace, _isolate):
        admin, workspace = admin_and_workspace
        payload = create_payload(send_welcome_email=True)

        response = session_client(admin).post(self.url(workspace), payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED, response.data
        user = User.objects.get(email=payload["email"])
        assert user.is_password_change_required is True
        assert user.check_password(TEMP_PASSWORD)
        assert WorkspaceMember.objects.get(workspace=workspace, member=user).role == 15
        profile = Profile.objects.get(user=user)
        assert profile.is_onboarded and profile.last_workspace_id == workspace.id
        assert response.data["member"]["is_password_change_required"] is True
        assert UserAuditLog.objects.filter(
            actor=admin, target_user=user, action=UserAuditLog.Action.USER_DIRECT_CREATED
        ).exists()
        _isolate.assert_called_once()

    def test_new_people_start_in_a_global_teamspace(self, admin_and_workspace):
        admin, workspace = admin_and_workspace
        default = GlobalTeam.objects.create(workspace=workspace, name="Scrum", is_default=True)
        dba = GlobalTeam.objects.create(workspace=workspace, name="DBA")

        payload = create_payload()
        assert session_client(admin).post(self.url(workspace), payload, format="json").status_code == 201
        user = User.objects.get(email=payload["email"])
        assert WorkspaceMember.objects.get(workspace=workspace, member=user).role == 15
        assert list(GlobalTeamMember.objects.filter(member=user).values_list("team_id", flat=True)) == [default.id]

        # the admin can choose the starting team instead
        payload = create_payload(global_team_id=str(dba.id))
        assert session_client(admin).post(self.url(workspace), payload, format="json").status_code == 201
        user = User.objects.get(email=payload["email"])
        assert list(GlobalTeamMember.objects.filter(member=user).values_list("team_id", flat=True)) == [dba.id]

    def test_accounts_are_never_created_from_a_project(self, admin_and_workspace):
        # people join the workspace first; projects then pick from its members
        admin, workspace = admin_and_workspace
        project = Project.objects.create(name="Netflix", identifier="NFLX", workspace=workspace)
        for project_id in (str(project.id), str(uuid.uuid4())):
            payload = create_payload(role=15, project_id=project_id)
            response = session_client(admin).post(self.url(workspace), payload, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert not User.objects.filter(email=payload["email"]).exists()
        assert not ProjectMember.objects.filter(project=project).exists()

    def test_non_admin_is_refused(self, admin_and_workspace):
        _, workspace = admin_and_workspace
        member = make_user("member")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)

        response = session_client(member).post(self.url(workspace), create_payload(), format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not UserAuditLog.objects.exists()

    def test_existing_email_conflicts(self, admin_and_workspace):
        admin, workspace = admin_and_workspace
        existing = make_user("existing")

        response = session_client(admin).post(self.url(workspace), create_payload(email=existing.email), format="json")

        assert response.status_code == status.HTTP_409_CONFLICT

    @pytest.mark.parametrize(
        "overrides",
        [
            {"password": "short1!"},
            {"password": "alllowercase1!"},
            {"password": "NoSpecial123"},
            {"role": 25},
            {"first_name": ""},
            {"email": "not-an-email"},
        ],
    )
    def test_invalid_payloads_are_rejected(self, admin_and_workspace, overrides):
        admin, workspace = admin_and_workspace

        response = session_client(admin).post(self.url(workspace), create_payload(**overrides), format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert User.objects.count() == 1


@pytest.mark.contract
class TestForcedPasswordLock:
    def test_locked_session_can_only_read_me(self, admin_and_workspace):
        _, workspace = admin_and_workspace
        user = make_user("locked", TEMP_PASSWORD)
        user.is_password_change_required = True
        user.save()
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        client = session_client(user)

        me = client.get("/api/users/me/")
        assert me.status_code == status.HTTP_200_OK
        assert me.data["is_password_change_required"] is True

        blocked = client.get(f"/api/workspaces/{workspace.slug}/members/")
        assert blocked.status_code == status.HTTP_403_FORBIDDEN
        assert blocked.json()["code"] == "FORCED_PASSWORD_CHANGE_REQUIRED"

    def test_locked_session_expires(self, admin_and_workspace):
        user = make_user("stale", TEMP_PASSWORD)
        user.is_password_change_required = True
        user.save()
        client = session_client(user)
        session = client.session
        session[RESTRICTED_SESSION_KEY] = time.time() - RESTRICTED_SESSION_TTL_SECONDS - 1
        session.save()

        response = client.get("/api/users/me/")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert "_auth_user_id" not in client.session

    def test_sign_in_redirects_locked_user_to_change_screen(self, setup_instance):
        user = make_user("signin", TEMP_PASSWORD)
        user.is_password_change_required = True
        user.save()

        response = APIClient(HTTP_USER_AGENT="Mozilla/5.0").post(
            reverse("sign-in"), {"email": user.email, "password": TEMP_PASSWORD, "next_path": "/ws/projects"}
        )

        assert response.status_code == 302
        assert "force-password-change" in response.url
        assert "projects" not in response.url


@pytest.mark.contract
class TestCompleteForcedPasswordChange:
    url = "/auth/complete-forced-password-change/"

    @pytest.fixture
    def locked_user(self, admin_and_workspace):
        _, workspace = admin_and_workspace
        user = make_user("locked", TEMP_PASSWORD)
        user.is_password_change_required = True
        user.save()
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        Profile.objects.create(user=user, is_onboarded=True, last_workspace_id=workspace.id)
        return user, workspace

    def body(self, **overrides):
        data = {"current_password": TEMP_PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
        data.update(overrides)
        return data

    def test_success_unlocks_and_redirects_to_workspace(self, locked_user):
        user, workspace = locked_user
        client = session_client(user)

        response = client.post(self.url, self.body(), format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["redirect_url"] == f"/{workspace.slug}"
        user.refresh_from_db()
        assert user.is_password_change_required is False
        assert user.check_password(NEW_PASSWORD)
        assert UserAuditLog.objects.filter(
            target_user=user, action=UserAuditLog.Action.FORCED_PASSWORD_CHANGED
        ).exists()
        # The same browser session keeps working, now unrestricted
        assert client.get(f"/api/workspaces/{workspace.slug}/members/").status_code == status.HTTP_200_OK

    @pytest.mark.parametrize(
        "overrides",
        [
            {"current_password": "Wrong#Pass1"},
            {"confirm_password": "Other#Pass3"},
            {"new_password": "weakpass", "confirm_password": "weakpass"},
            {"new_password": TEMP_PASSWORD, "confirm_password": TEMP_PASSWORD},
        ],
    )
    def test_rejections_keep_the_lock(self, locked_user, overrides):
        user, _ = locked_user

        response = session_client(user).post(self.url, self.body(**overrides), format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.is_password_change_required is True

    def test_rate_limited(self, locked_user):
        user, _ = locked_user
        client = session_client(user)
        for _ in range(5):
            client.post(self.url, self.body(current_password="Wrong#Pass1"), format="json")

        response = client.post(self.url, self.body(), format="json")

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS


@pytest.mark.contract
class TestForcePasswordReset:
    def url(self, workspace, workspace_member):
        return f"/api/workspaces/{workspace.slug}/members/{workspace_member.id}/force-password-reset/"

    def test_admin_forces_reset_and_open_session_locks(self, admin_and_workspace):
        admin, workspace = admin_and_workspace
        target = make_user("target", TEMP_PASSWORD)
        target_member = WorkspaceMember.objects.create(workspace=workspace, member=target, role=15)
        target_client = session_client(target)
        assert target_client.get(f"/api/workspaces/{workspace.slug}/members/").status_code == 200

        response = session_client(admin).post(self.url(workspace, target_member))

        assert response.status_code == status.HTTP_200_OK
        target.refresh_from_db()
        assert target.is_password_change_required is True
        assert UserAuditLog.objects.filter(
            actor=admin, target_user=target, action=UserAuditLog.Action.PASSWORD_CHANGE_FORCED
        ).exists()
        assert target_client.get(f"/api/workspaces/{workspace.slug}/members/").status_code == 403

    def test_cannot_target_self(self, admin_and_workspace):
        admin, workspace = admin_and_workspace
        own_member = WorkspaceMember.objects.get(workspace=workspace, member=admin)

        response = session_client(admin).post(self.url(workspace, own_member))

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_non_admin_is_refused(self, admin_and_workspace):
        admin, workspace = admin_and_workspace
        member = make_user("member")
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
        admin_member = WorkspaceMember.objects.get(workspace=workspace, member=admin)

        response = session_client(member).post(self.url(workspace, admin_member))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        admin.refresh_from_db()
        assert admin.is_password_change_required is False
