"""Test Settings"""

from .common import *  # noqa

DEBUG = True

# Send it in a dummy outbox
EMAIL_BACKEND = "plane.utils.email_backend.BrandedLocmemEmailBackend"

INSTALLED_APPS.append(  # noqa
    "plane.tests"
)

# Tests sign in without an authenticator; the two-factor tests switch it on themselves
TWO_FACTOR_REQUIRED = False

# Each test process caches in its own memory, never in the Redis a running app uses (see plane/tests/cache.py)
CACHES = {"default": {"BACKEND": "plane.tests.cache.PatternLocMemCache", "LOCATION": "plane-tests"}}
