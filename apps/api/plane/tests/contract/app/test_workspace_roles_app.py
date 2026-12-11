"""Contract tests for workspace roles and feature permissions."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Project, ProjectMember, User, WorkspaceMember, WorkspaceRole
from plane.utils.permissions.access import has_permission


@pytest.fixture(autouse=True)
def no_background_tasks():
    with mock.patch("plane.db.mixins.soft_delete_related_objects.delay"):
        yield


def make_member(workspace, prefix, role=15):
    uid = uuid4().hex[:8]
    user = User.objects.create(
        email=f"{prefix}-{uid}@eaglelionsystems.com", username=f"{prefix}_{uid}", first_name=prefix
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def roles_url(workspace, path=""):
    return f"/api/workspaces/{workspace.slug}/roles/{path}"


@pytest.mark.contract
class TestWorkspaceRoles:
    @pytest.mark.django_db
    def test_built_in_roles_and_permission_registry(self, session_client, workspace):
        data = session_client.get(roles_url(workspace)).data
        roles = {role["key"]: role for role in data["roles"]}
        assert {"admin", "member", "director", "guest"} <= set(roles)
        # Director is an Admin-based role
        assert roles["director"]["base_role"] == 20 and "kpi.rate_team_leads" in roles["director"]["permissions"]
        assert roles["admin"]["is_locked"] is True
        # admins hold every permission except ones reserved for another built-in role (the C-Suite's assistant)
        # and ones held only where ticked (changing a passed due date)
        assert set(roles["admin"]["permissions"]) == {
            item["key"] for item in data["permissions"] if not item["exclusive_to"] and not item["explicit"]
        }
        assert data["can_manage"] is True

    @pytest.mark.django_db
    def test_create_role_with_base_and_checkboxes(self, session_client, workspace):
        response = session_client.post(
            roles_url(workspace),
            {"name": "QA Manager", "base_role": 15, "permissions": ["kpi.view_all_scores", "kpi.recalculate"]},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["key"] == "qa_manager" and response.data["base_role"] == 15

        response = session_client.post(
            roles_url(workspace),
            {"name": "Visitor", "base_role": 5, "permissions": ["kpi.view_all_scores"]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_assigning_a_role_sets_the_base_role_and_permissions(self, session_client, workspace, create_user):
        project = Project.objects.create(name="P", identifier="PRJ", workspace=workspace, created_by=create_user)
        user = make_member(workspace, "alice")
        ProjectMember.objects.create(project=project, member=user, role=15, is_active=True)
        role = session_client.post(
            roles_url(workspace),
            {"name": "Auditor", "base_role": 15, "permissions": ["kpi.view_all_scores"]},
            format="json",
        ).data
        response = session_client.put(
            roles_url(workspace, f"members/{user.id}/"), {"role_id": role["id"]}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        assert has_permission(user, "kpi.view_all_scores", workspace_id=workspace.id)
        assert not has_permission(user, "kpi.manage_templates", workspace_id=workspace.id)

        # moving to Guest follows Plane's rule and demotes project roles
        guest = next(item for item in session_client.get(roles_url(workspace)).data["roles"] if item["key"] == "guest")
        session_client.put(roles_url(workspace, f"members/{user.id}/"), {"role_id": guest["id"]}, format="json")
        member = WorkspaceMember.objects.get(workspace=workspace, member=user)
        assert member.role == 5 and member.custom_role is None
        assert ProjectMember.objects.get(project=project, member=user).role == 5

    @pytest.mark.django_db
    def test_unchecking_a_permission_takes_it_away(self, session_client, workspace):
        user = make_member(workspace, "bob")
        reviewer = session_client.post(
            roles_url(workspace),
            {"name": "Reviewer", "base_role": 15, "permissions": ["kpi.rate_team_leads"]},
            format="json",
        ).data
        session_client.put(roles_url(workspace, f"members/{user.id}/"), {"role_id": reviewer["id"]}, format="json")
        assert has_permission(user, "kpi.rate_team_leads", workspace_id=workspace.id)
        response = session_client.patch(roles_url(workspace, f"{reviewer['id']}/"), {"permissions": []}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert not has_permission(user, "kpi.rate_team_leads", workspace_id=workspace.id)
        # the Director role is Admin-based, so it always holds every permission (unticking takes none away)
        director = WorkspaceRole.objects.get(workspace=workspace, key="director")
        response = session_client.patch(roles_url(workspace, f"{director.id}/"), {"permissions": []}, format="json")
        assert response.status_code == status.HTTP_200_OK and "kpi.rate_team_leads" in response.data["permissions"]

    @pytest.mark.django_db
    def test_built_in_roles_are_protected(self, session_client, workspace):
        roles = {role["key"]: role for role in session_client.get(roles_url(workspace)).data["roles"]}
        admin = session_client.patch(
            roles_url(workspace, f"{roles['admin']['id']}/"), {"permissions": []}, format="json"
        )
        assert set(admin.data["permissions"]) == set(roles["admin"]["permissions"])
        for key in ("admin", "member", "guest"):
            assert session_client.delete(roles_url(workspace, f"{roles[key]['id']}/")).status_code == 400
        assert (
            session_client.patch(
                roles_url(workspace, f"{roles['member']['id']}/"), {"name": "X"}, format="json"
            ).status_code
            == 400
        )

    @pytest.mark.django_db
    def test_members_cannot_manage_roles_or_change_themselves(self, session_client, workspace, create_user):
        user = make_member(workspace, "carol")
        assert (
            client_for(user).post(roles_url(workspace), {"name": "X", "base_role": 15}, format="json").status_code
            == 403
        )
        roles = session_client.get(roles_url(workspace)).data["roles"]
        guest = next(item for item in roles if item["key"] == "guest")
        response = session_client.put(
            roles_url(workspace, f"members/{create_user.id}/"), {"role_id": guest["id"]}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_deleting_a_custom_role_falls_back_to_the_base_role(self, session_client, workspace):
        user = make_member(workspace, "dave")
        role = session_client.post(
            roles_url(workspace), {"name": "Temp", "base_role": 15, "permissions": ["kpi.recalculate"]}, format="json"
        ).data
        session_client.put(roles_url(workspace, f"members/{user.id}/"), {"role_id": role["id"]}, format="json")
        assert session_client.delete(roles_url(workspace, f"{role['id']}/")).status_code == status.HTTP_204_NO_CONTENT
        member = WorkspaceMember.objects.get(workspace=workspace, member=user)
        assert member.role == 15 and member.custom_role is None
        assert not has_permission(user, "kpi.recalculate", workspace_id=workspace.id)

    @pytest.mark.django_db
    def test_roles_are_ordered_and_director_can_be_deleted_for_good(self, session_client, workspace):
        session_client.post(roles_url(workspace), {"name": "Auditor", "base_role": 15}, format="json")
        keys = [role["key"] for role in session_client.get(roles_url(workspace)).data["roles"]]
        # base roles first, then Director, then roles created later
        assert keys == ["admin", "member", "guest", "ceo", "director", "auditor"]

        director = next(
            role for role in session_client.get(roles_url(workspace)).data["roles"] if role["key"] == "director"
        )
        assert director["is_deletable"] is True
        assert session_client.delete(roles_url(workspace, f"{director['id']}/")).status_code == 204
        keys = [role["key"] for role in session_client.get(roles_url(workspace)).data["roles"]]
        assert "director" not in keys


@pytest.mark.contract
class TestRoleInputChecks:
    @pytest.mark.django_db
    def test_bad_roles_are_refused(self, session_client, workspace):
        url = roles_url(workspace)
        bad = [
            {"name": "", "base_role": 15},
            {"name": "N" * 101, "base_role": 15},
            {"name": "Odd", "base_role": "lots"},
            {"name": "Odd", "base_role": 7},
            {"name": "Odd", "base_role": 15, "permissions": "kpi.recalculate"},
            {"name": "Odd", "base_role": 15, "permissions": ["no.such.permission"]},
            {"name": "!!!", "base_role": 15},
        ]
        for body in bad:
            assert session_client.post(url, body, format="json").status_code == 400, body
        assert session_client.post(url, {"name": "Reviewer", "base_role": 15}, format="json").status_code == 201
        assert session_client.post(url, {"name": "Reviewer", "base_role": 15}, format="json").status_code == 400

    @pytest.mark.django_db
    def test_the_admin_role_changes_only_permissions_held_where_ticked(self, session_client, workspace):
        from plane.utils.permissions.registry import DEADLINES_CHANGE_PASSED

        roles = {item["key"]: item for item in session_client.get(roles_url(workspace)).data["roles"]}
        url = roles_url(workspace, f"{roles['admin']['id']}/")
        assert session_client.patch(url, {"name": "Boss"}, format="json").status_code == 400
        ticked = session_client.patch(url, {"permissions": [DEADLINES_CHANGE_PASSED]}, format="json")
        assert ticked.status_code == 200 and DEADLINES_CHANGE_PASSED in ticked.data["permissions"]
        cleared = session_client.patch(url, {"permissions": []}, format="json")
        assert cleared.status_code == 200 and DEADLINES_CHANGE_PASSED not in cleared.data["permissions"]

    @pytest.mark.django_db
    def test_a_custom_role_on_admin_access_holds_only_what_is_ticked(self, session_client, workspace):
        import importlib

        from django.apps import apps as django_apps

        manager = session_client.post(
            roles_url(workspace), {"name": "Manager", "base_role": 20, "permissions": []}, format="json"
        ).data
        user = make_member(workspace, "manny")
        WorkspaceMember.objects.filter(workspace=workspace, member=user).update(role=20)
        session_client.put(roles_url(workspace, f"members/{user.id}/"), {"role_id": manager["id"]}, format="json")
        # the roles made before this change keep everything they held
        backfill = importlib.import_module("plane.db.migrations.0199_custom_admin_roles_hold_ticked")
        backfill.keep_what_they_held(django_apps, None)
        assert has_permission(user, "activity_log.view", workspace_id=workspace.id)
        held = WorkspaceRole.objects.get(pk=manager["id"]).permissions
        unticked = [key for key in held if key != "activity_log.view"]
        url = roles_url(workspace, f"{manager['id']}/")
        response = session_client.patch(url, {"permissions": unticked}, format="json")
        assert response.status_code == 200 and "activity_log.view" not in response.data["permissions"]
        assert not has_permission(user, "activity_log.view", workspace_id=workspace.id)
        assert has_permission(user, "analytics.view", workspace_id=workspace.id)

    @pytest.mark.django_db
    def test_changing_and_deleting_a_custom_role(self, session_client, workspace):
        role = session_client.post(roles_url(workspace), {"name": "Auditor", "base_role": 15}, format="json").data
        url = roles_url(workspace, f"{role['id']}/")
        assert session_client.patch(url, {"name": ""}, format="json").status_code == 400
        changed = session_client.patch(url, {"name": "Senior auditor", "description": "Reads scores"}, format="json")
        assert changed.status_code == 200 and changed.data["name"] == "Senior auditor"
        assert session_client.delete(url).status_code == 204

    @pytest.mark.django_db
    def test_a_role_manager_who_is_not_admin(self, session_client, workspace, create_user):
        keeper_role = session_client.post(
            roles_url(workspace),
            {"name": "Role keeper", "base_role": 15, "permissions": ["roles.manage"]},
            format="json",
        ).data
        keeper = make_member(workspace, "keeper")
        session_client.put(roles_url(workspace, f"members/{keeper.id}/"), {"role_id": keeper_role["id"]}, format="json")
        client = client_for(keeper)
        assert client.post(roles_url(workspace), {"name": "Boss", "base_role": 20}, format="json").status_code == 400
        roles = {item["key"]: item for item in client.get(roles_url(workspace)).data["roles"]}
        colleague = make_member(workspace, "colleague")
        promote = client.put(
            roles_url(workspace, f"members/{colleague.id}/"), {"role_id": roles["admin"]["id"]}, format="json"
        )
        assert promote.status_code == 400  # only admins hand out admin
        assert (
            client.put(
                roles_url(workspace, f"members/{colleague.id}/"), {"role_id": str(uuid4())}, format="json"
            ).status_code
            == 400
        )
        assert (
            client.put(
                roles_url(workspace, f"members/{create_user.id}/"), {"role_id": roles["guest"]["id"]}, format="json"
            ).status_code
            == 400
        )
        renamed = client_for(colleague).patch(
            roles_url(workspace, f"{keeper_role['id']}/"), {"name": "x"}, format="json"
        )
        assert renamed.status_code == 403
        assert client_for(colleague).delete(roles_url(workspace, f"{keeper_role['id']}/")).status_code == 403
        assert (
            client_for(colleague)
            .put(roles_url(workspace, f"members/{keeper.id}/"), {"role_id": roles["guest"]["id"]}, format="json")
            .status_code
            == 403
        )


@pytest.mark.contract
class TestHomePreferences:
    @pytest.mark.django_db
    def test_my_home_widgets(self, workspace, create_user):
        client = client_for(create_user)
        url = f"/api/workspaces/{workspace.slug}/home-preferences/"
        widgets = client.get(url)
        assert widgets.status_code == 200 and len(widgets.data) > 0
        assert len(client.get(url).data) == len(widgets.data)  # created once
        key = widgets.data[0]["key"]
        changed = client.patch(f"{url}{key}/", {"is_enabled": False}, format="json")
        assert changed.status_code == 200 and changed.data["is_enabled"] is False
        assert client.patch(f"{url}no_such_widget/", {"is_enabled": False}, format="json").status_code == 400
