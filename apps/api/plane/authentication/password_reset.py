"""
Resetting a forgotten password with a one-time code sent by email (see plane.authentication.email_codes).

1. request(email): if the address belongs to an active account, a 6-digit code is emailed. The answer is the same
   either way, and takes the same work, so it never tells whether an account exists.
2. verify(email, code): a correct, unexpired code is exchanged (once) for a short-lived reset token. Wrong codes
   count; after MAX_ATTEMPTS the code is void and a new one has to be requested.
3. complete(email, token, password): the token (used once) lets the password be changed; every open session of the
   account is then signed out.
"""

from plane.authentication.email_codes import (  # noqa: F401 (re-exported)
    CODE_DIGITS,
    CODE_TTL_SECONDS,
    MAX_ATTEMPTS,
    MAX_SENDS_PER_HOUR,
    RESEND_COOLDOWN_SECONDS,
    TOKEN_TTL_SECONDS,
    EmailCodes,
    new_code,
)

_codes = EmailCodes("password_reset")

can_send = _codes.can_send
note_send = _codes.note_send
issue_code = _codes.issue_code
burn_dummy_code = _codes.burn_dummy_code
verify_code = _codes.verify_code
use_token = _codes.use_token
token_is_valid = _codes.token_is_valid
