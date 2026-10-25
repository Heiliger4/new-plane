"""My account: session, settings, onboarding, linked sign-ins (no tokens shown), email change and leaving."""

from unittest import mock
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    Account,
    Profile,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def person(prefix="me"):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name="M")
    Profile.objects.get_or_create(user=user)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.mark.contract
class TestMyAccount:
    @pytest.mark.django_db
    def test_session_settings_and_flags(self, db):
        assert APIClient().get("/api/users/session/").data == {"is_authenticated": False}
        user, client = person()
        session = client.get("/api/users/session/").data
        assert session["is_authenticated"] and session["user"]["email"] == user.email
        assert client.get("/api/users/me/settings/").data["email"] == user.email
        assert client.get("/api/users/me/instance-admin/").data == {"is_instance_admin": False}
        assert client.patch("/api/users/me/onboard/", {"is_onboarded": True}, format="json").status_code == 200
        assert (
            client.patch("/api/users/me/tour-completed/", {"is_tour_completed": True}, format="json").status_code == 200
        )
        profile = Profile.objects.get(user=user)
        assert profile.is_onboarded and profile.is_tour_completed
        assert client.get("/api/users/me/profile/").status_code == 200
        changed = client.patch(
            "/api/users/me/profile/", {"role": "Engineer", "theme": {"theme": "dark"}}, format="json"
        )
        assert changed.status_code == 200 and changed.data["role"] == "Engineer"
        assert client.patch("/api/users/me/profile/", {"is_onboarded": "maybe"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_linked_sign_ins_never_show_tokens(self, db):
        user, client = person()
        other, _ = person("other")
        mine = Account.objects.create(
            user=user,
            provider="google",
            provider_account_id="g-1",
            access_token="secret-access",
            refresh_token="secret-refresh",
            id_token="secret-id",
        )
        theirs = Account.objects.create(user=other, provider="github", provider_account_id="gh-2", access_token="x")
        listed = client.get("/api/users/me/accounts/")
        assert listed.status_code == 200 and [a["provider"] for a in listed.data] == ["google"]
        detail = client.get(f"/api/users/me/accounts/{mine.id}/")
        assert detail.status_code == 200
        assert "secret" not in str(listed.data) + str(detail.data)
        assert client.get(f"/api/users/me/accounts/{theirs.id}/").status_code == 404
        assert client.delete(f"/api/users/me/accounts/{theirs.id}/").status_code == 404
        assert client.delete(f"/api/users/me/accounts/{mine.id}/").status_code == 204
        assert Account.objects.filter(pk=theirs.pk).exists() and not Account.objects.filter(pk=mine.pk).exists()


@pytest.mark.contract
class TestChangingMyEmail:
    @pytest.mark.django_db
    def test_bad_requests(self, db):
        user, client = person()
        url = "/api/users/me/email/generate-code/"
        assert client.post(url, {"email": ""}, format="json").status_code == 400
        assert client.post(url, {"email": "not-an-email"}, format="json").status_code == 400
        assert client.post(url, {"email": user.email}, format="json").status_code == 400
        update = "/api/users/me/email/"
        assert client.patch(update, {"email": "new@example.com"}, format="json").status_code == 400  # no code
        assert client.patch(update, {"email": "new@example.com", "code": "000000"}, format="json").status_code == 400
        user.refresh_from_db()
        assert user.email.startswith("me-")

    @pytest.mark.django_db
    def test_an_address_taken_after_the_code_was_sent(self, db):
        user, client = person()
        with mock.patch("plane.app.views.user.base.email_change_codes.verify_code", return_value=("ok", None)):
            person("taken")
            taken = User.objects.filter(email__startswith="taken-").first().email
            response = client.patch("/api/users/me/email/", {"email": taken, "code": "123456"}, format="json")
        assert response.status_code == 400
        user.refresh_from_db()
        assert user.email != taken


@pytest.mark.contract
class TestLeaving:
    @pytest.fixture
    def admin(self, db, workspace):
        user, client = person("admin")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=20)
        return user, client

    def leave(self, client):
        with mock.patch("plane.app.views.user.base.user_deactivation_email.delay"):
            return client.delete("/api/users/me/")

    @pytest.mark.django_db
    def test_instance_admins_cannot_leave(self, admin):
        user, client = admin
        InstanceAdmin.objects.create(
            user=user,
            instance=Instance.objects.first()
            or Instance.objects.create(
                instance_name="Test", instance_id=uuid4().hex, current_version="1", last_checked_at=timezone.now()
            ),
        )
        assert self.leave(client).status_code == 400

    @pytest.mark.django_db
    def test_the_only_admin_of_a_busy_workspace_cannot_leave(self, admin, workspace):
        user, client = admin
        WorkspaceMember.objects.filter(workspace=workspace).exclude(member=user).update(role=15)
        colleague, _ = person("colleague")
        WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=15)
        assert self.leave(client).status_code == 400
        user.refresh_from_db()
        assert user.is_active

    @pytest.mark.django_db
    def test_the_only_admin_of_a_busy_project_cannot_leave(self, admin, workspace, create_user):
        user, client = admin
        project = Project.objects.create(name="Mine", identifier="MIN", workspace=workspace)
        ProjectMember.objects.create(project=project, member=user, role=20, is_active=True)
        colleague, _ = person("colleague")
        WorkspaceMember.objects.create(workspace=workspace, member=colleague, role=15)
        ProjectMember.objects.create(project=project, member=colleague, role=15, is_active=True)
        # workspace admins are project admins too, so make the workspace's other admins plain members here
        WorkspaceMember.objects.filter(workspace=workspace).exclude(member=user).update(role=15)
        ProjectMember.objects.filter(project=project).exclude(member=user).update(role=15)
        assert self.leave(client).status_code == 400
        assert ProjectMember.objects.get(project=project, member=user).is_active

    @pytest.mark.django_db
    def test_an_admin_leaves_when_another_admin_stays(self, admin, workspace, create_user):
        user, client = admin
        project = Project.objects.create(name="Shared", identifier="SHR", workspace=workspace)
        ProjectMember.objects.create(project=project, member=user, role=20, is_active=True)
        ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
        solo = Workspace.objects.create(name="Solo", slug=f"solo-{uuid4().hex[:6]}", owner=user)
        WorkspaceMember.objects.create(workspace=solo, member=user, role=20)
        assert self.leave(client).status_code == 204
        user.refresh_from_db()
        assert not user.is_active
        assert not ProjectMember.objects.get(project=project, member=user).is_active
        assert not WorkspaceMember.objects.filter(member=user, is_active=True).exists()
