"""Unit tests for the workspace estimate scale rules (plane.utils.estimate_scale)."""

from datetime import date

import pytest

from plane.utils.estimate_scale import (
    DEFAULT_POINTS,
    LEVEL_COUNT,
    TEMPLATES,
    clean_points,
    clean_scale,
    level_points,
    percentage,
    points_on,
)


def levels(*names):
    return [{"name": name, "description": ""} for name in names]


@pytest.mark.unit
class TestTemplates:
    def test_every_template_has_six_levels(self):
        for key, template in TEMPLATES.items():
            if key != "custom":
                assert len(template["names"]) == LEVEL_COUNT, key

    def test_default_points_give_round_percentages(self):
        assert [percentage(DEFAULT_POINTS, key) for key in range(1, 7)] == [10, 20, 30, 50, 80, 100]


@pytest.mark.unit
class TestCleanScale:
    def test_custom_names_are_kept_in_order(self):
        scale_type, template, cleaned = clean_scale(
            {
                "template": "custom",
                "type": "categories",
                "levels": levels("Quick Fix", "Small", "Std", "Big", "Major", "Epic"),
            }
        )
        assert (scale_type, template) == ("categories", "custom")
        assert [level["key"] for level in cleaned] == [1, 2, 3, 4, 5, 6]
        assert cleaned[0]["name"] == "Quick Fix"

    def test_template_decides_the_type(self):
        scale_type, _, _ = clean_scale(
            {"template": "fibonacci", "type": "categories", "levels": levels("1", "2", "3", "5", "8", "13")}
        )
        assert scale_type == "points"

    @pytest.mark.parametrize(
        "data",
        [
            {"template": "unknown", "levels": levels("a", "b", "c", "d", "e", "f")},
            {"template": "custom", "type": "time", "levels": levels("a", "b", "c", "d", "e", "f")},
            {"template": "custom", "type": "categories", "levels": levels("a", "b", "c", "d", "e")},
            {"template": "custom", "type": "categories", "levels": levels("a", "b", "c", "d", "e", "")},
            {"template": "custom", "type": "categories", "levels": levels("a", "b", "c", "d", "e", "A")},
            {"template": "custom", "type": "categories", "levels": levels("a", "b", "c", "d", "e", "x" * 21)},
            {"template": "custom", "type": "points", "levels": levels("1", "2", "3", "4", "5", "six")},
        ],
    )
    def test_bad_scales_are_refused(self, data):
        with pytest.raises(ValueError):
            clean_scale(data)


@pytest.mark.unit
class TestPoints:
    def test_points_must_increase(self):
        assert clean_points([1, 2, 3, 5, 8, 12]) == [1, 2, 3, 5, 8, 12]
        for bad in ([1, 2, 2, 5, 8, 10], [1, 2, 3], [0, 1, 2, 3, 4, 5], [1, 2, 3, 4, 5, 101], [1, 2, 3, 4, 5, "x"]):
            with pytest.raises(ValueError):
                clean_points(bad)

    def test_one_decimal_at_most(self):
        assert clean_points([0.5, 1, 1.5, 2, 2.5, 3]) == [0.5, 1, 1.5, 2, 2.5, 3]
        with pytest.raises(ValueError):
            clean_points([0.25, 1, 2, 3, 4, 5])

    def test_the_version_in_effect_follows_the_start_date(self):
        versions = [(date(2000, 1, 1), [1, 2, 3, 5, 8, 10]), (date(2026, 11, 1), [1, 2, 3, 5, 8, 12])]
        assert points_on(versions, date(2026, 10, 31))[-1] == 10
        assert points_on(versions, date(2026, 11, 1))[-1] == 12

    def test_levels_outside_the_scale_are_worth_nothing(self):
        assert level_points(DEFAULT_POINTS, 4) == 5
        assert level_points(DEFAULT_POINTS, None) == 0
        assert level_points(DEFAULT_POINTS, 7) == 0
