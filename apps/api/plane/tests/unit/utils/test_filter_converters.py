"""Saved (legacy) work item filters converted to the rich filter format."""

from datetime import datetime
from uuid import uuid4

import pytest

from plane.utils.filters.converters import LegacyToRichFiltersConverter

A, B = str(uuid4()), str(uuid4())


@pytest.fixture
def convert():
    return LegacyToRichFiltersConverter().convert


@pytest.mark.unit
class TestConvert:
    # list values become comma-separated strings, as the filter set reads them
    def test_one_filter_is_a_leaf(self, convert):
        assert convert({"state": [A]}) == {"state_id__in": A}

    def test_several_filters_are_combined_with_and(self, convert):
        result = convert({"state": [A], "priority": ["high", "urgent"]})
        assert result == {"and": [{"state_id__in": A}, {"priority__in": "high,urgent"}]}

    def test_single_values_are_exact(self, convert):
        assert convert({"assignees": A}) == {"assignee_id__exact": A}

    def test_empty_and_none_values_are_skipped(self, convert):
        assert convert({"state": [], "labels": None}) == {}

    def test_invalid_values_are_dropped(self, convert):
        assert convert({"labels": [A, "nope"], "priority": ["high", "highest"]}) == {
            "and": [{"label_id__in": A}, {"priority__in": "high"}]
        }

    def test_no_valid_values_drops_the_filter(self, convert):
        assert convert({"state_group": ["sleeping"]}) == {}
        assert convert({"assignees": "not-a-uuid"}) == {}

    def test_unsupported_keys_are_ignored(self, convert):
        assert convert({"colour": ["red"]}) == {}


@pytest.mark.unit
class TestDates:
    def test_exact_date(self, convert):
        assert convert({"start_date": ["2026-01-02"]}) == {"start_date__exact": "2026-01-02"}

    def test_single_date_value(self, convert):
        assert convert({"target_date": "2026-01-02"}) == {"target_date__exact": "2026-01-02"}

    def test_after_and_before_make_a_range(self, convert):
        result = convert({"target_date": ["2026-12-31;before", "2026-01-01;after"]})
        assert result == {"target_date__range": "2026-01-01,2026-12-31"}

    def test_relative_and_complex_dates_are_skipped(self, convert):
        assert convert({"start_date": ["2_weeks;after;fromnow"]}) == {}
        assert convert({"start_date": ["2026-01-01", "2026-01-02", "2026-01-03"]}) == {}
        assert convert({"start_date": ["2026-01-01;after"]}) == {}
        assert convert({"start_date": ["2026-01-01;sideways", "2026-02-01;after"]}) == {}

    def test_invalid_dates_are_skipped(self, convert):
        assert convert({"start_date": ["not a date"]}) == {}
        assert convert({"start_date": ["not a date;after", "2026-02-01;before"]}) == {}


@pytest.mark.unit
class TestStrictMode:
    def test_unsupported_key(self):
        with pytest.raises(ValueError, match="Unsupported filter key"):
            LegacyToRichFiltersConverter().convert({"colour": ["red"]}, strict=True)

    def test_some_invalid_values(self):
        with pytest.raises(ValueError, match="Invalid values for labels"):
            LegacyToRichFiltersConverter().convert({"labels": [A, "nope"]}, strict=True)

    def test_invalid_single_value(self):
        with pytest.raises(ValueError, match="Invalid value for priority"):
            LegacyToRichFiltersConverter().convert({"priority": "highest"}, strict=True)

    def test_invalid_dates(self):
        converter = LegacyToRichFiltersConverter()
        with pytest.raises(ValueError, match="Invalid date format"):
            converter.convert({"start_date": ["not a date"]}, strict=True)
        with pytest.raises(ValueError, match="Invalid date format"):
            converter.convert({"start_date": ["nope;after", "2026-01-01;before"]}, strict=True)


@pytest.mark.unit
class TestConfiguration:
    def test_extra_mappings_extend_the_defaults(self):
        converter = LegacyToRichFiltersConverter(
            field_mappings={"team": "team_id"},
            uuid_fields={"team_id"},
            valid_choices={"priority": ["critical"]},
            date_fields={"due"},
        )
        assert converter.convert({"team": [A], "priority": ["critical"]}) == {
            "and": [{"team_id__in": A}, {"priority__in": "critical"}]
        }
        assert "state" in converter.FIELD_MAPPINGS

    def test_replacing_the_defaults(self):
        converter = LegacyToRichFiltersConverter(field_mappings={"state": "status_id"}, extend_defaults=False)
        assert converter.convert({"state": ["open"], "priority": ["high"]}) == {"status_id__in": "open"}

    def test_adding_fields_one_by_one(self):
        converter = LegacyToRichFiltersConverter()
        converter.add_field_mapping("owner", "owner_id")
        converter.add_uuid_field("owner_id")
        converter.add_choice_field("size", ["s", "m"])
        converter.add_date_field("due_on")
        converter.update_mappings(
            field_mappings={"size": "size", "due": "due_on"},
            uuid_fields={"x"},
            valid_choices={"y": ["z"]},
            date_fields={"w"},
        )
        result = converter.convert({"owner": [B, "x"], "size": ["s", "xl"], "due": "2026-01-01"})
        assert result == {"and": [{"owner_id__in": B}, {"size__in": "s"}, {"due_on__exact": "2026-01-01"}]}

    def test_datetimes_are_valid_dates(self):
        assert LegacyToRichFiltersConverter()._validate_date(datetime(2026, 1, 1)) is True
        assert LegacyToRichFiltersConverter()._validate_date(42) is False
