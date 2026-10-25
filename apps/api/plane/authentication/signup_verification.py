"""
Signing up with email and password starts by proving the address: a 6-digit code is emailed, and the code is
exchanged for a token that the sign-up form sends along with the password.

Asking for a code answers the same way, after the same work, for every address, so the sign-up page never reveals
whether an address already has an account: a new address gets a code, an address with an account gets an email
saying so (and a code that is stored but never sent), and when sign-up is by invitation only, an address without
an invitation gets an email explaining that.
"""

# Python imports
import os

# Module imports
from plane.authentication.email_codes import CODE_TTL_SECONDS, EmailCodes

codes = EmailCodes("signup_verification")


def signup_allowed(email):
    from plane.db.models import WorkspaceMemberInvite
    from plane.license.utils.instance_value import get_configuration_value

    (ENABLE_SIGNUP,) = get_configuration_value(
        [{"key": "ENABLE_SIGNUP", "default": os.environ.get("ENABLE_SIGNUP", "1")}]
    )
    return ENABLE_SIGNUP != "0" or WorkspaceMemberInvite.objects.filter(email=email).exists()


def send_code(email):
    """Email the address what applies to it (see the module docstring). The caller has checked the rate limit."""
    from plane.bgtasks.signup_verification_task import signup_verification_email
    from plane.db.models import User

    codes.note_send(email)
    if User.objects.filter(email__iexact=email).exists():
        codes.burn_dummy_code(email)
        signup_verification_email.delay(email, "existing")
    elif not signup_allowed(email):
        codes.burn_dummy_code(email)
        signup_verification_email.delay(email, "not_allowed")
    else:
        code = codes.issue_code(email)
        signup_verification_email.delay(email, "code", code, CODE_TTL_SECONDS // 60)
