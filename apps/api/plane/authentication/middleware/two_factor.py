# Python imports
import re

# Django imports
from django.http import JsonResponse

# Module imports
from plane.authentication import two_factor

# What a session may reach before it is confirmed with an authenticator code: the two-factor endpoints themselves,
# public instance config, and public (space) pages. /auth/ (sign-in, sign-out) is not under /api/ and stays open.
_ALLOWED_API_PREFIXES = ("/api/users/me/two-factor/", "/api/instances/", "/api/public/")

# Account-level routes an unconfirmed session may use while it works in workspaces that don't require two-factor:
# the person's own record and settings, and the list of their workspaces (names only). Everything else that isn't
# tied to one workspace (activity across workspaces, API tokens, linked accounts, changing the email address...)
# still needs the code, so nothing from a locked workspace can be reached through them.
_ACCOUNT_PATHS = {
    "/api/users/me/",
    "/api/users/me/profile/",
    "/api/users/me/settings/",
    "/api/users/me/onboard/",
    "/api/users/me/tour-completed/",
    "/api/users/me/notification-preferences/",
    "/api/users/me/telegram/",
    "/api/users/me/teamspaces/",
    "/api/users/me/instance-admin/",
    "/api/users/me/workspaces/",
    "/api/users/me/workspaces/invitations/",
    "/api/users/last-visited-workspace/",
    "/api/users/session/",
    "/api/workspaces/",
    "/api/workspace-slug-check/",
    "/api/timezones/",
    "/api/unsplash/",
}
# the person's own uploads (avatar, cover)
_ACCOUNT_PREFIXES = ("/api/assets/v2/user-assets/", "/api/users/file-assets/")

_WORKSPACE_PATH = re.compile(r"^/api/(?:users/me/)?workspaces/(?!file-assets/)([^/]+)/")
_WORKSPACE_FILE_PATH = re.compile(r"^/api/workspaces/file-assets/([0-9a-f-]{36})/")
_STATIC_ASSET_PATH = re.compile(r"^/api/assets/v2/static/([0-9a-f-]{36})/")
_PERSONAL_ASSET_TYPES = {"USER_AVATAR", "USER_COVER"}


def _locked(user, path):
    """
    For a session not yet confirmed with a code, whose person has at least one workspace requiring two-factor:
    whether this request has to wait for the code. Workspace routes follow that workspace's rule; a few account
    routes are open; anything else is held (closed by default).
    """
    match = _WORKSPACE_PATH.match(path)
    if match:
        return two_factor.is_required_in(user, workspace_slug=match.group(1))
    match = _WORKSPACE_FILE_PATH.match(path)
    if match:
        return two_factor.is_required_in(user, workspace_id=match.group(1))
    match = _STATIC_ASSET_PATH.match(path)
    if match:
        from plane.db.models import FileAsset

        asset = FileAsset.objects.filter(pk=match.group(1)).values("workspace_id", "entity_type").first()
        if asset is None:
            return True
        # profile pictures and covers belong to a person, not a workspace: shown everywhere, never locked
        if asset["workspace_id"] is None:
            return asset["entity_type"] not in _PERSONAL_ASSET_TYPES
        return two_factor.is_required_in(user, workspace_id=asset["workspace_id"])
    if path in _ACCOUNT_PATHS or path.startswith(_ACCOUNT_PREFIXES):
        return False
    return True


class TwoFactorMiddleware:
    """
    Two-factor authentication, per workspace: a signed-in web app session that hasn't been confirmed with a code from
    the person's authenticator app can't reach a workspace that requires two-factor for them (see
    two_factor.is_required_in), nor account-wide data, until it is confirmed; workspaces that don't require it work
    straight away. One confirmation unlocks everything for the session. This is checked on every request, so sessions
    that were open before a workspace started requiring it are held too. API keys (/api/v1/) are not sessions and
    aren't affected.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not two_factor.is_required():
            return self.get_response(request)
        user = getattr(request, "user", None)
        if not (user is not None and user.is_authenticated):
            return self.get_response(request)
        # a forced password change comes first; its own middleware handles that session
        if getattr(user, "is_password_change_required", False):
            return self.get_response(request)
        path = request.path
        if not path.startswith("/api/") or path.startswith(_ALLOWED_API_PREFIXES):
            return self.get_response(request)
        if two_factor.is_session_verified(request):
            return self.get_response(request)
        if not two_factor.is_required_for(user) or not _locked(user, path):
            return self.get_response(request)
        return JsonResponse(
            {"error": "Confirm it's you with your authenticator app first.", "code": two_factor.CODE},
            status=403,
        )
