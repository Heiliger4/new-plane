"""A work item moved to another state shows at the top of it in "newest first" lists, like a new item."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def setup(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    todo = State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    doing = State.objects.create(name="Doing", project=project, workspace=workspace, group="started")
    return {
        "project": project,
        "todo": todo,
        "doing": doing,
        "admin": client_for(create_user),
        "base": f"/api/workspaces/{workspace.slug}/projects/{project.id}",
    }


def make_item(setup, name, state, days_ago):
    item = Issue.objects.create(name=name, project=setup["project"], state=state)
    moment = timezone.now() - timedelta(days=days_ago)
    # as if created (and put in its state) that many days ago
    Issue.objects.filter(id=item.id).update(created_at=moment, state_changed_at=moment)
    item.refresh_from_db()
    return item


def names_in_group(response, group_id):
    return [row["name"] for row in response.data["results"][str(group_id)]["results"]]


@pytest.mark.contract
class TestMovedToTop:
    @pytest.mark.django_db
    def test_new_items_record_when_they_entered_their_state(self, setup):
        item = Issue.objects.create(name="New", project=setup["project"], state=setup["todo"])
        assert item.state_changed_at is not None

    @pytest.mark.django_db
    def test_moving_an_old_item_puts_it_at_the_top_of_its_new_state(self, setup):
        admin, base = setup["admin"], setup["base"]
        old = make_item(setup, "Old item", setup["todo"], days_ago=30)
        make_item(setup, "Recent doing", setup["doing"], days_ago=1)
        make_item(setup, "Older doing", setup["doing"], days_ago=5)

        moved = admin.patch(f"{base}/issues/{old.id}/", {"state_id": str(setup["doing"].id)}, format="json")
        assert moved.status_code == status.HTTP_204_NO_CONTENT, moved.data
        old.refresh_from_db()
        assert old.state_changed_at > timezone.now() - timedelta(minutes=1)

        listed = admin.get(f"{base}/issues/", {"group_by": "state_id", "order_by": "-created_at"})
        assert listed.status_code == status.HTTP_200_OK, listed.data
        assert names_in_group(listed, setup["doing"].id) == ["Old item", "Recent doing", "Older doing"]
        # the response carries the time so the web app can sort the same way
        row = listed.data["results"][str(setup["doing"].id)]["results"][0]
        assert row["state_changed_at"] is not None

    @pytest.mark.django_db
    def test_other_edits_do_not_move_an_item(self, setup):
        admin, base = setup["admin"], setup["base"]
        old = make_item(setup, "Old item", setup["todo"], days_ago=30)
        before = old.state_changed_at
        response = admin.patch(f"{base}/issues/{old.id}/", {"priority": "high"}, format="json")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        old.refresh_from_db()
        assert old.state_changed_at == before

    @pytest.mark.django_db
    def test_clients_cannot_set_it(self, setup):
        admin, base = setup["admin"], setup["base"]
        old = make_item(setup, "Old item", setup["todo"], days_ago=30)
        before = old.state_changed_at
        admin.patch(f"{base}/issues/{old.id}/", {"state_changed_at": timezone.now().isoformat()}, format="json")
        old.refresh_from_db()
        assert old.state_changed_at == before
