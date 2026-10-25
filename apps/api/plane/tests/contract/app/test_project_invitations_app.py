"""Project invitations, and what members can still do through routes that now check roles (views, intake, PUT)."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import (
    Intake,
    IssueView,
    Module,
    Project,
    ProjectMember,
    ProjectMemberInvite,
    State,
    User,
    WorkspaceMember,
)


def make_user(prefix, workspace=None, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    if workspace is not None:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Invite", identifier="INV", workspace=workspace, created_by=create_user)
    other = Project.objects.create(name="Other", identifier="OTR", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    member = make_user("member", workspace)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    guest = make_user("guest", workspace, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    return {
        "workspace": workspace,
        "project": project,
        "other": other,
        "admin": client_for(create_user),
        "member": client_for(member),
        "guest": client_for(guest),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


@pytest.mark.contract
class TestSendingInvitations:
    @pytest.mark.django_db
    def test_admin_invites_workspace_members_by_email(self, setup):
        person = make_user("person", setup["workspace"])
        with mock.patch("plane.app.views.project.invite.project_invitation.delay") as send:
            response = setup["admin"].post(
                f"{setup['base']}/invitations/",
                {"emails": [{"email": person.email.upper(), "role": 15}]},
                format="json",
            )
        assert response.status_code == 200, response.data
        invite = ProjectMemberInvite.objects.get(project=setup["project"])
        assert invite.email == person.email and invite.role == 15
        send.assert_called_once()
        assert send.call_args.args[0] == person.email

    @pytest.mark.django_db
    def test_people_outside_the_workspace_cannot_be_invited(self, setup):
        # projects only add existing workspace members; new people are added in Settings, Members
        with mock.patch("plane.app.views.project.invite.project_invitation.delay") as send:
            response = setup["admin"].post(
                f"{setup['base']}/invitations/",
                {"emails": [{"email": "New.Person@Example.com", "role": 15}]},
                format="json",
            )
        assert response.status_code == 400
        assert "Settings, Members" in response.data["error"]
        send.assert_not_called()
        assert not ProjectMemberInvite.objects.filter(project=setup["project"]).exists()

    @pytest.mark.django_db
    def test_bad_requests(self, setup):
        url = f"{setup['base']}/invitations/"
        assert setup["admin"].post(url, {"emails": []}, format="json").status_code == 400
        assert setup["admin"].post(url, {"emails": [{"email": "not-an-email"}]}, format="json").status_code == 400
        admin_member = make_user("wsadmin", setup["workspace"], role=20)
        wrong_role = setup["admin"].post(url, {"emails": [{"email": admin_member.email, "role": 15}]}, format="json")
        assert wrong_role.status_code == 400

    @pytest.mark.django_db
    def test_only_admins_see_or_withdraw_invitations_and_tokens_stay_hidden(self, setup):
        invite = ProjectMemberInvite.objects.create(
            email="someone@example.com", project=setup["project"], workspace=setup["workspace"], token="secret-token"
        )
        url = f"{setup['base']}/invitations/"
        listed = setup["admin"].get(url)
        assert listed.status_code == 200
        assert "secret-token" not in str(listed.data)
        assert setup["admin"].get(f"{url}{invite.id}/").status_code == 200
        for who in ("member", "guest"):
            assert setup[who].get(url).status_code == 403
            assert setup[who].get(f"{url}{invite.id}/").status_code == 403
            assert setup[who].delete(f"{url}{invite.id}/").status_code == 403
            assert setup[who].post(url, {"emails": [{"email": "x@example.com"}]}, format="json").status_code == 403
        assert ProjectMemberInvite.objects.filter(pk=invite.pk).exists()
        assert setup["admin"].delete(f"{url}{invite.id}/").status_code == 204


@pytest.mark.contract
class TestAcceptingInvitations:
    def invite(self, setup, user, role=15):
        return ProjectMemberInvite.objects.create(
            email=user.email, project=setup["project"], workspace=setup["workspace"], token="tok", role=role
        )

    def join(self, setup, client, invite, **body):
        url = f"/api/workspaces/{setup['workspace'].slug}/projects/{setup['project'].id}/join/{invite.id}/"
        return client.post(url, {"token": "tok", "accepted": True, **body}, format="json")

    @pytest.mark.django_db
    def test_joins_the_invited_project_not_one_they_were_removed_from(self, setup):
        person = make_user("person", setup["workspace"])
        removed = ProjectMember.objects.create(project=setup["other"], member=person, role=15, is_active=False)
        response = self.join(setup, client_for(person), self.invite(setup, person))
        assert response.status_code == 200, response.data
        assert ProjectMember.objects.get(project=setup["project"], member=person).is_active
        removed.refresh_from_db()
        assert removed.is_active is False

    @pytest.mark.django_db
    def test_rejoining_takes_the_invited_role(self, setup):
        person = make_user("person", setup["workspace"])
        ProjectMember.objects.create(project=setup["project"], member=person, role=20, is_active=False)
        assert self.join(setup, client_for(person), self.invite(setup, person, role=5)).status_code == 200
        membership = ProjectMember.objects.get(project=setup["project"], member=person)
        assert membership.is_active and membership.role == 5

    @pytest.mark.django_db
    def test_only_the_invited_person_with_the_token(self, setup):
        person = make_user("person", setup["workspace"])
        invite = self.invite(setup, person)
        intruder = make_user("intruder", setup["workspace"])
        assert self.join(setup, client_for(intruder), invite).status_code == 403
        assert self.join(setup, client_for(person), invite, token="wrong").status_code == 403
        assert self.join(setup, APIClient(), invite).status_code == 401
        assert not ProjectMember.objects.filter(project=setup["project"], member__in=[person, intruder]).exists()

    @pytest.mark.django_db
    def test_an_invitation_never_adds_someone_to_the_workspace(self, setup):
        # an older invitation to someone who isn't (or is no longer) in the workspace
        outsider = make_user("outsider")
        response = self.join(setup, client_for(outsider), self.invite(setup, outsider))
        assert response.status_code == 400
        assert not WorkspaceMember.objects.filter(workspace=setup["workspace"], member=outsider).exists()
        assert not ProjectMember.objects.filter(project=setup["project"], member=outsider).exists()

    @pytest.mark.django_db
    def test_declining_and_answering_twice(self, setup):
        person = make_user("person", setup["workspace"])
        invite = self.invite(setup, person)
        assert self.join(setup, client_for(person), invite, accepted=False).status_code == 200
        assert not ProjectMember.objects.filter(project=setup["project"], member=person).exists()
        assert self.join(setup, client_for(person), invite).status_code == 400


@pytest.mark.contract
class TestMembersStillCan:
    @pytest.mark.django_db
    def test_update_a_module_with_put(self, setup):
        module = Module.objects.create(name="Payments", project=setup["project"])
        response = setup["admin"].put(f"{setup['base']}/modules/{module.id}/", {"name": "Billing"}, format="json")
        assert response.status_code == 200, response.data
        assert Module.objects.get(pk=module.pk).name == "Billing"
        assert (
            setup["guest"].put(f"{setup['base']}/modules/{module.id}/", {"name": "x"}, format="json").status_code == 403
        )

    @pytest.mark.django_db
    def test_save_views(self, setup):
        for who in ("admin", "member", "guest"):
            project_view = setup[who].post(
                f"{setup['base']}/views/", {"name": f"{who} view", "query": {}}, format="json"
            )
            assert project_view.status_code == 201, (who, project_view.data)
            ws_view = setup[who].post(
                f"/api/workspaces/{setup['workspace'].slug}/views/", {"name": f"{who} all", "query": {}}, format="json"
            )
            assert ws_view.status_code == 201, (who, ws_view.data)
        assert IssueView.objects.filter(project=setup["project"]).count() == 3

    @pytest.mark.django_db
    def test_use_intake(self, setup):
        created = setup["admin"].post(f"{setup['base']}/intakes/", {"name": "Support"}, format="json")
        assert created.status_code == 201, created.data
        intake_id = created.data["id"]
        assert setup["member"].get(f"{setup['base']}/intakes/{intake_id}/").status_code == 200
        renamed = setup["member"].patch(f"{setup['base']}/intakes/{intake_id}/", {"name": "Help desk"}, format="json")
        assert renamed.status_code == 200
        assert Intake.objects.get(pk=intake_id).name == "Help desk"
        assert setup["guest"].get(f"{setup['base']}/intakes/{intake_id}/").status_code == 403
