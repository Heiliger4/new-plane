"""A project's work items open as a board (one column per state) unless the person chose another layout."""

from importlib import import_module

import pytest
from django.apps import apps

from plane.db.models import Project, ProjectMember, ProjectUserProperty


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.mark.contract
class TestBoardByDefault:
    @pytest.mark.django_db
    def test_someone_new_to_a_project_gets_the_board(self, project, create_user):
        filters = ProjectUserProperty.objects.get(project=project, user=create_user).display_filters
        assert filters["layout"] == "kanban"
        assert filters["group_by"] == "state"

    @pytest.mark.django_db
    def test_saved_layouts_are_switched_once(self, project, create_user):
        saved = ProjectUserProperty.objects.get(project=project, user=create_user)
        saved.display_filters = {"layout": "list", "group_by": None, "sub_group_by": None, "order_by": "sort_order"}
        saved.save()

        migration = import_module("plane.db.migrations.0162_work_items_open_as_a_board")
        migration.switch_to_board(apps, None)

        saved.refresh_from_db()
        assert saved.display_filters["layout"] == "kanban"
        assert saved.display_filters["group_by"] == "state"
        # the rest of what they chose stays
        assert saved.display_filters["order_by"] == "sort_order"

    @pytest.mark.django_db
    def test_an_existing_grouping_is_kept(self, project, create_user):
        saved = ProjectUserProperty.objects.get(project=project, user=create_user)
        saved.display_filters = {"layout": "spreadsheet", "group_by": "priority", "sub_group_by": "priority"}
        saved.save()

        import_module("plane.db.migrations.0162_work_items_open_as_a_board").switch_to_board(apps, None)

        saved.refresh_from_db()
        assert saved.display_filters["group_by"] == "priority"
        assert saved.display_filters["sub_group_by"] is None
