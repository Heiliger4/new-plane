"""
Cross-site request forgery protection for the cookie-authenticated API.

The REST API doesn't use Django's CSRF tokens (BaseSessionAuthentication skips them). Instead, a request that
changes something and carries a session cookie must come from one of the app's own origins: browsers always say
where a cross-site POST/PUT/PATCH/DELETE comes from (the Origin header, or failing that the Referer), so a page on
another site can't act as a signed-in user. Requests without a session cookie (API keys, Postman, server-to-server)
aren't affected, and neither are reads. This works together with the SameSite=Lax session cookie.
"""

# Python imports
from urllib.parse import urlparse

# Django imports
from django.conf import settings
from django.http import JsonResponse

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _origin_of(url):
    parsed = urlparse(url or "")
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}".lower()
    return None


class OriginCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def _has_session_cookie(self, request):
        return bool(
            request.COOKIES.get(settings.SESSION_COOKIE_NAME)
            or request.COOKIES.get(getattr(settings, "ADMIN_SESSION_COOKIE_NAME", "admin-session-id"))
        )

    def _trusted(self, request, origin):
        trusted = {origin.lower().rstrip("/") for origin in getattr(settings, "CSRF_TRUSTED_ORIGINS", []) or []}
        # the API's own address (same-origin deployments behind one proxy)
        try:
            trusted.add(f"{request.scheme}://{request.get_host()}".lower())
        except Exception:
            pass
        return origin in trusted

    def __call__(self, request):
        if request.method in UNSAFE_METHODS and self._has_session_cookie(request):
            origin = request.headers.get("Origin")
            if origin is None:
                origin = _origin_of(request.headers.get("Referer"))
            else:
                origin = origin.lower().rstrip("/")
            # no Origin and no Referer: not a browser form or fetch from another site (those always carry one)
            if origin is not None and not self._trusted(request, origin):
                return JsonResponse(
                    {
                        "error": "This request came from another site and was refused.",
                        "code": "CSRF_ORIGIN_MISMATCH",
                    },
                    status=403,
                )
        return self.get_response(request)
