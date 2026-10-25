"""Unit tests for the KPI framework: calendar, weights, dimension formulas and the template registry."""

from datetime import date, datetime, timezone as dt_timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from plane.utils.kpi_framework.calendar import count_working_days, schedule_variance_days
from plane.utils.kpi_framework.dimensions import FORMULA_REGISTRY, DataSource, ScoringContext
from plane.utils.kpi_framework.engine import work_item_points
from plane.utils.kpi_framework.providers import PROVIDER_REGISTRY
from plane.utils.kpi_framework.templates import (
    DEFAULT_TEMPLATE_KEY,
    TEMPLATE_REGISTRY,
    KPITemplate,
    TemplateDimension,
    get_template,
    register_template,
)
from plane.utils.kpi_framework.versions import (
    VersionError,
    align_dimensions,
    apply_changes,
    rating_dimensions,
    auto_balance,
    spread_difference,
    disable_dimension,
    distribute,
    enable_dimension,
    enabled_total,
    next_version_label,
    resolve_version,
)


def context(**kwargs):
    defaults = {"member_id": "m", "team_id": "t", "period_start": date(2026, 9, 1), "period_end": date(2026, 9, 30)}
    return ScoringContext(**{**defaults, **kwargs})


def dims(*weights):
    return [
        {"key": f"d{index}", "weight": weight, "enabled": True, "last_enabled_weight": weight}
        for index, weight in enumerate(weights)
    ]


@pytest.mark.unit
class TestWorkingDays:
    def test_friday_to_tuesday_is_three_working_days(self):
        assert count_working_days(date(2026, 10, 9), date(2026, 10, 13)) == 3

    def test_weekend_between_due_and_completion_is_not_late(self):
        # Due Friday, done Monday: one working day late, not three
        assert schedule_variance_days(date(2026, 10, 9), date(2026, 10, 12)) == -1

    def test_early_completion_is_positive(self):
        # Due Thursday 2026-09-10, done Tuesday 2026-09-08: two working days early
        assert schedule_variance_days(date(2026, 9, 10), date(2026, 9, 8)) == 2

    def test_missing_dates_mean_on_time(self):
        assert schedule_variance_days(None, date(2026, 9, 8)) == 0


@pytest.mark.unit
class TestWeights:
    def test_distribute_never_drifts_from_the_total(self):
        assert sum(distribute(100, [1, 1, 1])) == 100

    def test_auto_balance_with_all_zero_weights_splits_evenly(self):
        balanced = auto_balance(dims(0, 0, 0, 0))
        assert [item["weight"] for item in balanced] == [25, 25, 25, 25]

    def test_disabling_redistributes_to_100(self):
        result = disable_dimension(dims(20, 20, 15, 20, 10, 15), "d4")
        assert enabled_total(result) == 100
        disabled = next(item for item in result if item["key"] == "d4")
        assert disabled["enabled"] is False and disabled["weight"] == 0 and disabled["last_enabled_weight"] == 10

    def test_reenabling_restores_the_last_weight(self):
        disabled = disable_dimension(dims(20, 20, 15, 20, 10, 15), "d4")
        restored = enable_dimension(disabled, "d4")
        assert next(item for item in restored if item["key"] == "d4")["weight"] == 10
        assert enabled_total(restored) == 100

    def test_last_enabled_dimension_cannot_be_disabled(self):
        with pytest.raises(VersionError):
            disable_dimension(dims(100), "d0")

    def test_next_version_label(self):
        versions = [SimpleNamespace(version="v2.0"), SimpleNamespace(version="v2.1")]
        assert next_version_label(versions, "v2.0") == "v2.2"

    def test_version_resolution_uses_the_start_date(self):
        old = SimpleNamespace(status="historical", enforced_date=date(2026, 9, 1), created_at=1, version="v1.0")
        new = SimpleNamespace(status="active", enforced_date=date(2026, 10, 1), created_at=2, version="v2.0")
        draft = SimpleNamespace(status="draft", enforced_date=None, created_at=3, version="v2.1")
        versions = [old, new, draft]
        assert resolve_version(versions, date(2026, 9, 20)) is old
        assert resolve_version(versions, date(2026, 10, 2)) is new
        # Work that predates every version uses the earliest one
        assert resolve_version(versions, date(2026, 1, 1)) is old


@pytest.mark.unit
class TestDimensions:
    def test_delivery_is_net_over_base_points(self):
        result = FORMULA_REGISTRY["delivery"].score(
            context(work_items=[{"base_points": 5, "net_points": 9}]), {"key": "delivery"}
        )
        assert result.score == Decimal("180.00")

    def test_delivery_without_work_has_no_data(self):
        result = FORMULA_REGISTRY["delivery"].score(context(), {"key": "delivery"})
        assert result.score == 0 and result.has_data is False

    def test_testing_deducts_by_severity(self):
        issues = [{"severity": "Minor"}, {"severity": "Major"}, {"severity": "Info"}]
        result = FORMULA_REGISTRY["testing"].score(
            context(external={DataSource.ISSUE_TRACKER: issues}), {"key": "testing"}
        )
        assert result.score == Decimal("45.00")

    def test_testing_floors_at_zero(self):
        issues = [{"severity": "Critical"}] * 3
        result = FORMULA_REGISTRY["testing"].score(
            context(external={DataSource.ISSUE_TRACKER: issues}), {"key": "testing"}
        )
        assert result.score == 0

    def test_stability_deducts_per_incident(self):
        incidents = [{"severity": "Critical"}, {"severity": "Major"}, {"severity": "Minor"}]
        result = FORMULA_REGISTRY["stability"].score(
            context(external={DataSource.INCIDENT_MANAGEMENT: incidents}), {"key": "stability"}
        )
        assert result.score == Decimal("60.00")

    def test_security_is_the_average_pass_rate(self):
        scans = [{"auditPassRate": 90}, {"auditPassRate": 100}]
        result = FORMULA_REGISTRY["security"].score(
            context(external={DataSource.SECURITY_SCANNER: scans}), {"key": "security"}
        )
        assert result.score == Decimal("95.00")

    def test_rating_dimension_uses_the_latest_rating_or_default(self):
        rated_at = datetime(2026, 10, 1, tzinfo=dt_timezone.utc)
        rating = SimpleNamespace(score=100, rater_id=None, rated_at=rated_at)
        quality = FORMULA_REGISTRY["engineering_quality"]
        config = {"key": "engineering_quality"}
        assert quality.score(context(ratings={"engineering_quality": rating}), config).score == 100
        assert quality.score(context(ratings={}), config).score == 80
        assert FORMULA_REGISTRY["collaboration"].score(context(ratings={}), {"key": "collaboration"}).score == 60

    def test_simulator_example_totals_106(self):
        """
        The spec's worked example: 180, 80, 80, 100, 100, 80 with Development weights 20/20/15/20/10/15.
        The spec states 110, but the weighted sum is 36 + 16 + 12 + 20 + 10 + 12 = 106.
        """
        template = get_template(DEFAULT_TEMPLATE_KEY)
        scores = {
            "delivery": 180,
            "engineering_quality": 80,
            "testing": 80,
            "stability": 100,
            "security": 100,
            "collaboration": 80,
        }
        total = sum(Decimal(scores[item.key]) * item.weight / 100 for item in template.dimensions)
        assert total == Decimal("106")


@pytest.mark.unit
class TestDeliveryPoints:
    def item(self, target, completed):
        return {
            "id": "1",
            "name": "x",
            "sequence_id": 1,
            "project__identifier": "P",
            "start_date": date(2026, 9, 1),
            "target_date": target,
            "completed_at": datetime(completed.year, completed.month, completed.day, 12, tzinfo=dt_timezone.utc),
            "created_at": None,
        }

    def level(self, key, name):
        return {"key": key, "name": name}

    def version(self, **rules):
        return SimpleNamespace(
            version="v2.0", schedule_rules={"day_cost_rate": 2, "bonus_active": True, "penalty_active": True, **rules}
        )

    def test_large_task_two_days_early_earns_150_percent(self):
        points = work_item_points(
            self.item(date(2026, 9, 10), date(2026, 9, 8)), self.level(5, "XL"), True, self.version(), 8
        )
        assert points["base_points"] == 8 and points["net_points"] == 12
        assert points["estimate_level"] == 5 and points["estimate_name"] == "XL"

    def test_late_penalty_never_goes_negative(self):
        points = work_item_points(
            self.item(date(2026, 9, 1), date(2026, 9, 30)), self.level(1, "XS"), True, self.version(), 1
        )
        assert points["net_points"] == 0

    def test_disabled_bonus_gives_base_points(self):
        points = work_item_points(
            self.item(date(2026, 9, 10), date(2026, 9, 8)),
            self.level(4, "L"),
            True,
            self.version(bonus_active=False),
            5,
        )
        assert points["net_points"] == 5

    def test_unestimated_item_is_marked(self):
        points = work_item_points(
            self.item(date(2026, 9, 10), date(2026, 9, 10)), self.level(1, "XS"), False, self.version(), 1
        )
        assert points["base_points"] == 1 and points["estimate_assigned"] is False


@pytest.mark.unit
class TestRegistry:
    def test_default_template_is_registered_and_system(self):
        assert TEMPLATE_REGISTRY[DEFAULT_TEMPLATE_KEY].is_system

    def test_every_configured_template_sums_to_100(self):
        assert [key for key, template in TEMPLATE_REGISTRY.items() if template.is_configured] == [DEFAULT_TEMPLATE_KEY]
        for template in (item for item in TEMPLATE_REGISTRY.values() if item.is_configured):
            assert sum(item.weight for item in template.dimensions if item.enabled) == 100

    def test_registering_a_bad_template_fails(self):
        with pytest.raises(ValueError):
            register_template(
                KPITemplate(
                    key="broken", name="Broken", description="", dimensions=(TemplateDimension("delivery", 50),)
                )
            )
        with pytest.raises(ValueError):
            register_template(
                KPITemplate(key="unknown", name="U", description="", dimensions=(TemplateDimension("nope", 100),))
            )
        assert "broken" not in TEMPLATE_REGISTRY

    def test_mock_records_are_stable_per_member(self):
        provider = PROVIDER_REGISTRY[DataSource.ISSUE_TRACKER]
        member = {"id": "6f1c1f3e-1111-4222-8333-944455556666", "email": "someone@example.com", "display_name": "x"}
        first = provider.mock_records_for(member)
        assert first and first == provider.mock_records_for(member)
        assert len({record["developerId"] for record in first}) == 1


@pytest.mark.unit
class TestCustomDimensions:
    def draft(self):
        template = get_template(DEFAULT_TEMPLATE_KEY)
        return template, SimpleNamespace(
            dimensions=template.default_dimension_config(),
            schedule_rules={"day_cost_rate": 2, "bonus_active": True, "penalty_active": True},
            notes="",
        )

    def test_add_a_dimension_that_reuses_a_formula(self):
        template, version = self.draft()
        apply_changes(
            template,
            version,
            {"add_dimension": {"label": "Communication", "formula": "lead_rating", "weight": 10}},
        )
        added = next(item for item in version.dimensions if item["key"] == "communication")
        assert added["formula"] == "lead_rating" and added["is_core"] is False and added["weight"] > 0
        # the new dimension pushed the total to 110%, so it was rebalanced to 100%
        assert version.rebalanced is True and enabled_total(version.dimensions) == 100
        assert [item["key"] for item in rating_dimensions(template, version)] == [
            "engineering_quality",
            "collaboration",
            "communication",
        ]

    def test_unknown_formula_and_duplicate_keys_are_rejected(self):
        template, version = self.draft()
        with pytest.raises(VersionError):
            apply_changes(template, version, {"add_dimension": {"label": "X", "formula": "nope", "weight": 5}})
        with pytest.raises(VersionError):
            apply_changes(template, version, {"add_dimension": {"label": "Delivery", "formula": "delivery"}})

    def test_core_dimensions_cannot_be_removed_but_custom_ones_can(self):
        template, version = self.draft()
        with pytest.raises(VersionError):
            apply_changes(template, version, {"remove_dimension": "delivery"})
        apply_changes(template, version, {"add_dimension": {"label": "Docs", "formula": "lead_rating", "weight": 5}})
        apply_changes(template, version, {"remove_dimension": "docs"})
        assert "docs" not in [item["key"] for item in version.dimensions]

    def test_old_versions_without_formulas_still_resolve(self):
        template = get_template(DEFAULT_TEMPLATE_KEY)
        stored = [{"key": "delivery", "weight": 100, "enabled": True, "last_enabled_weight": 100}]
        aligned = align_dimensions(template, stored)
        assert aligned[0]["formula"] == "delivery" and aligned[0]["label"] == "Delivery & Predictability"
        # the missing built-in dimensions come back disabled
        assert len(aligned) == 6 and enabled_total(aligned) == 100


@pytest.mark.unit
class TestSpreadDifference:
    def test_a_lowered_weight_is_shared_equally_by_the_others(self):
        dimensions = dims(8, 20, 7, 25, 4, 6)  # delivery went from 38 to 8
        spread = spread_difference(dimensions, {dimensions[0]["key"]})
        assert [item["weight"] for item in spread] == [8, 26, 13, 31, 10, 12]
        assert enabled_total(spread) == 100

    def test_a_raised_weight_takes_equally_and_never_below_zero(self):
        dimensions = dims(60, 1, 20, 20)
        spread = spread_difference(dimensions, {dimensions[0]["key"]})
        assert spread[0]["weight"] == 60 and min(item["weight"] for item in spread) >= 0
        assert enabled_total(spread) == 100


@pytest.mark.unit
class TestVersionInputChecks:
    """Every edit of a draft version is checked before it is stored."""

    draft = TestCustomDimensions.draft

    def test_weights_and_rules(self):
        from plane.utils.kpi_framework.versions import clean_schedule_rules, validate_weights

        for bad in (dims(101), dims(-1), dims(True), [{**dims(50)[0], "enabled": False}]):
            with pytest.raises(VersionError):
                validate_weights(bad)
        validate_weights(dims(60, 40))
        assert clean_schedule_rules({"day_cost_rate": "3"})["day_cost_rate"] == 3
        for rate in ("lots", -1, 11):
            with pytest.raises(VersionError):
                clean_schedule_rules({"day_cost_rate": rate})

    def test_distribute_and_spread_edge_cases(self):
        assert distribute(100, []) == []
        assert [item["weight"] for item in spread_difference(dims(50, 50), set())] == [50, 50]
        # only the edited one is enabled: everything is scaled instead
        assert enabled_total(spread_difference(dims(30), {"d0"})) == 100
        # the others are all at 0 and the edit freed nothing to take: scaled as well
        assert enabled_total(spread_difference(dims(110, 0), {"d0"})) == 100
        assert disable_dimension(dims(50, 50), "missing") == dims(50, 50)
        assert enable_dimension(dims(50, 50), "d0") == dims(50, 50)

    def test_bad_dimension_edits(self):
        bad_changes = [
            {"add_dimension": "Docs"},
            {"add_dimension": {"label": "!!!", "formula": "lead_rating"}},
            {"add_dimension": {"label": "Docs", "formula": "lead_rating", "weight": 101}},
            {"add_dimension": {"label": "", "formula": "lead_rating"}},
            {"add_dimension": {"label": "D" * 101, "formula": "lead_rating"}},
            {"remove_dimension": "nope"},
            {"dimensions": [{"key": "nope", "label": "x"}]},
            {"dimensions": [{"key": "delivery", "label": ""}]},
        ]
        for change in bad_changes:
            template, version = self.draft()
            with pytest.raises(VersionError):
                apply_changes(template, version, change)

    def test_good_dimension_edits(self):
        template, version = self.draft()
        apply_changes(
            template,
            version,
            {
                "dimensions": [
                    {"key": "delivery", "label": "Delivery", "short_label": "", "description": "On time"},
                    {"key": "security", "enabled": False},
                ],
                "notes": "Q4 change",
                "schedule_rules": {"day_cost_rate": 4},
            },
        )
        delivery = next(item for item in version.dimensions if item["key"] == "delivery")
        assert delivery["label"] == "Delivery" and delivery["short_label"] == "Delivery"
        assert version.notes == "Q4 change" and version.schedule_rules["day_cost_rate"] == 4.0
        assert not next(item for item in version.dimensions if item["key"] == "security")["enabled"]

    def test_only_drafts_are_enforced(self):
        from plane.utils.kpi_framework.versions import enforce_version

        with pytest.raises(VersionError):
            enforce_version([], SimpleNamespace(status="active", dimensions=dims(100)))
        with pytest.raises(VersionError):
            enforce_version([], SimpleNamespace(status="draft", dimensions=dims(60, 30)))


@pytest.mark.unit
class TestLiveDataSources:
    """A configured outside system is asked once an hour; when it fails, the bundled sample data is used."""

    @pytest.fixture
    def provider(self, monkeypatch):
        from django.core.cache import cache

        from plane.utils.kpi_framework.dimensions import DataSource

        monkeypatch.setenv("KPI_ISSUE_TRACKER_URL", "https://issues.example.test/")
        monkeypatch.setenv("KPI_ISSUE_TRACKER_TOKEN", "test-token")
        monkeypatch.delenv("KPI_DATA_SOURCE_MODE", raising=False)
        cache.clear()
        yield PROVIDER_REGISTRY[DataSource.ISSUE_TRACKER]
        cache.clear()

    def answer(self, payload):
        from unittest import mock

        response = mock.Mock()
        response.json.return_value = payload
        response.raise_for_status.return_value = None
        return response

    def test_live_then_cached(self, provider):
        from unittest import mock

        from plane.utils.kpi_framework.providers import SourceStatus

        member = {"id": "6f1c2a3b-0000-4000-8000-000000000001", "email": "dev/one@example.com"}
        with mock.patch("plane.utils.kpi_framework.providers.requests.get") as get:
            get.return_value = self.answer({"issues": [{"id": 1}, "junk"]})
            records, status = provider.fetch(member, date(2026, 9, 1), date(2026, 9, 30))
            assert status == SourceStatus.LIVE and records == [{"id": 1}]
            called_url = get.call_args.args[0]
            assert called_url.startswith("https://issues.example.test/api/v1/issues/developer/")
            assert "dev%2Fone%40example.com" in called_url  # the id can't change the path
            assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer test-token"
            again, status = provider.fetch(member, date(2026, 9, 1), date(2026, 9, 30))
            assert status == SourceStatus.CACHED and again == records and get.call_count == 1

    def test_failures_fall_back_to_sample_data(self, provider):
        from unittest import mock

        from plane.utils.kpi_framework.providers import SourceStatus

        member = {"id": "6f1c2a3b-0000-4000-8000-000000000002"}
        with mock.patch("plane.utils.kpi_framework.providers.requests.get") as get:
            get.return_value = self.answer({"unexpected": True})
            _, status = provider.fetch(member, date(2026, 9, 1), date(2026, 9, 30))
            assert status == SourceStatus.FALLBACK
            get.side_effect = ConnectionError("down")
            _, status = provider.fetch(member, date(2026, 10, 1), date(2026, 10, 31))
            assert status == SourceStatus.FALLBACK

    def test_mock_mode_and_unreadable_mock_files(self, provider, monkeypatch):
        from plane.utils.kpi_framework.providers import SourceStatus, get_provider

        monkeypatch.setenv("KPI_DATA_SOURCE_MODE", "mock")
        assert (
            provider.fetch({"id": "6f1c2a3b-0000-4000-8000-000000000003"}, date(2026, 9, 1), date(2026, 9, 30))[1]
            == SourceStatus.MOCK
        )
        monkeypatch.setattr(type(provider), "mock_file", "missing.json")
        assert (
            provider.mock_records() == []
            and provider.mock_records_for({"id": "6f1c2a3b-0000-4000-8000-000000000003"}) == []
        )
        assert get_provider("nope") is None
