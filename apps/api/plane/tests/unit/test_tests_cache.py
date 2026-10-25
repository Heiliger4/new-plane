"""The tests' in-memory cache keeps the django_redis pattern methods the code relies on."""

import pytest
from django.conf import settings
from django.core.cache import cache

from plane.utils.cache import generate_cache_key


@pytest.mark.unit
class TestPatternLocMemCache:
    def test_tests_never_use_the_apps_redis(self):
        assert settings.CACHES["default"]["BACKEND"] == "plane.tests.cache.PatternLocMemCache"

    def test_keys_and_delete_pattern_use_glob_patterns(self):
        cache.set_many({"throttle_login_1": 1, "throttle_login_2": 2, "throttle_other": 3, "page:1": 4})

        assert sorted(cache.keys("throttle_login_*")) == ["throttle_login_1", "throttle_login_2"]
        assert cache.delete_pattern("throttle_*") == 3
        assert cache.keys("*") == ["page:1"]

    def test_expired_keys_are_not_listed(self):
        cache.set("short", 1, timeout=-1)
        cache.set("long", 1)

        assert cache.keys("*") == ["long"]

    def test_invalidating_every_cached_variant_of_a_path(self, rf):
        from plane.utils.cache import invalidate_cache_directly

        key = generate_cache_key("/api/workspaces/acme/members/", None)
        cache.set(f"{key}-page-1", "cached")
        cache.set(f"{key}-page-2", "cached")
        cache.set("unrelated", "kept")
        request = rf.get("/")
        request.user = type("Anonymous", (), {"is_anonymous": True})()

        invalidate_cache_directly(path="/api/workspaces/acme/members/", user=False, request=request, multiple=True)

        assert cache.keys(f"*{key}*") == []
        assert cache.get("unrelated") == "kept"
