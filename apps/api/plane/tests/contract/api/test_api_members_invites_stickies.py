"""Public API: workspace invitations (admins), project and workspace members, and each person's own stickies."""

from uuid import uuid4

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, Sticky, User, WorkspaceMember, WorkspaceMemberInvite


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    cache.clear()
    yield
    cache.clear()


def person(workspace, role=15, active=True):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"ap-{uid}@eaglelionsystems.com", username=f"ap_{uid}", first_name="P")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, is_active=active)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    admin = APIClient()
    admin.force_authenticate(user=create_user)
    project = Project.objects.create(name="Api", identifier="APM", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    member_user, member = person(workspace)
    ProjectMember.objects.create(project=project, member=member_user, role=15, is_active=True)
    return {
        "workspace": workspace,
        "project": project,
        "admin": admin,
        "member_user": member_user,
        "member": member,
        "base": f"/api/v1/workspaces/{workspace.slug}",
    }


@pytest.mark.contract
class TestInvitations:
    @pytest.mark.django_db
    def test_admin_life_cycle(self, setup):
        url = f"{setup['base']}/invitations/"
        created = setup["admin"].post(url, {"email": "new@example.com", "role": 15}, format="json")
        assert created.status_code == 201, created.data
        assert "token" not in created.data
        invite_id = created.data["id"]
        assert setup["admin"].get(url).status_code == 200
        assert setup["admin"].get(f"{url}{invite_id}/").data["email"] == "new@example.com"
        assert setup["admin"].patch(f"{url}{invite_id}/", {"role": 5}, format="json").data["role"] == 5
        moved = setup["admin"].patch(f"{url}{invite_id}/", {"email": "other@example.com"}, format="json")
        assert moved.status_code == 400
        assert setup["admin"].delete(f"{url}{invite_id}/").status_code == 204

    @pytest.mark.django_db
    def test_refusals(self, setup):
        url = f"{setup['base']}/invitations/"
        assert setup["admin"].post(url, {"email": "bad", "role": 15}, format="json").status_code == 400
        assert setup["admin"].post(url, {"email": "a@example.com", "role": 7}, format="json").status_code == 400
        setup["admin"].post(url, {"email": "a@example.com", "role": 15}, format="json")
        assert setup["admin"].post(url, {"email": "a@example.com", "role": 15}, format="json").status_code == 400
        answered = WorkspaceMemberInvite.objects.get(email="a@example.com")
        WorkspaceMemberInvite.objects.filter(pk=answered.pk).update(accepted=True)
        assert setup["admin"].delete(f"{url}{answered.id}/").status_code == 400
        # only workspace admins manage invitations
        assert setup["member"].get(url).status_code == 403
        assert setup["member"].post(url, {"email": "b@example.com", "role": 15}, format="json").status_code == 403


@pytest.mark.contract
class TestProjectMembers:
    @pytest.mark.django_db
    def test_admin_adds_changes_and_removes(self, setup):
        url = f"{setup['base']}/projects/{setup['project'].id}/members/"
        newcomer, _ = person(setup["workspace"])
        added = setup["admin"].post(url, {"member": str(newcomer.id), "role": 15}, format="json")
        assert added.status_code == 201, added.data
        listed = setup["member"].get(url)
        assert listed.status_code == 200
        membership = ProjectMember.objects.get(project=setup["project"], member=newcomer)
        detail = setup["member"].get(f"{url}{membership.id}/")
        assert detail.status_code == 200 and str(detail.data["id"]) == str(newcomer.id)
        assert setup["admin"].patch(f"{url}{membership.id}/", {"role": 20}, format="json").status_code == 200
        assert setup["admin"].delete(f"{url}{membership.id}/").status_code == 204
        assert not ProjectMember.objects.get(pk=membership.pk).is_active
        lite = setup["member"].get(f"{setup['base']}/projects/{setup['project'].id}/project-members-lite/")
        assert lite.status_code == 200

    @pytest.mark.django_db
    def test_workspace_guests_stay_project_guests_and_removed_people_cant_be_added(self, setup):
        url = f"{setup['base']}/projects/{setup['project'].id}/members/"
        guest, _ = person(setup["workspace"], role=5)
        assert setup["admin"].post(url, {"member": str(guest.id), "role": 15}, format="json").status_code == 400
        assert setup["admin"].post(url, {"member": str(guest.id), "role": 5}, format="json").status_code == 201
        membership = ProjectMember.objects.get(project=setup["project"], member=guest)
        assert setup["admin"].patch(f"{url}{membership.id}/", {"role": 20}, format="json").status_code == 400
        assert ProjectMember.objects.get(pk=membership.pk).role == 5
        removed, _ = person(setup["workspace"], active=False)
        assert setup["admin"].post(url, {"member": str(removed.id), "role": 15}, format="json").status_code == 400
        outsider = User.objects.create(email="out@elsewhere.test", username="out_elsewhere")
        assert setup["admin"].post(url, {"member": str(outsider.id), "role": 15}, format="json").status_code == 400
        assert setup["admin"].post(url, {"member": str(outsider.id), "role": 9}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_members_cannot_change_membership(self, setup):
        url = f"{setup['base']}/projects/{setup['project'].id}/members/"
        newcomer, _ = person(setup["workspace"])
        assert setup["member"].post(url, {"member": str(newcomer.id), "role": 15}, format="json").status_code == 403
        own = ProjectMember.objects.get(project=setup["project"], member=setup["member_user"])
        assert setup["member"].patch(f"{url}{own.id}/", {"role": 20}, format="json").status_code == 403


@pytest.mark.contract
class TestWorkspaceMembers:
    @pytest.mark.django_db
    def test_listing(self, setup):
        full = setup["admin"].get(f"{setup['base']}/members/")
        assert full.status_code == 200 and setup["member_user"].email in str(full.data)
        lite = setup["admin"].get(f"{setup['base']}/members-lite/")
        assert lite.status_code == 200


@pytest.mark.contract
class TestStickies:
    @pytest.mark.django_db
    def test_my_stickies(self, setup):
        url = f"{setup['base']}/stickies/"
        created = setup["member"].post(url, {"name": "Call the bank", "description_html": "<p>9am</p>"}, format="json")
        assert created.status_code == 201, created.data
        sticky_id = created.data["id"]
        listed = setup["member"].get(url, {"query": "9am"})  # search looks in the sticky's text
        assert listed.status_code == 200 and "Call the bank" in str(listed.data)
        assert setup["member"].get(f"{url}{sticky_id}/").status_code == 200
        assert (
            setup["member"].patch(f"{url}{sticky_id}/", {"name": "Call the bank today"}, format="json").status_code
            == 200
        )
        # nobody else sees or changes it
        assert setup["admin"].get(f"{url}{sticky_id}/").status_code == 404
        assert setup["admin"].patch(f"{url}{sticky_id}/", {"name": "x"}, format="json").status_code == 404
        assert "Call the bank" not in str(setup["admin"].get(url).data)
        assert setup["member"].delete(f"{url}{sticky_id}/").status_code == 204
        assert not Sticky.objects.filter(pk=sticky_id).exists()
