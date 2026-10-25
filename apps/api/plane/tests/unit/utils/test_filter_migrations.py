"""Moving saved views from the old filter format to rich filters (and back), as migration 0107 does."""

from unittest import mock

import pytest

from plane.db.models import IssueView, Project
from plane.utils.filters.converters import LegacyToRichFiltersConverter
from plane.utils.filters.filter_migrations import (
    clear_models_rich_filters,
    migrate_models_filters_to_rich_filters,
    migrate_single_model_filters,
)


@pytest.fixture
def views(db, workspace, create_user):
    project = Project.objects.create(name="Mig", identifier="MIG", workspace=workspace, created_by=create_user)
    old = IssueView.objects.create(
        name="Old", project=project, workspace=workspace, query={}, filters={"priority": ["high"]}, owned_by=create_user
    )
    done = IssueView.objects.create(
        name="Done",
        project=project,
        workspace=workspace,
        query={},
        filters={"priority": ["low"]},
        rich_filters={"priority__in": "low"},
        owned_by=create_user,
    )
    empty = IssueView.objects.create(name="Empty", project=project, workspace=workspace, query={}, owned_by=create_user)
    return old, done, empty


@pytest.mark.unit
class TestFilterMigration:
    @pytest.mark.django_db
    def test_old_filters_become_rich_filters(self, views):
        old, done, empty = views
        updated, errors = migrate_single_model_filters(IssueView, "views", LegacyToRichFiltersConverter())
        assert (updated, errors) == (1, 0)
        old.refresh_from_db()
        assert old.rich_filters  # converted
        done.refresh_from_db()
        assert done.rich_filters == {"priority__in": "low"}  # already migrated: untouched
        assert migrate_single_model_filters(IssueView, "views", LegacyToRichFiltersConverter()) == (0, 0)

    @pytest.mark.django_db
    def test_conversion_errors_are_counted_not_raised(self, views):
        converter = mock.MagicMock()
        converter.convert.side_effect = ValueError("bad filter")
        assert migrate_single_model_filters(IssueView, "views", converter) == (0, 1)

    @pytest.mark.django_db
    def test_many_models_and_a_failing_model(self, views):
        broken = mock.MagicMock()
        broken.objects.exclude.side_effect = RuntimeError("table missing")
        results = migrate_models_filters_to_rich_filters(
            {"views": IssueView, "broken": broken}, LegacyToRichFiltersConverter()
        )
        assert results == {"views": (1, 0), "broken": (0, 1)}

    @pytest.mark.django_db
    def test_reverse_clears_rich_filters(self, views):
        broken = mock.MagicMock()
        broken.objects.exclude.side_effect = RuntimeError("table missing")
        results = clear_models_rich_filters({"views": IssueView, "broken": broken})
        assert results == {"views": 1, "broken": 0}
        assert not IssueView.objects.exclude(rich_filters={}).exists()
