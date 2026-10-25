"""
Password sign-in protection against guessing and credential stuffing.

Two limits apply to every password sign-in (web app, public spaces and Super Admin):
- per client address: the shared authentication throttle (AUTHENTICATION_RATE_LIMIT, 10/minute by default);
- per account: after MAX_FAILURES wrong passwords within WINDOW_SECONDS the address is locked for the rest of the
  window, whoever is trying and from wherever. It is keyed by the email typed in, so it behaves the same whether or
  not an account exists, and a correct password doesn't get through while it is locked.
"""

# Python imports
import hashlib
import hmac
import time

# Django imports
from django.conf import settings
from django.core.cache import cache

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60


def _key(email):
    digest = hmac.new(settings.SECRET_KEY.encode(), str(email or "").strip().lower().encode(), hashlib.sha256)
    return f"login_guard:{digest.hexdigest()[:40]}"


def _recent(email):
    now = time.time()
    return [moment for moment in (cache.get(_key(email)) or []) if now - moment < WINDOW_SECONDS]


def is_locked(email):
    return len(_recent(email)) >= MAX_FAILURES


def record_failure(email, request=None):
    failures = [*_recent(email), time.time()]
    cache.set(_key(email), failures, WINDOW_SECONDS)
    if len(failures) == MAX_FAILURES:
        from plane.utils.security_alerts import alert

        alert(
            "account-locked",
            request,
            account=email,
            details={"failures": MAX_FAILURES, "locked_for_minutes": WINDOW_SECONDS // 60},
        )
    return len(failures)


def reset(email):
    cache.delete(_key(email))
