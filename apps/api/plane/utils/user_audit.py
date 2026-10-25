# Python imports
import ipaddress
import re

# Module imports
from plane.db.models import UserAuditLog
from plane.utils.exception_logger import log_exception
from plane.utils.ip_address import get_client_ip

# Mirrors getPasswordStrength in packages/utils/src/auth.ts so the API enforces
# exactly what the web strength indicator shows.
PASSWORD_MIN_LENGTH = 8
_PASSWORD_RULES = (
    (re.compile(r"[A-Z]"), "one uppercase letter"),
    (re.compile(r"[a-z]"), "one lowercase letter"),
    (re.compile(r"[0-9]"), "one number"),
    (re.compile(r"[!@#$%^&*()\-_+=\[\]{}|;:'\",.<>?/]"), "one special character"),
)


def get_password_policy_error(password):
    """Return a human readable reason the password fails the policy, or None."""
    if not password or len(password) < PASSWORD_MIN_LENGTH:
        return f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
    missing = [label for pattern, label in _PASSWORD_RULES if not pattern.search(password)]
    if missing:
        return f"Password must contain at least {', '.join(missing)}."
    return None


def _safe_ip(request):
    try:
        ip = (get_client_ip(request=request) or "").strip()
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def log_user_audit(request, action, target_user, workspace=None, metadata=None):
    """Write a UserAuditLog row; never let audit failures break the request."""
    try:
        actor = request.user if request.user.is_authenticated else None
        UserAuditLog.objects.create(
            actor=actor,
            target_user=target_user,
            workspace=workspace,
            action=action,
            ip_address=_safe_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            metadata=metadata or {},
        )
    except Exception as e:
        log_exception(e)
