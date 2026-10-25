"""Project members: adding people, changing roles, removing, leaving, and personal preferences."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


def person(workspace, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"pm-{uid}@eaglelionsystems.com", username=f"pm_{uid}", first_name="P")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture(autouse=True)
def no_emails():
    with mock.patch("plane.app.views.project.member.project_add_user_email.delay") as delay:
        yield delay


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Team", identifier="TEM", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    member = person(workspace)
    ProjectMember.objects.create(project=project, member=member, role=15, is_active=True)
    guest = person(workspace, role=5)
    ProjectMember.objects.create(project=project, member=guest, role=5, is_active=True)
    return {
        "workspace": workspace,
        "project": project,
        "admin_user": create_user,
        "member_user": member,
        "guest_user": guest,
        "admin": client_for(create_user),
        "member": client_for(member),
        "guest": client_for(guest),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


def membership(setup, user):
    return ProjectMember.objects.get(project=setup["project"], member=user)


@pytest.mark.contract
class TestAdding:
    @pytest.mark.django_db
    def test_admin_adds_people(self, setup, no_emails):
        newcomer = person(setup["workspace"])
        response = setup["admin"].post(
            f"{setup['base']}/members/", {"members": [{"member_id": str(newcomer.id), "role": 15}]}, format="json"
        )
        assert response.status_code == 201, response.data
        assert membership(setup, newcomer).role == 15
        no_emails.assert_called_once()

    @pytest.mark.django_db
    def test_role_must_fit_the_workspace_role(self, setup):
        url = f"{setup['base']}/members/"
        guest = person(setup["workspace"], role=5)
        too_high = setup["admin"].post(url, {"members": [{"member_id": str(guest.id), "role": 20}]}, format="json")
        assert too_high.status_code == 400
        ws_admin = person(setup["workspace"], role=20)
        too_low = setup["admin"].post(url, {"members": [{"member_id": str(ws_admin.id), "role": 15}]}, format="json")
        assert too_low.status_code == 400
        assert setup["admin"].post(url, {"members": []}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_removed_people_come_back_with_the_new_role(self, setup):
        ProjectMember.objects.filter(project=setup["project"], member=setup["member_user"]).update(is_active=False)
        response = setup["admin"].post(
            f"{setup['base']}/members/",
            {"members": [{"member_id": str(setup["member_user"].id), "role": 5}]},
            format="json",
        )
        assert response.status_code == 201
        back = membership(setup, setup["member_user"])
        assert back.is_active and back.role == 5

    @pytest.mark.django_db
    def test_non_admins_cannot_add(self, setup):
        newcomer = person(setup["workspace"])
        body = {"members": [{"member_id": str(newcomer.id), "role": 15}]}
        for who in ("member", "guest"):
            assert setup[who].post(f"{setup['base']}/members/", body, format="json").status_code == 403
        assert not ProjectMember.objects.filter(member=newcomer).exists()


@pytest.mark.contract
class TestRolesAndRemoval:
    @pytest.mark.django_db
    def test_listing_and_reading(self, setup):
        assert setup["guest"].get(f"{setup['base']}/members/").status_code == 200
        me = setup["member"].get(f"{setup['base']}/project-members/me/")
        assert me.status_code == 200 and me.data["role"] == 15
        roles = setup["member"].get(f"/api/users/me/workspaces/{setup['workspace'].slug}/project-roles/")
        assert roles.status_code == 200 and roles.data == {str(setup["project"].id): 15}

    @pytest.mark.django_db
    def test_admin_changes_roles(self, setup):
        target = membership(setup, setup["member_user"])
        response = setup["admin"].patch(f"{setup['base']}/members/{target.id}/", {"role": 5}, format="json")
        assert response.status_code == 200, response.data
        assert membership(setup, setup["member_user"]).role == 5

    @pytest.mark.django_db
    def test_members_cannot_change_roles_or_status(self, setup):
        admin = membership(setup, setup["admin_user"])
        guest = membership(setup, setup["guest_user"])
        member = setup["member"]
        assert member.patch(f"{setup['base']}/members/{guest.id}/", {"role": 15}, format="json").status_code == 403
        assert (
            member.patch(f"{setup['base']}/members/{admin.id}/", {"is_active": False}, format="json").status_code == 403
        )
        own = membership(setup, setup["member_user"])
        assert member.patch(f"{setup['base']}/members/{own.id}/", {"role": 20}, format="json").status_code == 400
        assert membership(setup, setup["admin_user"]).is_active
        assert membership(setup, setup["guest_user"]).role == 5

    @pytest.mark.django_db
    def test_admin_removes_members_but_not_themselves(self, setup):
        target = membership(setup, setup["member_user"])
        assert setup["admin"].delete(f"{setup['base']}/members/{target.id}/").status_code == 204
        assert not membership(setup, setup["member_user"]).is_active
        own = membership(setup, setup["admin_user"])
        assert setup["admin"].delete(f"{setup['base']}/members/{own.id}/").status_code == 400
        guest = membership(setup, setup["guest_user"])
        assert setup["guest"].delete(f"{setup['base']}/members/{guest.id}/").status_code == 403


@pytest.mark.contract
class TestLeaving:
    @pytest.mark.django_db
    def test_members_leave(self, setup):
        assert setup["member"].post(f"{setup['base']}/members/leave/").status_code == 204
        assert not membership(setup, setup["member_user"]).is_active

    @pytest.mark.django_db
    def test_the_last_admin_cannot_leave(self, setup):
        assert setup["admin"].post(f"{setup['base']}/members/leave/").status_code == 400
        assert membership(setup, setup["admin_user"]).is_active


@pytest.mark.contract
class TestPreferences:
    @pytest.mark.django_db
    def test_people_keep_their_own_preferences(self, setup):
        url = f"{setup['base']}/preferences/member/{setup['member_user'].id}/"
        saved = setup["member"].patch(url, {"pages": {"block_display": True}}, format="json")
        assert saved.status_code == 200, saved.data
        assert setup["member"].get(url).status_code == 200

    @pytest.mark.django_db
    def test_nobody_reads_or_changes_someone_elses(self, setup):
        url = f"{setup['base']}/preferences/member/{setup['member_user'].id}/"
        before = membership(setup, setup["member_user"]).preferences
        assert setup["guest"].get(url).status_code == 404
        assert setup["guest"].patch(url, {"pages": {"block_display": False}}, format="json").status_code == 404
        assert setup["admin"].patch(url, {"x": 1}, format="json").status_code == 404
        assert membership(setup, setup["member_user"]).preferences == before


@pytest.mark.contract
class TestNobodyEditsSomeoneElsesMembership:
    @pytest.mark.django_db
    def test_other_fields_of_a_membership_stay_untouched(self, setup):
        admin = membership(setup, setup["admin_user"])
        url = f"{setup['base']}/members/{admin.id}/"
        tamper = {
            "deleted_at": "2026-01-01T00:00:00Z",
            "view_props": {"hacked": True},
            "preferences": {"hacked": True},
            "sort_order": 1,
            "comment": "gone",
        }
        response = setup["guest"].patch(url, tamper, format="json")
        assert response.status_code in (400, 403)
        admin = ProjectMember.objects.get(pk=admin.pk)
        assert admin.deleted_at is None and admin.is_active
        assert admin.view_props != {"hacked": True} and admin.sort_order != 1 and admin.comment != "gone"

    @pytest.mark.django_db
    def test_a_role_that_is_not_a_number(self, setup):
        guest = membership(setup, setup["guest_user"])
        admin = setup["admin"]
        assert admin.patch(f"{setup['base']}/members/{guest.id}/", {"role": "boss"}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_reading_a_membership(self, setup):
        guest = membership(setup, setup["guest_user"])
        admin = setup["admin"]
        full = admin.get(f"{setup['base']}/members/{guest.id}/")
        assert full.status_code == 200
        limited = setup["guest"].get(f"{setup['base']}/members/{membership(setup, setup['admin_user']).id}/")
        assert limited.status_code == 200 and not {"view_props", "preferences", "default_props"} & set(limited.data)
        assert admin.get(f"{setup['base']}/members/{uuid4()}/").status_code == 404
