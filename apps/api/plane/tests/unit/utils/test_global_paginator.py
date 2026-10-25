"""The page-number paginator behind work item lists, intake versions and work item versions."""

import pytest
from rest_framework.exceptions import ParseError

from plane.db.models import Project
from plane.utils.global_paginator import PaginateCursor, paginate


@pytest.fixture
def projects(db, workspace):
    for index in range(5):
        Project.objects.create(name=f"P{index}", identifier=f"GP{index}", workspace=workspace)
    return Project.objects.filter(workspace=workspace).order_by("identifier")


@pytest.mark.unit
class TestGlobalPaginator:
    def test_cursor_text(self):
        cursor = PaginateCursor.from_string("20:3:0")
        assert (cursor.current_page_size, cursor.current_page, cursor.offset) == (20, 3, 0)
        assert str(cursor) == "20:3:0"
        for bad in ("20:3", "a:b:c", None):
            with pytest.raises(ValueError):
                PaginateCursor.from_string(bad)

    @pytest.mark.django_db
    def test_pages(self, projects):
        first = paginate(projects, projects, None, None)
        assert first["total_results"] == 5 and first["next_cursor"] is None and not first["prev_page_results"]

        page = paginate(projects, projects, "2:0:0", lambda rows: [row.identifier for row in rows])
        assert page["results"] == ["GP0", "GP1"] and page["next_cursor"] == "2:1:0" and page["next_page_results"]
        assert page["total_pages"] == 3

        last = paginate(projects, projects, "2:2:0", lambda rows: [row.identifier for row in rows])
        assert last["results"] == ["GP4"] and last["prev_page_results"] and last["next_cursor"] is None

    @pytest.mark.django_db
    def test_bad_cursors_are_a_bad_request(self, projects):
        for bad in ("nonsense", "0:0:0", "-2:0:0", "2:-1:0"):
            with pytest.raises(ParseError):
                paginate(projects, projects, bad, None)
