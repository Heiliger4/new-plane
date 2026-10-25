"""
Security alerts: events someone should look at soon (an account locked after repeated wrong passwords, a Super Admin
sign-in). Each one is
- logged as a structured WARNING on the "plane.security" logger, for log monitoring to alert on;
- emailed to the instance admins, at most once per event and account every DEDUP_SECONDS (an attack repeating the
  same event doesn't flood their inboxes; the log still has every occurrence).
"""

# Python imports
import hashlib
import logging

# Django imports
from django.core.cache import cache

EVENTS = {
    "account-locked": "Account locked after repeated wrong passwords",
    "god-mode-sign-in": "Super Admin sign-in",
}
DEDUP_SECONDS = 15 * 60

logger = logging.getLogger("plane.security")


def alert(event, request=None, account="", details=None):
    """Raise a security alert (one of EVENTS) about `account` (an email address). Never raises."""
    try:
        from plane.utils.ip_address import get_client_ip

        ip = (get_client_ip(request) or "") if request is not None else ""
        agent = request.META.get("HTTP_USER_AGENT", "")[:300] if request is not None else ""
        account = str(account or "").strip().lower()
        details = {key: value for key, value in (details or {}).items() if value not in (None, "")}
        logger.warning(
            EVENTS[event],
            extra={"security_event": event, "account": account, "ip": ip, "user_agent": agent, **details},
        )
        digest = hashlib.sha256(f"{event}:{account}".encode()).hexdigest()[:40]
        if cache.add(f"security_alert:{digest}", 1, DEDUP_SECONDS):
            from plane.bgtasks.security_alert_task import security_alert_email

            security_alert_email.delay(event, account, ip, agent, details)
    except Exception as error:  # alerts must never break the request that raised them
        logger.error("Security alert %s could not be raised: %s", event, error.__class__.__name__)
