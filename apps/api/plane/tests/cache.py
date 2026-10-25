"""
The tests' own cache: in memory, one per test process, so tests never read or write the Redis a running app uses and
parallel workers (pytest -n) can't see each other's keys. It adds the two django_redis pattern methods the code
relies on (`keys`, `delete_pattern`), with the same glob patterns.
"""

# Python imports
from fnmatch import fnmatchcase

# Django imports
from django.core.cache.backends.locmem import LocMemCache


class PatternLocMemCache(LocMemCache):
    def _matching(self, pattern, version=None):
        """The stored keys (as made) whose original key matches `pattern`, with those original keys."""
        prefix = self.make_key("", version=version)
        with self._lock:
            stored = list(self._cache.keys())
        return [
            (made, made[len(prefix) :])
            for made in stored
            if made.startswith(prefix) and fnmatchcase(made[len(prefix) :], pattern)
        ]

    def keys(self, pattern, version=None):
        return [key for made, key in self._matching(pattern, version) if self.has_key(key, version=version)]

    def delete_pattern(self, pattern, version=None):
        keys = self.keys(pattern, version=version)
        self.delete_many(keys, version=version)
        return len(keys)
