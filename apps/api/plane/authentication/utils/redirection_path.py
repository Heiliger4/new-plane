from plane.authentication import two_factor
from plane.db.models import Profile, Workspace, WorkspaceMemberInvite
from plane.utils.host import base_host
from plane.utils.suspension import suspended_workspace_names
from plane.utils.path_validator import validate_next_path


def sign_in_redirect_url(request, user, path):
    """
    Where the browser goes right after signing in to the web app. A session that still has to be confirmed with the
    authenticator app goes straight to the two-factor page (then on to path), instead of loading the app first only to
    be bounced there by its first refused request, which flashed pages by.
    """
    base_url = base_host(request=request, is_app=True)
    if two_factor.is_pending(request, user, path):
        return base_url.rstrip("/") + two_factor.confirm_path(path)
    # Straight to the destination (e.g. /<workspace>/, /onboarding), not to the root with ?next_path: the root page
    # would load first and then redirect, which flashed it by after every sign-in. get_redirection_path returns
    # paths without a leading slash, which validate_next_path refused, sending everyone to the bare root.
    path = str(path or "")
    destination = validate_next_path(path if path.startswith("/") else "/" + path)
    return base_url.rstrip("/") + (destination or "/")


def get_redirection_path(user):
    # Handle redirections
    profile, _ = Profile.objects.get_or_create(user=user)

    # Redirect to onboarding if the user is not onboarded yet
    if not profile.is_onboarded:
        return "onboarding"

    # Redirect to the last workspace if the user has last workspace
    if (
        profile.last_workspace_id
        and Workspace.objects.filter(
            pk=profile.last_workspace_id,
            workspace_member__member_id=user.id,
            workspace_member__is_active=True,
        ).exists()
    ):
        workspace = Workspace.objects.filter(
            pk=profile.last_workspace_id,
            workspace_member__member_id=user.id,
            workspace_member__is_active=True,
        ).first()
        return f"{workspace.slug}"

    fallback_workspace = (
        Workspace.objects.filter(workspace_member__member_id=user.id, workspace_member__is_active=True)
        .order_by("created_at")
        .first()
    )
    # Redirect to fallback workspace
    if fallback_workspace:
        return f"{fallback_workspace.slug}"

    # Redirect to invitations if the user has unaccepted invitations
    if WorkspaceMemberInvite.objects.filter(email=user.email).count():
        return "invitations"

    # Suspended from every workspace they were in: a page that says so
    if suspended_workspace_names(user):
        return "suspended"

    # Redirect the user to create workspace
    return "create-workspace"
