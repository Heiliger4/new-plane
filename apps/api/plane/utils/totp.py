"""
Time-based one-time passwords (RFC 6238), the 6-digit codes Google Authenticator, Microsoft Authenticator,
1Password and the like show every 30 seconds. Standard library only.
"""

# Python imports
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

STEP_SECONDS = 30
DIGITS = 6
# accept the previous and next code too, for phones whose clock is a little off
DRIFT_STEPS = 1


def new_secret():
    """A random 160-bit secret, base32 encoded (what authenticator apps expect)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret):
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def code_at(secret, step):
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % (10**DIGITS)).zfill(DIGITS)


def current_step(now=None):
    return int((now if now is not None else time.time()) // STEP_SECONDS)


def matching_step(secret, code, now=None, after_step=None):
    """
    The time step `code` belongs to (within the allowed drift), or None. A step at or before `after_step` is
    refused, so a code can't be used twice.
    """
    code = "".join(character for character in str(code or "") if character.isdigit())
    if len(code) != DIGITS:
        return None
    # fail closed: with an empty or unreadable secret every "code" would be computable by anyone
    try:
        if len(_key(secret or "")) < 10:
            return None
    except (ValueError, TypeError):
        return None
    step = current_step(now)
    for candidate in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
        if after_step is not None and candidate <= after_step:
            continue
        if hmac.compare_digest(code_at(secret, candidate), code):
            return candidate
    return None


def provisioning_uri(secret, account, issuer):
    """The otpauth:// link an authenticator app reads from a QR code (or opens on a phone)."""
    label = quote(f"{issuer}:{account}")
    query = urlencode(
        {"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": STEP_SECONDS}
    )
    return f"otpauth://totp/{label}?{query}"
