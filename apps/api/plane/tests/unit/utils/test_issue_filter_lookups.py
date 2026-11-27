"""The work item filters: query parameters (GET) or a JSON body (POST) to Django lookups."""

from datetime import timedelta
from uuid import UUID, uuid4

from unittest import mock

import pytest
from django.utils import timezone

from plane.utils.issue_filters import filter_valid_uuids, issue_filters

A, B = str(uuid4()), str(uuid4())


@pytest.mark.unit
class TestIdFilters:
    @pytest.mark.parametrize(
        "param, lookup",
        [
            ("state", "state__in"),
            ("project", "project__in"),
            ("mentions", "issue_mention__mention__id__in"),
            ("subscriber", "issue_subscribers__subscriber_id__in"),
        ],
    )
    def test_get_keeps_only_valid_ids(self, param, lookup):
        result = issue_filters({param: f"{A},not-a-uuid,null,{B}"}, "GET")
        assert result[lookup] == [UUID(A), UUID(B)]

    @pytest.mark.parametrize(
        "param, lookup, isnull",
        [
            ("parent", "parent__in", "parent__isnull"),
            ("labels", "labels__in", "labels__isnull"),
            ("assignees", "assignees__in", "assignees__isnull"),
            ("created_by", "created_by__in", "created_by__isnull"),
            ("logged_by", "logged_by__in", "logged_by__isnull"),
            ("cycle", "issue_cycle__cycle_id__in", "issue_cycle__cycle_id__isnull"),
            ("module", "issue_module__module_id__in", "issue_module__module_id__isnull"),
        ],
    )
    def test_none_means_unset(self, param, lookup, isnull):
        result = issue_filters({param: f"None,{A}"}, "GET")
        assert result[isnull] is True
        assert result[lookup] == [UUID(A)]

    def test_relation_filters_skip_deleted_links(self):
        result = issue_filters({"labels": A, "assignees": A, "cycle": A, "module": A, "subscriber": A}, "GET")
        for key in (
            "label_issue__deleted_at__isnull",
            "issue_assignee__deleted_at__isnull",
            "issue_cycle__deleted_at__isnull",
            "issue_module__deleted_at__isnull",
            "issue_subscribers__deleted_at__isnull",
        ):
            assert result[key] is True

    def test_post_takes_lists_as_they_are(self):
        body = {"state": [A], "labels": [A, B], "assignees": [B], "cycle": [A], "project": [A], "logged_by": [A]}
        result = issue_filters(body, "POST")
        assert result["state__in"] == [A]
        assert result["labels__in"] == [A, B]
        assert result["issue_cycle__cycle_id__in"] == [A]
        assert result["logged_by__in"] == [A]

    def test_null_and_empty_values_add_nothing(self):
        assert "state__in" not in issue_filters({"state": "null"}, "GET")
        assert "state__in" not in issue_filters({"state": ""}, "GET")
        assert "state__in" not in issue_filters({"state": "null"}, "POST")

    def test_prefix_is_applied(self):
        result = issue_filters({"priority": "high"}, "GET", prefix="issue__")
        assert result == {"issue__priority__in": ["high"]}

    def test_invalid_uuids_are_dropped(self):
        assert filter_valid_uuids(["x", A]) == [UUID(A)]


@pytest.mark.unit
class TestValueFilters:
    def test_choice_lists(self):
        result = issue_filters(
            {"priority": "high,urgent", "state_group": "started", "estimate_point": "1,2", "inbox_status": "1"}, "GET"
        )
        assert result["priority__in"] == ["high", "urgent"]
        assert result["state__group__in"] == ["started"]
        assert result["estimate_point__in"] == ["1", "2"]
        assert result["issue_intake__status__in"] == ["1"]

    def test_intake_status_from_a_body_uses_its_own_value(self):
        result = issue_filters({"intake_status": [-2, 1]}, "POST")
        assert result["issue_intake__status__in"] == [-2, 1]

    def test_intake_status_from_the_query(self):
        assert issue_filters({"intake_status": "0,1"}, "GET")["issue_intake__status__in"] == ["0", "1"]

    def test_name_search(self):
        assert issue_filters({"name": "retry"}, "GET") == {"name__icontains": "retry"}
        assert issue_filters({"name": ""}, "GET") == {}

    @pytest.mark.parametrize(
        "kind, groups",
        [
            ("backlog", ["backlog"]),
            ("active", ["unstarted", "started"]),
            ("all", ["backlog", "unstarted", "started", "on_hold", "completed", "cancelled"]),
        ],
    )
    def test_type(self, kind, groups):
        assert issue_filters({"type": kind}, "GET")["state__group__in"] == groups

    def test_sub_issues_hidden_unless_asked(self):
        assert issue_filters({"sub_issue": "false"}, "GET")["parent__isnull"] is True
        assert issue_filters({"sub_issue": "true"}, "GET") == {}
        assert issue_filters({"sub_issue": "false"}, "POST")["parent__isnull"] is True

    def test_start_and_target_dates_required(self):
        result = issue_filters({"start_target_date": "true"}, "GET")
        assert result == {"target_date__isnull": False, "start_date__isnull": False}


@pytest.mark.unit
class TestDateFilters:
    # one fixed moment, so a run that crosses midnight can't compare two different days
    now = timezone.now()
    today = now.date()

    @pytest.fixture(autouse=True)
    def frozen_clock(self):
        with mock.patch("plane.utils.issue_filters.timezone.now", return_value=self.now):
            yield

    def test_after_and_before(self):
        result = issue_filters({"target_date": "2026-01-01;after,2026-12-31;before"}, "GET")
        assert result["target_date__gte"] == "2026-01-01"
        assert result["target_date__lte"] == "2026-12-31"

    def test_exact_day(self):
        assert issue_filters({"start_date": "2026-03-04"}, "GET") == {"start_date__contains": "2026-03-04"}

    @pytest.mark.parametrize(
        "query, lookup, delta",
        [
            ("2_weeks;after;fromnow", "gte", timedelta(weeks=2)),
            ("2_weeks;after;ago", "gte", -timedelta(weeks=2)),
            ("2_weeks;before;fromnow", "lte", timedelta(weeks=2)),
            ("2_weeks;before;ago", "lte", -timedelta(weeks=2)),
            ("1_months;after;fromnow", "gte", timedelta(days=30)),
            ("1_months;after;ago", "gte", -timedelta(days=30)),
            ("1_months;before;fromnow", "lte", timedelta(days=30)),
            ("1_months;before;ago", "lte", -timedelta(days=30)),
        ],
    )
    def test_relative_dates(self, query, lookup, delta):
        result = issue_filters({"target_date": query}, "GET")
        assert result[f"target_date__{lookup}"] == self.today + delta

    @pytest.mark.parametrize("field", ["created_at", "updated_at", "completed_at"])
    def test_timestamps_filter_by_day(self, field):
        result = issue_filters({field: "2026-05-01;after"}, "GET")
        assert result[f"{field}__date__gte"] == "2026-05-01"
        result = issue_filters({field: ["2026-05-01;before"]}, "POST")
        assert result[f"{field}__date__lte"] == "2026-05-01"

    @pytest.mark.parametrize("field", ["start_date", "target_date"])
    def test_dates_from_a_body(self, field):
        assert issue_filters({field: ["2026-05-01;after"]}, "POST") == {f"{field}__gte": "2026-05-01"}

    def test_unknown_parameters_are_ignored(self):
        assert issue_filters({"colour": "red"}, "GET") == {}
