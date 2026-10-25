"""Workspace invitations: nobody invites above their own role (not even by editing an invitation), and joining."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import GlobalTeam, User, Workspace, WorkspaceMember, WorkspaceMemberInvite


def person(workspace=None, role=15, email=None):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=email or f"wi-{uid}@eaglelionsystems.com", username=f"wi_{uid}", first_name="W")
    if workspace is not None:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture(autouse=True)
def no_mail():
    with mock.patch("plane.app.views.workspace.invite.workspace_invitation.delay") as delay:
        yield delay


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    member_user, member = person(workspace)
    return {
        "workspace": workspace,
        "admin": admin,
        "member": member,
        "base": f"/api/workspaces/{workspace.slug}/invitations/",
    }


def invite(client, url, email, role=5, **extra):
    return client.post(url, {"emails": [{"email": email, "role": role, **extra}]}, format="json")


@pytest.mark.contract
class TestInviting:
    @pytest.mark.django_db
    def test_admin_invites_and_the_email_is_sent(self, setup, no_mail):
        response = invite(setup["admin"], setup["base"], "New@Example.com", role=20)
        assert response.status_code == 200
        invitation = WorkspaceMemberInvite.objects.get(workspace=setup["workspace"])
        assert invitation.email == "new@example.com" and invitation.role == 20
        no_mail.assert_called_once()
        listed = setup["admin"].get(setup["base"])
        assert listed.status_code == 200 and listed.data[0]["email"] == "new@example.com"

    @pytest.mark.django_db
    def test_refusals(self, setup):
        url, admin = setup["base"], setup["admin"]
        assert admin.post(url, {"emails": []}, format="json").status_code == 400
        assert invite(admin, url, "not-an-email").status_code == 400
        existing, _ = person(setup["workspace"])
        assert invite(admin, url, existing.email).status_code == 400
        assert invite(admin, url, "x@example.com", global_team_id=str(uuid4())).status_code == 400
        # a member invites up to their own role only
        assert invite(setup["member"], url, "boss@example.com", role=20).status_code == 400
        assert invite(setup["member"], url, "peer@example.com", role=15).status_code == 200

    @pytest.mark.django_db
    def test_nobody_raises_an_invitation_above_their_own_role(self, setup):
        invite(setup["member"], setup["base"], "friend@example.com", role=15)
        invitation = WorkspaceMemberInvite.objects.get(email="friend@example.com")
        url = f"{setup['base']}{invitation.id}/"
        assert setup["member"].patch(url, {"role": 20}, format="json").status_code == 400
        assert setup["member"].patch(url, {"role": "boss"}, format="json").status_code == 400
        assert setup["admin"].patch(url, {"role": 7}, format="json").status_code == 400
        assert WorkspaceMemberInvite.objects.get(pk=invitation.pk).role == 15
        assert setup["member"].patch(url, {"role": 5}, format="json").status_code == 200
        assert setup["admin"].patch(url, {"role": 20}, format="json").status_code == 200
        assert WorkspaceMemberInvite.objects.get(pk=invitation.pk).role == 20
        other_ws = Workspace.objects.create(name="O", slug=f"o-{uuid4().hex[:6]}", owner=person()[0])
        foreign_team = GlobalTeam.objects.create(workspace=other_ws, name="Theirs")
        assert setup["admin"].patch(url, {"global_team": str(foreign_team.id)}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_withdrawing(self, setup):
        invite(setup["admin"], setup["base"], "gone@example.com")
        invitation = WorkspaceMemberInvite.objects.get(email="gone@example.com")
        assert setup["admin"].get(f"{setup['base']}{invitation.id}/").status_code == 200
        assert setup["admin"].delete(f"{setup['base']}{invitation.id}/").status_code == 204
        assert not WorkspaceMemberInvite.objects.filter(pk=invitation.pk).exists()

    @pytest.mark.django_db
    def test_guests_and_outsiders_cannot_invite(self, setup):
        _, guest = person(setup["workspace"], role=5)
        _, outsider = person()
        for client in (guest, outsider):
            assert invite(client, setup["base"], "x@example.com").status_code == 403
            assert client.get(setup["base"]).status_code == 403


@pytest.mark.contract
class TestJoining:
    def invitation(self, setup, email, role=15):
        invite(setup["admin"], setup["base"], email, role=role)
        return WorkspaceMemberInvite.objects.get(email=email.lower())

    @pytest.mark.django_db
    def test_the_invited_person_joins_with_the_invited_role(self, setup):
        invitation = self.invitation(setup, "joiner@example.com")
        joiner, client = person(email="joiner@example.com")
        url = f"{setup['base']}{invitation.id}/join/"
        assert client.get(url).status_code == 200 and "token" not in client.get(url).data
        response = client.post(url, {"token": invitation.token, "accepted": True}, format="json")
        assert response.status_code == 200
        assert WorkspaceMember.objects.get(workspace=setup["workspace"], member=joiner).role == 15
        assert not WorkspaceMemberInvite.objects.filter(pk=invitation.pk).exists()

    @pytest.mark.django_db
    def test_only_the_invited_person_with_the_token(self, setup):
        invitation = self.invitation(setup, "target@example.com")
        url = f"{setup['base']}{invitation.id}/join/"
        _, intruder = person(email="intruder@example.com")
        assert intruder.post(url, {"token": invitation.token, "accepted": True}, format="json").status_code == 403
        _, target = person(email="target@example.com")
        assert target.post(url, {"token": "wrong", "accepted": True}, format="json").status_code == 403
        assert APIClient().post(url, {"token": invitation.token}, format="json").status_code == 401

    @pytest.mark.django_db
    def test_declining_and_answering_twice(self, setup):
        invitation = self.invitation(setup, "maybe@example.com")
        url = f"{setup['base']}{invitation.id}/join/"
        _, client = person(email="maybe@example.com")
        assert client.post(url, {"token": invitation.token, "accepted": False}, format="json").status_code == 200
        assert client.post(url, {"token": invitation.token, "accepted": True}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_my_invitations_and_accepting_several(self, setup):
        self.invitation(setup, "many@example.com", role=5)
        user, client = person(email="many@example.com")
        mine = client.get("/api/users/me/workspaces/invitations/")
        assert mine.status_code == 200 and len(mine.data) == 1
        accepted = client.post(
            "/api/users/me/workspaces/invitations/", {"invitations": [mine.data[0]["id"]]}, format="json"
        )
        assert accepted.status_code == 204
        assert WorkspaceMember.objects.get(workspace=setup["workspace"], member=user).role == 5
