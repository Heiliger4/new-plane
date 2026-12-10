"""
Guests of a project (role 5) see only the work items they created and the ones shared with them, and can comment
on those. Admins and members share a work item with a guest; only active guests of the project can be picked.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueSubscriber,
    Project,
    ProjectMember,
    State,
    User,
    WorkItemGuestShare,
    WorkspaceMember,
)


@pytest.fixture(autouse=True)
def no_background_tasks():
    with (
        mock.patch("plane.app.views.issue.base.issue_activity.delay"),
        mock.patch("plane.app.views.issue.comment.issue_activity.delay"),
    ):
        yield


def person(workspace, project, role, prefix):
    uid = uuid4().hex[:6]
    user = User.objects.create(email=f"{prefix}-{uid}@partner.com", username=f"{prefix}_{uid}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(workspace=workspace, project=project, member=user, role=role, is_active=True)
    client = APIClient()
    client.force_authenticate(user=user)
    return user, client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Bank", identifier="BNK", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20, is_active=True)
    state = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    shared = Issue.objects.create(name="Shared one", project=project, state=state)
    hidden = Issue.objects.create(name="Internal one", project=project, state=state)
    guest, guest_client = person(workspace, project, 5, "guest")
    member, member_client = person(workspace, project, 15, "member")
    return {
        "project": project,
        "shared": shared,
        "hidden": hidden,
        "guest": guest,
        "guest_client": guest_client,
        "member": member,
        "member_client": member_client,
    }


def base(workspace, setup):
    return f"/api/workspaces/{workspace.slug}/projects/{setup['project'].id}/issues/"


def share(workspace, setup, client=None, guest=None):
    url = f"{base(workspace, setup)}{setup['shared'].id}/guest-shares/"
    guest_id = str((guest or setup["guest"]).id)
    return (client or setup["member_client"]).post(url, {"guest_id": guest_id}, format="json")


@pytest.mark.contract
class TestSharingWithGuests:
    @pytest.mark.django_db
    def test_member_shares_and_unshares(self, workspace, setup):
        url = f"{base(workspace, setup)}{setup['shared'].id}/guest-shares/"
        listed = setup["member_client"].get(url)
        assert listed.status_code == status.HTTP_200_OK
        assert [g["id"] for g in listed.data["guests"]] == [str(setup["guest"].id)]
        assert listed.data["guests"][0]["organization"] == "partner.com"
        assert listed.data["shared"] == []

        response = share(workspace, setup)
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert [g["id"] for g in response.data["shared"]] == [str(setup["guest"].id)]
        assert IssueSubscriber.objects.filter(issue=setup["shared"], subscriber=setup["guest"]).exists()
        # sharing twice is harmless
        assert share(workspace, setup).status_code == status.HTTP_201_CREATED
        assert WorkItemGuestShare.objects.filter(issue=setup["shared"]).count() == 1

        removed = setup["member_client"].delete(f"{url}{setup['guest'].id}/")
        assert removed.status_code == status.HTTP_200_OK
        assert removed.data["shared"] == []
        assert not WorkItemGuestShare.objects.filter(issue=setup["shared"]).exists()
        # and it can be shared again after being removed
        assert share(workspace, setup).status_code == status.HTTP_201_CREATED

    @pytest.mark.django_db
    def test_only_active_guests_of_the_project_can_be_picked(self, workspace, setup):
        assert share(workspace, setup, guest=setup["member"]).status_code == status.HTTP_400_BAD_REQUEST
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        outsider, _ = person(workspace, other, 5, "outsider")
        assert share(workspace, setup, guest=outsider).status_code == status.HTTP_400_BAD_REQUEST
        ProjectMember.objects.filter(member=setup["guest"]).update(is_active=False)
        assert share(workspace, setup).status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_guests_cannot_share(self, workspace, setup):
        response = share(workspace, setup, client=setup["guest_client"])
        assert response.status_code == status.HTTP_403_FORBIDDEN
        url = f"{base(workspace, setup)}{setup['shared'].id}/guest-shares/"
        assert setup["guest_client"].get(url).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestWhatGuestsSee:
    @pytest.mark.django_db
    def test_only_their_own_and_shared_work_items(self, workspace, setup):
        detail = lambda issue: f"{base(workspace, setup)}{issue.id}/"  # noqa: E731
        guest = setup["guest_client"]
        assert guest.get(detail(setup["shared"])).status_code == status.HTTP_403_FORBIDDEN
        share(workspace, setup)
        assert guest.get(detail(setup["shared"])).status_code == status.HTTP_200_OK
        assert guest.get(detail(setup["hidden"])).status_code == status.HTTP_403_FORBIDDEN

        listed = str(guest.get(base(workspace, setup)).data)
        assert "Shared one" in listed and "Internal one" not in listed
        # members still see everything
        everything = str(setup["member_client"].get(base(workspace, setup)).data)
        assert "Shared one" in everything and "Internal one" in everything

    @pytest.mark.django_db
    def test_guests_comment_only_on_shared_work_items(self, workspace, setup):
        comments = lambda issue: f"{base(workspace, setup)}{issue.id}/comments/"  # noqa: E731
        body = {"comment_html": "<p>Looks good from our side</p>"}
        guest = setup["guest_client"]
        assert guest.post(comments(setup["shared"]), body, format="json").status_code == 400
        share(workspace, setup)
        response = guest.post(comments(setup["shared"]), body, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert guest.post(comments(setup["hidden"]), body, format="json").status_code == 400
