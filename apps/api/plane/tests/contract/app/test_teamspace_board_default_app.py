"""A teamspace's work items and new project views open as a board (one column per state) unless chosen otherwise."""

from importlib import import_module

import pytest
from django.apps import apps

from plane.db.models import GlobalTeam, IssueView, Project, ProjectMember, ProjectTeam, ProjectTeamUserProperties


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def team(project, create_user):
    global_team = GlobalTeam.objects.create(workspace=project.workspace, name="Frontend")
    return ProjectTeam.objects.create(project=project, global_team=global_team, name="Frontend", created_by=create_user)


def switch_to_board():
    import_module("plane.db.migrations.0164_teamspace_work_items_open_as_a_board").switch_to_board(apps, None)


@pytest.mark.contract
class TestTeamspaceBoardByDefault:
    @pytest.mark.django_db
    def test_someone_opening_a_teamspace_or_a_new_view_gets_the_board(self, project, team, create_user):
        team_filters = ProjectTeamUserProperties.objects.create(
            team=team, user=create_user, project=project, workspace=project.workspace
        ).display_filters
        view_filters = IssueView.objects.create(
            name="Mine", project=project, workspace=project.workspace, owned_by=create_user
        ).display_filters
        for filters in (team_filters, view_filters):
            assert filters["layout"] == "kanban"
            assert filters["group_by"] == "state"

    @pytest.mark.django_db
    def test_saved_teamspace_layouts_are_switched_once(self, project, team, create_user):
        saved = ProjectTeamUserProperties.objects.create(
            team=team,
            user=create_user,
            project=project,
            workspace=project.workspace,
            display_filters={
                "layout": "list",
                "group_by": "priority",
                "sub_group_by": "priority",
                "order_by": "sort_order",
            },
        )

        switch_to_board()

        saved.refresh_from_db()
        assert saved.display_filters["layout"] == "kanban"
        assert saved.display_filters["group_by"] == "priority"
        assert saved.display_filters["sub_group_by"] is None
        # the rest of what they chose stays
        assert saved.display_filters["order_by"] == "sort_order"
