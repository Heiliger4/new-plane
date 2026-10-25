"""Workspace members: who sees what, role changes, removal (never leaving a project without an admin), leaving."""

from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember


def person(workspace, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"wm-{uid}@eaglelionsystems.com", username=f"wm_{uid}", first_name="W")
    member = WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, member, client


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    member_user, member, member_client = person(workspace)
    guest_user, guest, guest_client = person(workspace, role=5)
    return {
        "workspace": workspace,
        "admin_user": create_user,
        "admin": admin,
        "member_user": member_user,
        "member_row": member,
        "member": member_client,
        "guest_row": guest,
        "guest": guest_client,
        "base": f"/api/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestSeeing:
    @pytest.mark.django_db
    def test_guests_do_not_see_email_addresses(self, setup):
        admin_view = setup["admin"].get(f"{setup['base']}/members/")
        guest_view = setup["guest"].get(f"{setup['base']}/members/")
        assert admin_view.status_code == guest_view.status_code == 200
        assert setup["member_user"].email in str(admin_view.data)
        assert setup["member_user"].email not in str(guest_view.data)
        one = setup["guest"].get(f"{setup['base']}/members/{setup['member_row'].id}/")
        assert one.status_code == 200 and setup["member_user"].email not in str(one.data)
        assert setup["admin"].get(f"{setup['base']}/members/{uuid4()}/").status_code == 404

    @pytest.mark.django_db
    def test_my_membership_and_view_settings(self, setup):
        me = setup["member"].get(f"{setup['base']}/workspace-members/me/")
        assert me.status_code == 200 and me.data["role"] == 15
        saved = setup["member"].post(
            f"{setup['base']}/workspace-views/", {"view_props": {"layout": "list"}}, format="json"
        )
        assert saved.status_code == 204
        assert WorkspaceMember.objects.get(pk=setup["member_row"].pk).view_props == {"layout": "list"}

    @pytest.mark.django_db
    def test_project_member_map_only_covers_my_projects(self, setup):
        mine = Project.objects.create(name="Mine", identifier="MIN", workspace=setup["workspace"])
        other = Project.objects.create(name="Other", identifier="OTH", workspace=setup["workspace"])
        ProjectMember.objects.create(project=mine, member=setup["member_user"], role=15, is_active=True)
        ProjectMember.objects.create(project=other, member=setup["admin_user"], role=20, is_active=True)
        response = setup["member"].get(f"{setup['base']}/project-members/")
        assert response.status_code == 200
        assert set(response.data) == {str(mine.id)}


@pytest.mark.contract
class TestRoles:
    @pytest.mark.django_db
    def test_admin_changes_roles_and_guests_lose_project_rights(self, setup):
        project = Project.objects.create(name="P", identifier="PRJ", workspace=setup["workspace"])
        ProjectMember.objects.create(project=project, member=setup["member_user"], role=20, is_active=True)
        response = setup["admin"].patch(
            f"{setup['base']}/members/{setup['member_row'].id}/", {"role": 5}, format="json"
        )
        assert response.status_code == 200, response.data
        assert ProjectMember.objects.get(project=project, member=setup["member_user"]).role == 5

    @pytest.mark.django_db
    def test_no_one_changes_their_own_role_and_members_change_none(self, setup):
        own = WorkspaceMember.objects.get(workspace=setup["workspace"], member=setup["admin_user"])
        assert (
            setup["admin"].patch(f"{setup['base']}/members/{own.id}/", {"role": 15}, format="json").status_code == 400
        )
        refused = setup["member"].patch(
            f"{setup['base']}/members/{setup['guest_row'].id}/", {"role": 20}, format="json"
        )
        assert refused.status_code == 403
        assert WorkspaceMember.objects.get(pk=setup["guest_row"].pk).role == 5


@pytest.mark.contract
class TestRemovingAndLeaving:
    @pytest.mark.django_db
    def test_admin_removes_a_member_from_the_workspace_and_its_projects(self, setup):
        project = Project.objects.create(name="P", identifier="PRJ", workspace=setup["workspace"])
        ProjectMember.objects.create(project=project, member=setup["admin_user"], role=20, is_active=True)
        ProjectMember.objects.create(project=project, member=setup["member_user"], role=15, is_active=True)
        assert setup["admin"].delete(f"{setup['base']}/members/{setup['member_row'].id}/").status_code == 204
        assert not WorkspaceMember.objects.get(pk=setup["member_row"].pk).is_active
        assert not ProjectMember.objects.get(project=project, member=setup["member_user"]).is_active

    @pytest.mark.django_db
    def test_a_projects_only_admin_cannot_be_removed(self, setup):
        project = Project.objects.create(name="Solo", identifier="SOL", workspace=setup["workspace"])
        ProjectMember.objects.create(project=project, member=setup["member_user"], role=20, is_active=True)
        response = setup["admin"].delete(f"{setup['base']}/members/{setup['member_row'].id}/")
        assert response.status_code == 400
        assert WorkspaceMember.objects.get(pk=setup["member_row"].pk).is_active
        assert ProjectMember.objects.get(project=project, member=setup["member_user"]).is_active

    @pytest.mark.django_db
    def test_admins_cannot_remove_themselves_and_members_cannot_remove_anyone(self, setup):
        own = WorkspaceMember.objects.get(workspace=setup["workspace"], member=setup["admin_user"])
        assert setup["admin"].delete(f"{setup['base']}/members/{own.id}/").status_code == 400
        assert setup["member"].delete(f"{setup['base']}/members/{setup['guest_row'].id}/").status_code == 403
        assert WorkspaceMember.objects.get(pk=setup["guest_row"].pk).is_active

    @pytest.mark.django_db
    def test_members_leave_but_the_last_admin_stays(self, setup):
        assert setup["member"].post(f"{setup['base']}/members/leave/").status_code == 204
        assert not WorkspaceMember.objects.get(pk=setup["member_row"].pk).is_active
        assert setup["admin"].post(f"{setup['base']}/members/leave/").status_code == 400
