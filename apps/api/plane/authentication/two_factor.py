"""
Two-factor authentication for the web app. A signed-in session must be confirmed with a code from the person's
authenticator app when a workspace admin requires two-factor sign-in for that person; people who need one and don't
have it set it up on their next visit. Nobody else is asked for a code.
"""

# Python imports
import hashlib
import logging
import re
import hmac
import secrets
import time

# Django imports
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

# Module imports
from plane.license.utils.encryption import decrypt_data, encrypt_data
from plane.utils import totp

logger = logging.getLogger("plane")

SESSION_KEY = "two_factor_verified_at"
CODE = "TWO_FACTOR_REQUIRED"
ISSUER = "Eaglelion"
RECOVERY_CODE_COUNT = 8
# failed codes allowed per person in the window, then they wait
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 10 * 60


def is_required():
    """Whether two-factor authentication is in use on this instance at all."""
    return bool(getattr(settings, "TWO_FACTOR_REQUIRED", True))


def is_enrolled(user):
    from plane.db.models import UserTwoFactor

    return UserTwoFactor.objects.filter(user=user, confirmed_at__isnull=False).exists()


def workspaces_requiring(user):
    """Names of the person's workspaces whose admins require them to sign in with two-factor."""
    from plane.db.models import WorkspaceMember

    return list(
        WorkspaceMember.objects.filter(
            member=user, is_active=True, require_two_factor=True, workspace__deleted_at__isnull=True
        ).values_list("workspace__name", flat=True)
    )


def is_required_for(user):
    """
    Whether this person's sessions must be confirmed with a code: only when an admin of one of their workspaces
    requires it for them (Workspace Settings, Security), or the instance requires it for everyone. Having set up an
    authenticator alone doesn't make anyone enter codes; it stays ready for when it is required.
    """
    if not is_required():
        return False
    if getattr(settings, "TWO_FACTOR_REQUIRED_FOR_EVERYONE", False):
        return True
    return bool(workspaces_requiring(user))


def is_required_in(user, workspace_slug=None, workspace_id=None):
    """
    Whether this person needs a confirmed session to use one particular workspace: when its admins require it for
    them, or the instance requires it for everyone. Two-factor is per workspace: a workspace that doesn't require it
    can be used before the code is entered; one that does stays locked until then.
    """
    from plane.db.models import WorkspaceMember

    if not is_required():
        return False
    if getattr(settings, "TWO_FACTOR_REQUIRED_FOR_EVERYONE", False):
        return True
    lookup = {"workspace__slug": workspace_slug} if workspace_slug else {"workspace_id": workspace_id}
    return WorkspaceMember.objects.filter(
        member=user, is_active=True, require_two_factor=True, workspace__deleted_at__isnull=True, **lookup
    ).exists()


def workspace_slug_of_path(path):
    """The workspace a web app path ("acme", "/acme/projects/...") opens, or None (onboarding, invitations...)."""
    from plane.db.models import Workspace

    first = str(path or "").strip("/").split("/")[0].split("?")[0]
    if not first:
        return None
    return first if Workspace.objects.filter(slug=first).exists() else None


def is_pending(request, user, path=None):
    """
    Whether this signed-in session must be confirmed with a code before it opens `path` (where sign-in is sending
    it): only when that path is in a workspace that requires two-factor for this person.
    """
    # a forced password change comes first (see TwoFactorMiddleware)
    if getattr(user, "is_password_change_required", False):
        return False
    if not is_required() or is_session_verified(request):
        return False
    slug = workspace_slug_of_path(path)
    return bool(slug) and is_required_in(user, workspace_slug=slug)


def confirm_path(next_path=""):
    """The two-factor page, which returns to next_path (when it is a safe same-site path) once confirmed."""
    from urllib.parse import urlencode

    from plane.utils.path_validator import validate_next_path

    next_path = str(next_path or "")
    # the app's own destinations come without the leading slash ("acme", "onboarding")
    if re.fullmatch(r"[\w-]+", next_path):
        next_path = f"/{next_path}"
    path = validate_next_path(next_path)
    return "/two-factor" + (f"?{urlencode({'next_path': path})}" if path and path != "/" else "")


def is_session_verified(request):
    # set to the time of verification by mark_session_verified, removed by clear_session_verified
    return request.session.get(SESSION_KEY) is not None


def mark_session_verified(request):
    request.session[SESSION_KEY] = time.time()
    request.session.save()


def forget_session(request):
    request.session.pop(SESSION_KEY, None)


# recovery codes


def _hash_code(code):
    normalized = "".join(character for character in str(code).lower() if character.isalnum())
    return hmac.new(settings.SECRET_KEY.encode(), normalized.encode(), hashlib.sha256).hexdigest()


def new_recovery_codes():
    """(plain codes to show once, their hashes to store)"""
    codes = [
        f"{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(RECOVERY_CODE_COUNT)
    ]
    return codes, [_hash_code(code) for code in codes]


# the authenticator


def secret_of(two_factor):
    """The authenticator secret, or None when it can't be decrypted (then no code is accepted)."""
    secret = decrypt_data(two_factor.secret)
    if not secret:
        logger.error("Two-factor setup of user %s can't be read (wrong data key?); refusing codes", two_factor.user_id)
        return None
    return secret


def start_setup(user):
    """Create (or restart) an unconfirmed authenticator for the person; returns (secret, otpauth uri)."""
    from plane.db.models import UserTwoFactor

    secret = totp.new_secret()
    UserTwoFactor.objects.update_or_create(
        user=user,
        defaults={
            "secret": encrypt_data(secret),
            "confirmed_at": None,
            "last_used_step": None,
            "recovery_code_hashes": [],
        },
    )
    return secret, totp.provisioning_uri(secret, user.email, ISSUER)


def check_code(two_factor, code):
    """
    "app" or "recovery" (and records the code as used) when it is a current authenticator code or an unused
    recovery code; None otherwise.
    """
    step = totp.matching_step(secret_of(two_factor), code, after_step=two_factor.last_used_step)
    if step is not None:
        two_factor.last_used_step = step
        two_factor.save(update_fields=["last_used_step", "updated_at"])
        return "app"
    hashed = _hash_code(code)
    if two_factor.confirmed_at and hashed in (two_factor.recovery_code_hashes or []):
        two_factor.recovery_code_hashes = [item for item in two_factor.recovery_code_hashes if item != hashed]
        two_factor.save(update_fields=["recovery_code_hashes", "updated_at"])
        return "recovery"
    return None


def confirm(two_factor):
    """Turn the authenticator on; returns the recovery codes to show once."""
    codes, hashes = new_recovery_codes()
    two_factor.confirmed_at = timezone.now()
    two_factor.recovery_code_hashes = hashes
    two_factor.save(update_fields=["confirmed_at", "recovery_code_hashes", "updated_at"])
    return codes


# brute-force protection


def _failures_key(user):
    return f"two_factor:failures:{user.id}"


def is_locked(user):
    try:
        return (cache.get(_failures_key(user)) or 0) >= MAX_FAILURES
    except Exception:
        return False


def record_failure(user):
    key = _failures_key(user)
    try:
        if not cache.add(key, 1, FAILURE_WINDOW_SECONDS):
            cache.incr(key)
    except Exception:
        pass


def clear_failures(user):
    try:
        cache.delete(_failures_key(user))
    except Exception:
        pass
