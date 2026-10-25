# Python imports
import time
from datetime import timedelta

# Django imports
from django.contrib.auth import login
from django.conf import settings
from django.utils import timezone

# Module imports
from plane.utils.host import base_host
from plane.utils.ip_address import get_client_ip
from plane.authentication.middleware.forced_password_change import RESTRICTED_SESSION_KEY


# set on Super Admin (instance admin) sessions: when they end, as a unix time
GOD_MODE_SESSION_KEY = "god_mode_expires_at"


def user_login(request, user, is_app=False, is_admin=False, is_space=False):
    login(request=request, user=user)

    # A session lasts a fixed time from sign-in (8 hours; Super Admin much less), however active it is: the expiry is a
    # point in time, so saving the session later doesn't push it back. The database row expires then too, so an
    # expired session is refused by the backend whatever the browser still holds.
    lifetime = settings.ADMIN_SESSION_COOKIE_AGE if is_admin else settings.SESSION_COOKIE_AGE
    expires_at = timezone.now() + timedelta(seconds=lifetime)
    request.session.set_expiry(expires_at)
    if is_admin:
        request.session[GOD_MODE_SESSION_KEY] = expires_at.timestamp()

    device_info = {
        "user_agent": request.META.get("HTTP_USER_AGENT", ""),
        "ip_address": get_client_ip(request=request),
        "domain": base_host(request=request, is_app=is_app, is_admin=is_admin, is_space=is_space),
    }
    request.session["device_info"] = device_info
    # every new sign-in has to be confirmed with the authenticator app again
    request.session.pop("two_factor_verified_at", None)
    # Start the restricted window afresh on every login of a locked account.
    if getattr(user, "is_password_change_required", False):
        request.session[RESTRICTED_SESSION_KEY] = time.time()
    else:
        request.session.pop(RESTRICTED_SESSION_KEY, None)
    request.session.save()
    if is_app or is_admin:
        from plane.utils.activity_log import record_account_event

        if is_admin:
            record_account_event(user, "god-mode-sign-in", request, {"ends_in": f"{lifetime // 60} minutes"})
        else:
            record_account_event(user, "sign-in", request, {"method": getattr(user, "last_login_medium", "")})
    return
