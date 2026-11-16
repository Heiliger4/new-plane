"""A cycle's and a module's work items open as a board (one column per state) unless the person chose another layout."""

from importlib import import_module

import pytest
from django.apps import apps

from plane.db.models import Cycle, CycleUserProperties, Module, ModuleUserProperties, Project, ProjectMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Board", identifier="BRD", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def cycle(project, create_user):
    return Cycle.objects.create(name="Sprint 1", project=project, workspace=project.workspace, owned_by=create_user)


@pytest.fixture
def module(project, create_user):
    return Module.objects.create(name="Payments", project=project, workspace=project.workspace)


def switch_to_board():
    import_module("plane.db.migrations.0163_cycles_and_modules_open_as_a_board").switch_to_board(apps, None)


@pytest.mark.contract
class TestCycleAndModuleBoardByDefault:
    @pytest.mark.django_db
    def test_someone_opening_a_cycle_or_module_gets_the_board(self, cycle, module, create_user):
        cycle_filters = CycleUserProperties.objects.create(
            cycle=cycle, user=create_user, project=cycle.project, workspace=cycle.workspace
        ).display_filters
        module_filters = ModuleUserProperties.objects.create(
            module=module, user=create_user, project=module.project, workspace=module.workspace
        ).display_filters
        for filters in (cycle_filters, module_filters):
            assert filters["layout"] == "kanban"
            assert filters["group_by"] == "state"

    @pytest.mark.django_db
    def test_saved_layouts_are_switched_once(self, cycle, module, create_user):
        saved_cycle = CycleUserProperties.objects.create(
            cycle=cycle,
            user=create_user,
            project=cycle.project,
            workspace=cycle.workspace,
            display_filters={"layout": "list", "group_by": None, "order_by": "sort_order"},
        )
        saved_module = ModuleUserProperties.objects.create(
            module=module,
            user=create_user,
            project=module.project,
            workspace=module.workspace,
            display_filters={"layout": "spreadsheet", "group_by": "priority", "sub_group_by": "priority"},
        )

        switch_to_board()

        saved_cycle.refresh_from_db()
        assert saved_cycle.display_filters["layout"] == "kanban"
        assert saved_cycle.display_filters["group_by"] == "state"
        # the rest of what they chose stays
        assert saved_cycle.display_filters["order_by"] == "sort_order"
        saved_module.refresh_from_db()
        assert saved_module.display_filters["layout"] == "kanban"
        assert saved_module.display_filters["group_by"] == "priority"
        assert saved_module.display_filters["sub_group_by"] is None
