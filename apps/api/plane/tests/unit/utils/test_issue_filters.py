import pytest

from plane.utils.issue_filters import filter_updated_at


@pytest.mark.unit
class TestFilterUpdatedAt:
    """Regression test for the "Updated At" filter bug — the filter was
    applying to the `created_at` column instead of `updated_at`, so work
    items updated today but created earlier never showed up under
    `Updated At -> is -> today`. See issue #9316."""

    def test_get_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        # The filter must key on updated_at, not created_at. A bare date goes through
        # date_filter's single-value branch, which appends a lookup suffix
        # (updated_at__date__contains), so match on the prefix rather than the exact key.
        assert any(key.startswith("updated_at__date") for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_csv_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-25,2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_post_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": ["2026-06-26"]}
        filter_updated_at(params, issue_filter, method="POST")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_prefix_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET", prefix="cycle_issue__")
        keys = list(issue_filter)
        assert any("cycle_issue__updated_at" in k for k in keys)
        assert not any("created_at" in k for k in keys)

    def test_empty_get_filter_is_noop(self):
        issue_filter = {}
        params = {"updated_at": ""}
        filter_updated_at(params, issue_filter, method="GET")
        assert issue_filter == {}


@pytest.mark.unit
class TestFiltersSentInABody:
    """Saved views and POSTed filters carry lists instead of comma-separated text."""

    def test_lists_become_in_lookups(self):
        from plane.utils.issue_filters import issue_filters

        params = {
            "state_group": ["started"],
            "estimate_point": ["e1"],
            "parent": ["p1"],
            "mentions": ["u1"],
            "created_by": ["u2"],
            "module": ["m1"],
            "inbox_status": [1],
            "subscriber": ["u3"],
        }
        result = issue_filters(params, "POST")
        # module and subscriber filters always skip removed links
        assert result.pop("issue_module__deleted_at__isnull") is True
        assert result.pop("issue_subscribers__deleted_at__isnull") is True
        assert result == {
            "state__group__in": ["started"],
            "estimate_point__in": ["e1"],
            "parent__in": ["p1"],
            "issue_mention__mention__id__in": ["u1"],
            "created_by__in": ["u2"],
            "issue_module__module_id__in": ["m1"],
            "issue_intake__status__in": [1],
            "issue_subscribers__subscriber_id__in": ["u3"],
        }

    def test_empty_and_null_values_add_nothing(self):
        from plane.utils.issue_filters import issue_filters

        keys = ("state_group", "estimate_point", "parent", "mentions", "created_by", "module", "subscriber")
        for empty in ("null", []):
            result = issue_filters({key: empty for key in keys}, "POST")
            assert not [key for key in result if not key.endswith("deleted_at__isnull")]
