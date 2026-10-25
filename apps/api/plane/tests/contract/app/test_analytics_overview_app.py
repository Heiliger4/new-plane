"""The analytics overview counts people by the role they are shown with."""

from uuid import uuid4

import pytest

from plane.db.models import User, WorkspaceMember, WorkspaceRole


def add_member(workspace, role, custom_role=None):
    uid = uuid4().hex[:8]
    user = User.objects.create(email=f"a-{uid}@example.com", username=f"a_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role, custom_role=custom_role)
    return user


@pytest.mark.contract
class TestOverviewRoles:
    @pytest.mark.django_db
    def test_a_ceo_is_not_counted_as_an_admin(self, session_client, workspace):
        ceo = WorkspaceRole.objects.create(workspace=workspace, key="ceo", name="C-Suite", base_role=20)
        director = WorkspaceRole.objects.create(workspace=workspace, key="director", name="Director", base_role=15)
        add_member(workspace, 20)
        add_member(workspace, 20, ceo)
        add_member(workspace, 15)
        add_member(workspace, 15, director)

        data = session_client.get(f"/api/workspaces/{workspace.slug}/advance-analytics/", {"tab": "overview"}).data
        # the signed-in owner of the test workspace is an admin too
        assert data["total_admins"]["count"] == 2
        assert data["total_members"]["count"] == 1
        assert data["total_users"]["count"] == 5
