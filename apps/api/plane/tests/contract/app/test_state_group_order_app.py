"""A project's state groups can be put in its own order; the work items grouped by state follow it in the app."""

import pytest
from rest_framework import status

from plane.db.models import Project

STANDARD = ["backlog", "unstarted", "started", "on_hold", "completed", "cancelled"]


@pytest.mark.contract
class TestStateGroupOrder:
    def create_project(self, session_client, workspace):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Order", "identifier": "ORD"}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED
        return Project.objects.get(name="Order")

    @pytest.mark.django_db
    def test_admin_saves_an_order_and_the_project_list_returns_it(self, session_client, workspace):
        project = self.create_project(session_client, workspace)
        assert project.state_group_order == []

        order = ["backlog", "unstarted", "on_hold", "started", "cancelled", "completed"]
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/"
        assert session_client.patch(url, {"state_group_order": order}, format="json").status_code == 200
        project.refresh_from_db()
        assert project.state_group_order == order

        listed = session_client.get(f"/api/workspaces/{workspace.slug}/projects/")
        assert listed.status_code == status.HTTP_200_OK
        assert next(item for item in listed.data if item["id"] == project.id)["state_group_order"] == order

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "order",
        [
            STANDARD[:-1],  # a group left out
            [*STANDARD, "triage"],  # triage isn't one of the groups shown
            [*STANDARD[:-1], "started"],  # a group twice
            "backlog",
        ],
    )
    def test_an_order_must_list_every_group_once(self, session_client, workspace, order):
        project = self.create_project(session_client, workspace)
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/", {"state_group_order": order}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        project.refresh_from_db()
        assert project.state_group_order == []
