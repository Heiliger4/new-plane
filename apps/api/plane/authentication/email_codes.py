"""
One-time 6-digit codes sent by email, for a purpose (resetting a password, verifying the address of a new account).

Codes and tokens are kept only as keyed hashes (HMAC with the server secret) in the cache, with their expiry. Wrong
codes count; after MAX_ATTEMPTS the code is void. A correct code is used up and exchanged for a short-lived token.
Sending is limited per address (once a minute, MAX_SENDS_PER_HOUR an hour).
"""

# Python imports
import hashlib
import hmac
import secrets
import time

# Django imports
from django.conf import settings
from django.core.cache import cache

CODE_DIGITS = 6
CODE_TTL_SECONDS = 10 * 60
TOKEN_TTL_SECONDS = 10 * 60
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_SENDS_PER_HOUR = 5


def _digest(value):
    return hmac.new(settings.SECRET_KEY.encode(), str(value).encode(), hashlib.sha256).hexdigest()


def new_code():
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


class EmailCodes:
    def __init__(self, purpose):
        self.purpose = purpose

    def _key(self, kind, email):
        return f"{self.purpose}:{kind}:{_digest(str(email or '').strip().lower())[:40]}"

    def can_send(self, email):
        """(allowed, seconds to wait) for sending another code to this address."""
        now = time.time()
        sends = [moment for moment in (cache.get(self._key("sends", email)) or []) if now - moment < 3600]
        if sends and now - sends[-1] < RESEND_COOLDOWN_SECONDS:
            return False, int(RESEND_COOLDOWN_SECONDS - (now - sends[-1])) + 1
        if len(sends) >= MAX_SENDS_PER_HOUR:
            return False, int(3600 - (now - sends[0])) + 1
        return True, 0

    def note_send(self, email):
        now = time.time()
        sends = [moment for moment in (cache.get(self._key("sends", email)) or []) if now - moment < 3600]
        cache.set(self._key("sends", email), [*sends, now], 3600)

    def issue_code(self, email):
        """A new code for the address (replacing any earlier one); returns it in plain text, to be emailed."""
        code = new_code()
        cache.set(
            self._key("code", email),
            {"hash": _digest(code), "expires": time.time() + CODE_TTL_SECONDS, "attempts": 0},
            CODE_TTL_SECONDS,
        )
        return code

    def burn_dummy_code(self, email):
        """
        The same work as issuing a code, and a code that is stored but never sent, so that checking codes for the
        address then behaves exactly as for one that got a code (wrong, locked, expired) and reveals nothing either.
        """
        self.issue_code(email)

    def verify_code(self, email, code):
        """
        "ok" with a token, or "invalid" / "expired" / "locked". A used code can't be used again: it is removed as
        soon as it matches.
        """
        key = self._key("code", email)
        record = cache.get(key)
        if not record or record["expires"] < time.time():
            cache.delete(key)
            return "expired", None
        if record["attempts"] >= MAX_ATTEMPTS:
            return "locked", None
        if not hmac.compare_digest(record["hash"], _digest(str(code or "").strip())):
            record["attempts"] += 1
            remaining = max(1, int(record["expires"] - time.time()))
            if record["attempts"] >= MAX_ATTEMPTS:
                # too many wrong codes: this code is void
                cache.delete(key)
                return "locked", None
            cache.set(key, record, remaining)
            return "invalid", None
        cache.delete(key)
        token = secrets.token_urlsafe(32)
        cache.set(self._key("token", email), {"hash": _digest(token)}, TOKEN_TTL_SECONDS)
        return "ok", token

    def use_token(self, email, token):
        """True once for a valid token (it is removed on use)."""
        key = self._key("token", email)
        record = cache.get(key)
        if not record or not token:
            return False
        if not hmac.compare_digest(record["hash"], _digest(token)):
            return False
        cache.delete(key)
        return True

    def token_is_valid(self, email, token):
        record = cache.get(self._key("token", email))
        return bool(record and token and hmac.compare_digest(record["hash"], _digest(token)))
