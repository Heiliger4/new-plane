# Python imports
import time

# Django imports
from django.contrib.auth import logout
from django.http import JsonResponse

FORCED_PASSWORD_CHANGE_CODE = "FORCED_PASSWORD_CHANGE_REQUIRED"
# How long a locked session may sit on the password change screen before it is
# signed out and the user has to log in again.
RESTRICTED_SESSION_TTL_SECONDS = 15 * 60
RESTRICTED_SESSION_KEY = "forced_password_change_started_at"

# Requests a locked session may still make: reading the current user (so the
# web app can route to the change screen) and public instance config. Everything
# else under /api/ is refused. /auth/ endpoints (sign-out, the completion
# endpoint) are not under /api/ and stay reachable.
_ALLOWED_API_PATHS = {
    ("GET", "/api/users/me/"),
}
_ALLOWED_API_PREFIXES = ("/api/instances/",)


class ForcedPasswordChangeMiddleware:
    """
    Lock a session whose user must change their password. Eaglelion uses cookie
    sessions rather than JWTs, so the "restricted token" is this server-side
    check on the user flag; it also takes effect immediately for sessions that
    were already open when an admin forced the reset.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if not (user is not None and user.is_authenticated and user.is_password_change_required):
            return self.get_response(request)

        started_at = request.session.get(RESTRICTED_SESSION_KEY)
        if started_at is None:
            request.session[RESTRICTED_SESSION_KEY] = time.time()
        elif time.time() - started_at > RESTRICTED_SESSION_TTL_SECONDS:
            # Expired: drop the session. Non-API requests (e.g. a fresh sign-in
            # form post) carry on as anonymous; API calls get a 401 so the web
            # app sends the user back to the login screen.
            logout(request)
            if request.path.startswith("/api/"):
                return JsonResponse(
                    {"error": "Password change session expired. Please sign in again.", "code": "SESSION_EXPIRED"},
                    status=401,
                )
            return self.get_response(request)

        path = request.path
        if not path.startswith("/api/"):
            return self.get_response(request)
        if (request.method, path) in _ALLOWED_API_PATHS or path.startswith(_ALLOWED_API_PREFIXES):
            return self.get_response(request)

        return JsonResponse(
            {
                "error": "You must change your password before continuing.",
                "code": FORCED_PASSWORD_CHANGE_CODE,
            },
            status=403,
        )
