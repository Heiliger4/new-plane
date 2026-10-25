_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
# signing in and out of Super Admin are recorded by those views themselves
_SKIPPED = ("/sign-in", "/sign-up", "/sign-out")


class GodModeAuditMiddleware:
    """
    Every change made in Super Admin (instance settings, admins, workspaces...) is recorded in the admin's workspace
    activity logs as a "god-mode-change", with the area that was changed.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if (
            request.method in _MUTATING
            and path.startswith("/api/instances/")
            and not any(part in path for part in _SKIPPED)
            and response.status_code < 400
        ):
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated:
                from plane.utils.activity_log import record_account_event

                area = [part for part in path.split("/") if part][2:3]
                record_account_event(
                    user,
                    "god-mode-change",
                    request,
                    {"area": (area[0] if area else "instance").replace("-", " "), "method": request.method},
                )
        return response
