# Python imports
from urllib.parse import parse_qsl, urlparse

# Django imports
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpResponseRedirect, JsonResponse
from django.utils import timezone
from django.views import View

# Module imports
from plane.authentication.provider.credentials.email import EmailProvider
from plane.authentication.utils.login import user_login
from plane.license.models import Instance
from plane.authentication.utils.host import base_host
from plane.authentication.utils.redirection_path import get_redirection_path, sign_in_redirect_url
from plane.authentication.utils.user_auth_workflow import post_user_auth_workflow
from plane.authentication.utils.workspace_project_join import process_workspace_project_invitations
from plane.db.models import Profile, User
from plane.utils.activity_log import record_account_event
from plane.authentication.adapter.error import (
    AuthenticationException,
    AUTHENTICATION_ERROR_CODES,
)
from plane.utils.path_validator import get_safe_redirect_url
from plane.authentication import login_guard, signup_verification
from plane.authentication.rate_limit import authentication_throttle_allows


def _refused(request, next_path, error_message, payload=None):
    """Redirect back to the sign-in page with an error, the way every other failure here does."""
    exc = AuthenticationException(
        error_code=AUTHENTICATION_ERROR_CODES[error_message], error_message=error_message, payload=payload or {}
    )
    return HttpResponseRedirect(
        get_safe_redirect_url(
            base_url=base_host(request=request, is_app=True), next_path=next_path, params=exc.get_error_dict()
        )
    )


def _as_json(response):
    """
    The sign-in form posts with fetch and asks for JSON, so a wrong password shows on the form straight away instead
    of after a page load: the redirect this view answers with becomes {"redirect_url"} to go to, or the error it
    carries, with status 400. Without that header the browser is redirected, as before.
    """
    if not isinstance(response, HttpResponseRedirect):
        return response
    params = dict(parse_qsl(urlparse(response["Location"]).query))
    if "error_code" in params:
        return JsonResponse(params, status=400)
    return JsonResponse({"redirect_url": response["Location"]})


class SignInAuthEndpoint(View):
    def post(self, request):
        response = self.sign_in(request)
        if request.headers.get("Accept", "").startswith("application/json"):
            return _as_json(response)
        return response

    def sign_in(self, request):
        next_path = request.POST.get("next_path")
        # guessing passwords or creating accounts in bulk: limited per client address
        if not authentication_throttle_allows(request):
            return _refused(request, next_path, "RATE_LIMIT_EXCEEDED")
        # Check instance configuration
        instance = Instance.objects.first()
        if instance is None or not instance.is_setup_done:
            # Redirection params
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INSTANCE_NOT_CONFIGURED"],
                error_message="INSTANCE_NOT_CONFIGURED",
            )
            params = exc.get_error_dict()
            # Base URL join
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        # set the referer as session to redirect after login
        email = request.POST.get("email", False)
        password = request.POST.get("password", False)

        ## Raise exception if any of the above are missing
        if not email or not password:
            # Redirection params
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["REQUIRED_EMAIL_PASSWORD_SIGN_IN"],
                error_message="REQUIRED_EMAIL_PASSWORD_SIGN_IN",
                payload={"email": str(email)},
            )
            params = exc.get_error_dict()
            # Next path
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        # Validate email
        email = email.strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INVALID_EMAIL_SIGN_IN"],
                error_message="INVALID_EMAIL_SIGN_IN",
                payload={"email": str(email)},
            )
            params = exc.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        # too many wrong passwords for this address lately: locked for a while, whoever is trying
        if login_guard.is_locked(email):
            return _refused(request, next_path, "RATE_LIMIT_EXCEEDED", {"email": str(email)})

        # an address without an account fails exactly like a wrong password (see EmailProvider)
        existing_user = User.objects.filter(email=email).first()

        try:
            provider = EmailProvider(
                request=request,
                key=email,
                code=password,
                is_signup=False,
                callback=post_user_auth_workflow,
            )
            user = provider.authenticate()
            login_guard.reset(email)
            # Login the user and record his device info
            user_login(request=request, user=user, is_app=True)
            # Get the redirection path; a forced password change overrides next_path
            if user.is_password_change_required:
                path = "/force-password-change"
            elif next_path:
                path = next_path
            else:
                path = get_redirection_path(user=user)

            # Get the safe redirect URL
            url = sign_in_redirect_url(request, user, path)
            return HttpResponseRedirect(url)
        except AuthenticationException as e:
            login_guard.record_failure(email, request)
            # a wrong password on a real account is worth knowing about
            record_account_event(
                existing_user, "sign-in-failed", request, {"method": "password", "reason": e.error_message}
            )
            params = e.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)


class SignUpAuthEndpoint(View):
    def post(self, request):
        next_path = request.POST.get("next_path")
        # guessing passwords or creating accounts in bulk: limited per client address
        if not authentication_throttle_allows(request):
            return _refused(request, next_path, "RATE_LIMIT_EXCEEDED")
        # Check instance configuration
        instance = Instance.objects.first()
        if instance is None or not instance.is_setup_done:
            # Redirection params
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INSTANCE_NOT_CONFIGURED"],
                error_message="INSTANCE_NOT_CONFIGURED",
            )
            params = exc.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        email = request.POST.get("email", False)
        password = request.POST.get("password", False)
        ## Raise exception if any of the above are missing
        if not email or not password:
            # Redirection params
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["REQUIRED_EMAIL_PASSWORD_SIGN_UP"],
                error_message="REQUIRED_EMAIL_PASSWORD_SIGN_UP",
                payload={"email": str(email)},
            )
            params = exc.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)
        # Validate the email
        email = email.strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            # Redirection params
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["INVALID_EMAIL_SIGN_UP"],
                error_message="INVALID_EMAIL_SIGN_UP",
                payload={"email": str(email)},
            )
            params = exc.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        # the address must have been confirmed with an emailed code (POST /auth/sign-up/send-code/, verify-code/)
        verification_token = request.POST.get("verification_token", "")
        # or the invitation this address was sent: its link proves the address too
        invitation = signup_verification.invitation_for(
            email, request.POST.get("invitation_id", ""), request.POST.get("invitation_token", "")
        )
        if invitation is None and not signup_verification.codes.token_is_valid(email, verification_token):
            return _refused(request, next_path, "EMAIL_VERIFICATION_REQUIRED", {"email": str(email)})

        # Existing user (only reachable with a valid code, i.e. by whoever reads the address's email)
        existing_user = User.objects.filter(email=email).first()

        if existing_user:
            # Existing User
            exc = AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["USER_ALREADY_EXIST"],
                error_message="USER_ALREADY_EXIST",
                payload={"email": str(email)},
            )
            params = exc.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)

        try:
            provider = EmailProvider(
                request=request,
                key=email,
                code=password,
                is_signup=True,
                callback=post_user_auth_workflow,
            )
            user = provider.authenticate()
            if invitation is not None:
                # signing up from the invitation accepts it: the new account joins the workspace and starts there
                invitation.accepted = True
                invitation.responded_at = timezone.now()
                invitation.save(update_fields=["accepted", "responded_at"])
                process_workspace_project_invitations(user=user)
                Profile.objects.filter(user=user).update(last_workspace_id=invitation.workspace_id)
                next_path = f"/{invitation.workspace.slug}/"
            else:
                signup_verification.codes.use_token(email, verification_token)
            # Login the user and record his device info
            user_login(request=request, user=user, is_app=True)
            # Get the redirection path
            if next_path:
                path = next_path
            else:
                path = get_redirection_path(user=user)

            url = sign_in_redirect_url(request, user, path)
            return HttpResponseRedirect(url)
        except AuthenticationException as e:
            params = e.get_error_dict()
            url = get_safe_redirect_url(
                base_url=base_host(request=request, is_app=True),
                next_path=next_path,
                params=params,
            )
            return HttpResponseRedirect(url)
