"""
Browser security headers for API responses (Django's SecurityMiddleware covers nosniff, Referrer-Policy, HSTS and
COOP; XFrameOptionsMiddleware covers X-Frame-Options). The API returns data, not pages, so its responses may not
load anything, run anything or be framed. The web apps get their own policy from the proxy
(infrastructure/docker/proxy/Caddyfile).
"""

PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), microphone=(), payment=(), usb=()"
)
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# HTML the API serves itself (e.g. error pages) may load its own static files, but is never framed
HTML_CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        content_type = response.get("Content-Type", "")
        if "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = HTML_CSP if content_type.startswith("text/html") else API_CSP
        response.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        # nothing about the server software
        for header in ("Server", "X-Powered-By"):
            if header in response:
                del response[header]
        return response
