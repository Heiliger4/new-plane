"""
Admins managing members (edit names, suspend and reactivate, never delete, reset passwords), public projects, the
"See all projects" role permission, and deleting teamspaces (the default and the standard ones included).
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    GlobalTeam,
    GlobalTeamMember,
    Project,
    ProjectMember,
    Session,
    User,
    UserAuditLog,
    Workspace,
    WorkspaceActivityLog,
    WorkspaceMember,
)
from plane.utils.global_teams import STANDARD_GLOBAL_TEAMS, place_in_global_team
from plane.utils.permissions.access import ensure_roles
from plane.utils.permissions.registry import PROJECTS_VIEW_ALL

GOOD_PASSWORD = "Str0ng!Passw0rd#2026"


def make_user(prefix):
    uid = uuid4().hex[:8]
    return User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com",
        username=f"{prefix}_{uid}",
        first_name=prefix.title(),
        last_name="Old",
        display_name=f"{prefix}{uid[:3]}",
    )


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def signed_in(user):
    """A real session (the activity log is written by middleware, before DRF's forced authentication applies)."""
    client = APIClient()
    client.force_login(user)
    return client


def role_id(workspace, key):
    return str(next(role.id for role in ensure_roles(workspace.id) if role.key == key))


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.db.mixins.soft_delete_related_objects.delay"),
        mock.patch("plane.app.views.project.member.project_add_user_email.delay"),
        mock.patch("plane.app.views.project.base.model_activity.delay"),
    ):
        yield


@pytest.fixture
def setup(db, workspace, create_user):
    """Two projects the owner (an admin) works in; a member, Mia, who works in Alpha."""
    # private (network 0): public projects are open to everyone, which TestPublicProjects covers
    alpha = Project.objects.create(
        name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user, network=0
    )
    beta = Project.objects.create(name="Beta", identifier="BET", workspace=workspace, created_by=create_user, network=0)
    for project in (alpha, beta):
        ProjectMember.objects.create(project=project, member=create_user, role=20)
    mia = make_user("mia")
    mia_row = WorkspaceMember.objects.create(workspace=workspace, member=mia, role=15)
    ProjectMember.objects.create(project=alpha, member=mia, role=15)
    return {
        "alpha": alpha,
        "beta": beta,
        "mia": mia,
        "mia_row": mia_row,
        "base": f"/api/workspaces/{workspace.slug}",
    }


def assign(session_client, workspace, user, key):
    url = f"/api/workspaces/{workspace.slug}/roles/members/{user.id}/"
    response = session_client.put(url, {"role_id": role_id(workspace, key)}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.data
    return response


def access(project, user):
    return ProjectMember.objects.filter(project=project, member=user).first()


def listed_members(session_client, workspace, project):
    rows = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/").data
    return {str(row["member"]) for row in rows}


@pytest.mark.contract
class TestSeeAllProjects:
    @pytest.mark.django_db
    def test_admin_level_roles_always_hold_it_and_guests_never(self, session_client, workspace):
        data = session_client.get(f"/api/workspaces/{workspace.slug}/roles/").data
        roles = {role["key"]: role for role in data["roles"]}
        for key in ("admin", "ceo", "director"):
            assert PROJECTS_VIEW_ALL in roles[key]["permissions"] and roles[key]["is_locked"]
        assert PROJECTS_VIEW_ALL not in roles["member"]["permissions"]
        assert PROJECTS_VIEW_ALL in {item["key"] for item in data["permissions"]}
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/roles/",
            {"name": "Visitor", "base_role": 5, "permissions": [PROJECTS_VIEW_ALL]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_an_admin_or_c_suite_opens_every_project_and_stays_a_participant_where_they_work(
        self, session_client, workspace, setup
    ):
        mia = setup["mia"]
        assign(session_client, workspace, mia, "ceo")
        # Alpha, where she works, is untouched: she is still listed there as a member
        alpha = access(setup["alpha"], mia)
        assert alpha.is_active and not alpha.director_access
        assert str(mia.id) in listed_members(session_client, workspace, setup["alpha"])
        # Beta she now reaches through her role, without being listed
        beta = access(setup["beta"], mia)
        assert beta.is_active and beta.director_access and beta.role == 20
        assert str(mia.id) not in listed_members(session_client, workspace, setup["beta"])
        assert client_for(mia).get(f"{setup['base']}/projects/{setup['beta'].id}/").status_code == 200

        # back to Member: the automatic access goes, her own project stays
        assign(session_client, workspace, mia, "member")
        assert not access(setup["beta"], mia).is_active
        assert access(setup["alpha"], mia).is_active

    @pytest.mark.django_db
    def test_new_projects_reach_everyone_who_sees_all_projects(self, session_client, workspace, setup):
        other_admin = make_user("adm")
        WorkspaceMember.objects.create(workspace=workspace, member=other_admin, role=20)
        response = session_client.post(
            f"{setup['base']}/projects/", {"name": "Gamma", "identifier": "GAM"}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        membership = ProjectMember.objects.get(project_id=response.data["id"], member=other_admin)
        assert membership.is_active and membership.director_access
        # a plain member is not added
        assert not ProjectMember.objects.filter(project_id=response.data["id"], member=setup["mia"]).exists()

    @pytest.mark.django_db
    def test_ticking_it_for_a_member_level_role(self, session_client, workspace, setup):
        mia = setup["mia"]
        created = session_client.post(
            f"{setup['base']}/roles/", {"name": "Manager", "base_role": 15, "permissions": []}, format="json"
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        assign(session_client, workspace, mia, created.data["key"])
        assert access(setup["beta"], mia) is None

        url = f"{setup['base']}/roles/{created.data['id']}/"
        assert session_client.patch(url, {"permissions": [PROJECTS_VIEW_ALL]}, format="json").status_code == 200
        beta = access(setup["beta"], mia)
        # at her own (Member) level, hidden from the member list
        assert beta.is_active and beta.director_access and beta.role == 15
        assert access(setup["alpha"], mia).director_access is False

        assert session_client.patch(url, {"permissions": []}, format="json").status_code == 200
        assert not access(setup["beta"], mia).is_active
        assert access(setup["alpha"], mia).is_active

    @pytest.mark.django_db
    def test_adding_them_to_a_project_makes_them_a_member_and_removing_keeps_the_access(
        self, session_client, workspace, setup
    ):
        mia = setup["mia"]
        assign(session_client, workspace, mia, "admin")
        url = f"{setup['base']}/projects/{setup['beta'].id}/members/"
        response = session_client.post(url, {"members": [{"member_id": str(mia.id), "role": 20}]}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert access(setup["beta"], mia).director_access is False
        assert str(mia.id) in listed_members(session_client, workspace, setup["beta"])

        removed = session_client.delete(f"{url}{access(setup['beta'], mia).id}/")
        assert removed.status_code == status.HTTP_204_NO_CONTENT
        beta = access(setup["beta"], mia)
        assert beta.is_active and beta.director_access
        assert str(mia.id) not in listed_members(session_client, workspace, setup["beta"])


@pytest.mark.contract
class TestTeamspaces:
    @pytest.mark.django_db
    def test_a_deleted_default_teamspace_does_not_come_back(self, session_client, create_user):
        workspace = Workspace.objects.create(name="Fresh", owner=create_user, slug=f"fresh-{uuid4().hex[:6]}")
        WorkspaceMember.objects.create(workspace=workspace, member=create_user, role=20)
        newcomer = make_user("first")
        WorkspaceMember.objects.create(workspace=workspace, member=newcomer, role=15)
        # a new workspace gets the standard teamspaces once, Scrum being the default
        assert place_in_global_team(workspace.id, [newcomer.id]) == 1
        names = set(GlobalTeam.objects.filter(workspace=workspace).values_list("name", flat=True))
        assert names == {name for name, _ in STANDARD_GLOBAL_TEAMS}
        scrum = GlobalTeam.objects.get(workspace=workspace, is_default=True)
        assert scrum.name == "Scrum" and GlobalTeamMember.objects.filter(team=scrum, member=newcomer).exists()

        response = session_client.delete(f"/api/workspaces/{workspace.slug}/global-teams/{scrum.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        teams = session_client.get(f"/api/workspaces/{workspace.slug}/global-teams/").data
        assert "Scrum" not in {team["name"] for team in teams["teams"]}
        assert str(newcomer.id) in teams["unassigned_member_ids"]
        # the next teamspace became the default
        default = GlobalTeam.objects.get(workspace=workspace, is_default=True)
        assert default.name == STANDARD_GLOBAL_TEAMS[0][0]

        # someone joins later: Scrum is not created again, they start in the new default
        later = make_user("later")
        WorkspaceMember.objects.create(workspace=workspace, member=later, role=15)
        assert place_in_global_team(workspace.id, [later.id]) == 1
        assert not GlobalTeam.objects.filter(workspace=workspace, name="Scrum").exists()
        assert GlobalTeamMember.objects.filter(team=default, member=later).exists()

    @pytest.mark.django_db
    def test_a_teamspace_in_use_still_cannot_be_deleted(self, session_client, workspace, setup):
        from plane.db.models import ProjectTeam

        team = GlobalTeam.objects.create(workspace=workspace, name="Backend")
        ProjectTeam.objects.create(project=setup["alpha"], workspace=workspace, name="Backend", global_team=team)
        response = session_client.delete(f"{setup['base']}/global-teams/{team.id}/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert GlobalTeam.objects.filter(pk=team.pk).exists()


@pytest.mark.contract
class TestEditingMembers:
    @pytest.mark.django_db
    def test_admin_edits_names_of_active_and_suspended_members(self, session_client, setup):
        url = f"{setup['base']}/members/{setup['mia_row'].id}/details/"
        response = session_client.patch(
            url, {"first_name": " Mia ", "last_name": "Tesfaye", "display_name": "mia.t"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        mia = User.objects.get(pk=setup["mia"].pk)
        assert (mia.first_name, mia.last_name, mia.display_name) == ("Mia", "Tesfaye", "mia.t")
        log = UserAuditLog.objects.get(target_user=mia, action=UserAuditLog.Action.MEMBER_DETAILS_UPDATED)
        assert log.metadata["changes"]["last_name"] == {"from": "Old", "to": "Tesfaye"}

        WorkspaceMember.objects.filter(pk=setup["mia_row"].pk).update(is_active=False)
        assert session_client.patch(url, {"first_name": "Mimi"}, format="json").status_code == 200
        assert User.objects.get(pk=mia.pk).first_name == "Mimi"

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "payload",
        [
            {"first_name": ""},
            {"display_name": "two words"},
            {"last_name": "see https://evil.example"},
            {"first_name": 3},
        ],
    )
    def test_bad_names_are_refused(self, session_client, setup, payload):
        url = f"{setup['base']}/members/{setup['mia_row'].id}/details/"
        assert session_client.patch(url, payload, format="json").status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_only_admins_and_never_the_owner(self, session_client, workspace, create_user, setup):
        owner_row = WorkspaceMember.objects.get(workspace=workspace, member=create_user)
        other_admin = make_user("adm")
        WorkspaceMember.objects.create(workspace=workspace, member=other_admin, role=20)
        url = f"{setup['base']}/members/{owner_row.id}/details/"
        assert client_for(other_admin).patch(url, {"first_name": "X"}, format="json").status_code == 400
        member_url = f"{setup['base']}/members/{setup['mia_row'].id}/details/"
        assert client_for(setup["mia"]).patch(member_url, {"first_name": "X"}, format="json").status_code == 403


@pytest.mark.contract
class TestSuspendAndReactivate:
    @pytest.mark.django_db
    def test_suspending_signs_them_out_and_stops_their_tokens(self, session_client, workspace, create_user, setup):
        mia, row = setup["mia"], setup["mia_row"]
        Session.objects.create(
            session_key=uuid4().hex, session_data="x", expire_date=timezone.now(), user_id=str(mia.id)
        )
        here = APIToken.objects.create(user=mia, workspace=workspace, label="here", token=uuid4().hex)
        anywhere = APIToken.objects.create(user=mia, label="anywhere", token=uuid4().hex)
        other = Workspace.objects.create(name="Other", owner=create_user, slug=f"other-{uuid4().hex[:6]}")
        elsewhere = APIToken.objects.create(user=mia, workspace=other, label="elsewhere", token=uuid4().hex)
        WorkspaceMember.objects.create(workspace=other, member=mia, role=15)

        assert session_client.delete(f"{setup['base']}/members/{row.id}/").status_code == 204
        assert not Session.objects.filter(user_id=str(mia.id)).exists()
        here.refresh_from_db()
        assert not here.is_active
        # still in another workspace: what isn't tied to this one keeps working there
        anywhere.refresh_from_db()
        elsewhere.refresh_from_db()
        assert anywhere.is_active and elsewhere.is_active

    @pytest.mark.django_db
    def test_suspended_from_their_last_workspace_every_token_stops(self, session_client, setup):
        mia, row = setup["mia"], setup["mia_row"]
        anywhere = APIToken.objects.create(user=mia, label="anywhere", token=uuid4().hex)
        assert session_client.delete(f"{setup['base']}/members/{row.id}/").status_code == 204
        anywhere.refresh_from_db()
        assert not anywhere.is_active

    @pytest.mark.django_db
    def test_reactivating_gives_back_role_and_projects(self, session_client, workspace, create_user, setup):
        mia, row = setup["mia"], setup["mia_row"]
        assert session_client.delete(f"{setup['base']}/members/{row.id}/").status_code == 204
        assert not access(setup["alpha"], mia).is_active
        assert not WorkspaceMember.objects.get(pk=row.pk).is_active

        response = signed_in(create_user).post(f"{setup['base']}/members/{row.id}/reactivate/")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data["restored_project_count"] == 1
        row.refresh_from_db()
        assert row.is_active and row.role == 15
        assert access(setup["alpha"], mia).is_active
        assert client_for(mia).get(f"{setup['base']}/projects/{setup['alpha'].id}/").status_code == 200
        # the activity log says what happened
        entry = WorkspaceActivityLog.objects.filter(workspace=workspace, verb="reactivate").first()
        assert entry is not None and entry.resource_name == mia.display_name

        again = session_client.post(f"{setup['base']}/members/{row.id}/reactivate/")
        assert again.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_someone_suspended_before_projects_were_remembered_comes_back_without_them(self, session_client, setup):
        row = setup["mia_row"]
        WorkspaceMember.objects.filter(pk=row.pk).update(is_active=False)
        ProjectMember.objects.filter(member=setup["mia"]).update(is_active=False)
        response = session_client.post(f"{setup['base']}/members/{row.id}/reactivate/")
        assert response.status_code == 200 and response.data["restored_project_count"] == 0
        assert WorkspaceMember.objects.get(pk=row.pk).is_active


@pytest.mark.contract
class TestNoDeletingMembers:
    """Registered people are never deleted: admins suspend and reactivate them, nothing more."""

    @pytest.mark.django_db
    def test_the_delete_for_good_route_is_gone(self, session_client, setup):
        response = session_client.post(f"{setup['base']}/members/{setup['mia_row'].id}/delete-permanently/")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert WorkspaceMember.objects.filter(pk=setup["mia_row"].pk, is_active=True).exists()
        assert User.objects.get(pk=setup["mia"].pk).is_active


@pytest.mark.contract
class TestPublicProjects:
    """A public project is open to every non-guest in the workspace without an invitation."""

    @pytest.mark.django_db
    def test_a_new_public_project_reaches_every_member_but_not_guests(self, session_client, workspace, setup):
        guest = make_user("guest")
        WorkspaceMember.objects.create(workspace=workspace, member=guest, role=5)
        response = session_client.post(
            f"{setup['base']}/projects/", {"name": "Open", "identifier": "OPN", "network": 2}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        project = Project.objects.get(pk=response.data["id"])
        mia_access = access(project, setup["mia"])
        assert mia_access.is_active and mia_access.role == 15 and not mia_access.director_access
        assert access(project, guest) is None
        listed = {str(row["id"]) for row in client_for(setup["mia"]).get(f"{setup['base']}/projects/").data}
        assert str(project.id) in listed
        assert client_for(setup["mia"]).get(f"{setup['base']}/projects/{project.id}/").status_code == 200

    @pytest.mark.django_db
    def test_a_private_project_made_public_opens_up(self, session_client, setup):
        beta = setup["beta"]
        assert access(beta, setup["mia"]) is None
        response = session_client.patch(f"{setup['base']}/projects/{beta.id}/", {"network": 2}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert access(beta, setup["mia"]).is_active

    @pytest.mark.django_db
    def test_people_joining_later_reach_public_projects(self, workspace, setup):
        Project.objects.filter(pk=setup["beta"].pk).update(network=2)
        newcomer = make_user("new")
        WorkspaceMember.objects.create(workspace=workspace, member=newcomer, role=15)
        place_in_global_team(workspace.id, [newcomer.id])
        assert access(setup["beta"], newcomer).is_active
        # private projects still need an invitation
        assert access(setup["alpha"], newcomer) is None


@pytest.mark.contract
class TestResettingPasswords:
    @pytest.mark.django_db
    def test_admin_sets_a_new_password(self, session_client, create_user, setup):
        mia = setup["mia"]
        Session.objects.create(
            session_key=uuid4().hex, session_data="x", expire_date=timezone.now(), user_id=str(mia.id)
        )
        url = f"{setup['base']}/members/{setup['mia_row'].id}/reset-password/"
        response = signed_in(create_user).post(url, {"password": GOOD_PASSWORD}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        mia.refresh_from_db()
        assert mia.check_password(GOOD_PASSWORD)
        assert mia.is_password_change_required is True
        assert not Session.objects.filter(user_id=str(mia.id)).exists()
        assert UserAuditLog.objects.filter(target_user=mia, action=UserAuditLog.Action.PASSWORD_RESET_BY_ADMIN).exists()
        # the password never reaches the activity log
        entry = WorkspaceActivityLog.objects.filter(verb="reset-password").first()
        assert entry is not None and GOOD_PASSWORD not in str(entry.changes)

        response = session_client.post(url, {"password": GOOD_PASSWORD + "x", "require_change": False}, format="json")
        assert response.status_code == 200
        mia.refresh_from_db()
        assert mia.is_password_change_required is False

    @pytest.mark.django_db
    def test_weak_passwords_yourself_and_non_admins_are_refused(self, session_client, workspace, create_user, setup):
        url = f"{setup['base']}/members/{setup['mia_row'].id}/reset-password/"
        assert session_client.post(url, {"password": "short"}, format="json").status_code == 400
        assert session_client.post(url, {}, format="json").status_code == 400
        own = WorkspaceMember.objects.get(workspace=workspace, member=create_user)
        own_url = f"{setup['base']}/members/{own.id}/reset-password/"
        assert session_client.post(own_url, {"password": GOOD_PASSWORD}, format="json").status_code == 400
        other = make_user("other")
        other_row = WorkspaceMember.objects.create(workspace=workspace, member=other, role=15)
        other_url = f"{setup['base']}/members/{other_row.id}/reset-password/"
        assert client_for(setup["mia"]).post(other_url, {"password": GOOD_PASSWORD}, format="json").status_code == 403
        assert not User.objects.get(pk=other.pk).check_password(GOOD_PASSWORD)
