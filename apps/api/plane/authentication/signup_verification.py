"""
Signing up with email and password starts by proving the address: a 6-digit code is emailed, and the code is
exchanged for a token that the sign-up form sends along with the password.

Asking for a code answers the same way, after the same work, for every address, so the sign-up page never reveals
whether an address already has an account: a new address gets a code, an address with an account gets an email
saying so (and a code that is stored but never sent), and an address without an invitation gets an email
explaining that.

Nobody signs up on their own: accounts are made by admins (Workspace settings, Members, "Create account directly", or
Super Admin). The one exception is an invitation: an address with a pending workspace invitation can make its account
in the web app to accept it, never on the public site (/spaces). Super Admin's ENABLE_SIGNUP setting can't open it.
"""

# Module imports
from plane.authentication.email_codes import CODE_TTL_SECONDS, EmailCodes

codes = EmailCodes("signup_verification")


def signup_allowed(email, request=None):
    """Whether `email` may get an account by signing up: only with a pending invitation, and never on the public site.
    Every way an account can be made by its owner (password, emailed code, Google/GitHub/GitLab/Gitea) asks this."""
    from plane.db.models import WorkspaceMemberInvite

    if request is not None and request.path.startswith("/auth/spaces/"):
        return False
    return WorkspaceMemberInvite.objects.filter(email__iexact=email).exists()


def invitation_for(email, invitation_id, token):
    """
    The pending workspace invitation `token` belongs to, when it was sent to `email`. Following the link in the
    invitation email proves the address as much as an emailed sign-up code does, so it stands in for one.
    """
    from django.core.exceptions import ValidationError

    from plane.db.models import WorkspaceMemberInvite

    if not (email and invitation_id and token):
        return None
    try:
        return (
            WorkspaceMemberInvite.objects.filter(pk=invitation_id, email__iexact=email, responded_at__isnull=True)
            .filter(token__exact=token)
            .select_related("workspace")
            .first()
        )
    except (ValidationError, ValueError):  # not an invitation id at all
        return None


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
