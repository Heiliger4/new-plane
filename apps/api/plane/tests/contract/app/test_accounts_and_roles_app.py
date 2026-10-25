"""Creating an account with any of the workspace's roles, and who may deactivate their own account."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import User, WorkspaceMember, WorkspaceRole
from plane.utils.permissions.access import ensure_roles

PASSWORD = "Temp-Pass-1234!"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
class TestCreateAccountWithAnyRole:
    @pytest.mark.django_db
    def test_a_custom_role_is_applied(self, workspace, session_client):
        ensure_roles(workspace.id)
        role = WorkspaceRole.objects.create(
            workspace=workspace, key=f"auditor-{uuid4().hex[:6]}", name="Auditor", base_role=15
        )
        email = f"auditor-{uuid4().hex[:6]}@eaglelionsystems.com"
        with mock.patch("plane.app.views.workspace.member.direct_user_welcome_email.delay"):
            response = session_client.post(
                f"/api/workspaces/{workspace.slug}/members/create-user/",
                {
                    "email": email,
                    "first_name": "Ada",
                    "last_name": "Audit",
                    "role_id": str(role.id),
                    "password": PASSWORD,
                },
                format="json",
            )
        assert response.status_code == 201, response.data
        member = WorkspaceMember.objects.get(workspace=workspace, member__email=email)
        assert member.role == 15
        assert member.custom_role_id == role.id

    @pytest.mark.django_db
    def test_an_unknown_role_is_refused(self, workspace, session_client):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/members/create-user/",
            {
                "email": "x@eaglelionsystems.com",
                "first_name": "X",
                "last_name": "Y",
                "role_id": str(uuid4()),
                "password": PASSWORD,
            },
            format="json",
        )
        assert response.status_code == 400


@pytest.mark.contract
class TestSelfDeactivation:
    @pytest.mark.django_db
    def test_members_cannot_deactivate_their_account(self, workspace):
        uid = uuid4().hex[:8]
        user = User.objects.create(email=f"m-{uid}@eaglelionsystems.com", username=f"m_{uid}")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
        response = client_for(user).delete("/api/users/me/")
        assert response.status_code == 403
        user.refresh_from_db()
        assert user.is_active


def colleague(workspace, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"wm-{uid}@eaglelionsystems.com", username=f"wm_{uid}", first_name="W")
    return WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, is_active=True)


@pytest.mark.contract
class TestWorkspaceMemberEdits:
    def url(self, workspace, member=None):
        return f"/api/workspaces/{workspace.slug}/members/" + (f"{member.id}/" if member else "")

    @pytest.mark.django_db
    def test_reading_one_member(self, workspace, session_client):
        member = colleague(workspace)
        response = session_client.get(self.url(workspace, member))
        assert response.status_code == 200 and response.data["role"] == 15
        assert session_client.get(f"{self.url(workspace)}{uuid4()}/").status_code == 404
        guest = colleague(workspace, role=5)
        as_guest = client_for(guest.member).get(self.url(workspace, member))
        assert as_guest.status_code == 200 and "email" not in as_guest.data["member"]

    @pytest.mark.django_db
    def test_a_role_that_isnt_a_number_is_refused(self, workspace, session_client):
        member = colleague(workspace)
        assert session_client.patch(self.url(workspace, member), {"role": "boss"}, format="json").status_code == 400
        assert session_client.patch(self.url(workspace, member), {"role": 99}, format="json").status_code == 400
        assert WorkspaceMember.objects.get(pk=member.pk).role == 15

    @pytest.mark.django_db
    def test_a_new_guest_is_a_guest_in_every_project(self, workspace, session_client):
        from plane.db.models import Project, ProjectMember

        member = colleague(workspace)
        project = Project.objects.create(name="G", identifier="GST", workspace=workspace)
        ProjectMember.objects.create(project=project, member=member.member, role=20, is_active=True)
        assert session_client.patch(self.url(workspace, member), {"role": 5}, format="json").status_code == 200
        assert ProjectMember.objects.get(project=project, member=member.member).role == 5

    @pytest.mark.django_db
    def test_a_named_role_goes_when_the_base_role_changes(self, workspace, session_client):
        ensure_roles(workspace.id)
        auditor = WorkspaceRole.objects.create(
            workspace=workspace, key=f"auditor-{uuid4().hex[:6]}", name="Auditor", base_role=15
        )
        member = colleague(workspace)
        WorkspaceMember.objects.filter(pk=member.pk).update(custom_role=auditor)
        response = session_client.patch(self.url(workspace, member), {"role": 20}, format="json")
        assert response.status_code == 200, response.data
        member = WorkspaceMember.objects.get(pk=member.pk)
        assert member.role == 20 and member.custom_role_id is None

    @pytest.mark.django_db
    def test_account_creation_checks_role_and_teamspace(self, workspace, session_client):
        body = {"email": "new@eaglelionsystems.com", "first_name": "N", "last_name": "P", "password": PASSWORD}
        url = f"/api/workspaces/{workspace.slug}/members/create-user/"
        for extra in ({"role": "boss"}, {"global_team_id": "not-an-id"}, {"global_team_id": str(uuid4())}):
            assert session_client.post(url, {**body, **extra}, format="json").status_code == 400, extra
        # accounts are never created from a project
        assert session_client.post(url, {**body, "project_id": "not-an-id"}, format="json").status_code == 400
        assert not User.objects.filter(email="new@eaglelionsystems.com").exists()

    @pytest.mark.django_db
    def test_forcing_a_password_change_on_an_unknown_member(self, workspace, session_client):
        response = session_client.post(f"/api/workspaces/{workspace.slug}/members/{uuid4()}/force-password-reset/")
        assert response.status_code == 404
