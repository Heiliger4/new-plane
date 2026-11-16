"""Someone suspended from every workspace they were in is told so, instead of being offered to create a workspace."""

import pytest

from plane.authentication.utils.redirection_path import get_redirection_path
from plane.db.models import Profile, Workspace, WorkspaceMember


@pytest.fixture
def onboarded(create_user):
    Profile.objects.update_or_create(user=create_user, defaults={"is_onboarded": True})
    return create_user


def suspend(workspace, user):
    WorkspaceMember.objects.filter(workspace=workspace, member=user).update(is_active=False)


@pytest.mark.contract
class TestSuspendedEverywhere:
    @pytest.mark.django_db
    def test_signing_in_goes_to_the_suspended_page(self, workspace, onboarded):
        suspend(workspace, onboarded)
        assert get_redirection_path(onboarded) == "suspended"

    @pytest.mark.django_db
    def test_the_app_is_told_which_workspaces(self, session_client, workspace, onboarded):
        suspend(workspace, onboarded)
        settings = session_client.get("/api/users/me/settings/").data["workspace"]
        assert settings["suspended_from"] == ["Test Workspace"]

    @pytest.mark.django_db
    def test_still_active_somewhere_goes_there(self, session_client, workspace, onboarded):
        other = Workspace.objects.create(name="Other", slug="other-ws", owner=onboarded)
        WorkspaceMember.objects.create(workspace=other, member=onboarded, role=15)
        suspend(workspace, onboarded)
        assert get_redirection_path(onboarded) == "other-ws"
        assert session_client.get("/api/users/me/settings/").data["workspace"]["suspended_from"] == []

    @pytest.mark.django_db
    def test_never_in_a_workspace_still_creates_one(self, onboarded):
        assert get_redirection_path(onboarded) == "create-workspace"
