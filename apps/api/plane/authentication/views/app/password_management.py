# Python imports
import os
from urllib.parse import urlencode, urljoin

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from zxcvbn import zxcvbn

# Django imports
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import HttpResponseRedirect
from django.utils.encoding import smart_bytes
from django.utils.http import urlsafe_base64_encode
from django.views import View

# Module imports
from plane.utils.activity_log import record_account_event
from plane.authentication import password_reset
from plane.bgtasks.forgot_password_task import password_reset_code, password_reset_done
from plane.db.models import Session
from plane.license.models import Instance
from plane.db.models import User
from plane.license.utils.instance_value import get_configuration_value
from plane.authentication.utils.host import base_host
from plane.authentication.rate_limit import AuthenticationThrottle


def generate_password_token(user):
    uidb64 = urlsafe_base64_encode(smart_bytes(user.id))
    token = PasswordResetTokenGenerator().make_token(user)

    return uidb64, token


GENERIC_SENT = "If an account uses this address, we've emailed it a 6-digit code. It works for 10 minutes."
WRONG_CODE = "That code is wrong or has expired. Check the latest email, or ask for a new code."


def _error(message, code, http_status=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({"error": message, "code": code, **extra}, status=http_status)


def _instance_ready():
    instance = Instance.objects.first()
    if instance is None or not instance.is_setup_done:
        return _error("The instance isn't set up yet.", "INSTANCE_NOT_CONFIGURED")
    (EMAIL_HOST,) = get_configuration_value([{"key": "EMAIL_HOST", "default": os.environ.get("EMAIL_HOST")}])
    if not EMAIL_HOST:
        return _error("Email isn't set up on this instance, so no code can be sent.", "SMTP_NOT_CONFIGURED")
    return None


def _clean_email(value):
    email = str(value or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return None
    return email


def request_reset_code(request):
    """
    Email a reset code if the address belongs to an active account. The answer, and the work done, are the same
    whether or not it does, so nobody can find out which addresses have accounts. Sending is limited per address.
    """
    problem = _instance_ready()
    if problem:
        return problem
    email = _clean_email(request.data.get("email"))
    if email is None:
        return _error("Enter a valid email address.", "INVALID_EMAIL")
    allowed, wait = password_reset.can_send(email)
    if not allowed:
        return _error(
            f"Please wait {wait} seconds before asking for another code.",
            "RATE_LIMIT_EXCEEDED",
            status.HTTP_429_TOO_MANY_REQUESTS,
            retry_after=wait,
        )
    password_reset.note_send(email)
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is not None and not user.is_bot:
        code = password_reset.issue_code(email)
        password_reset_code.delay(user.email, code, password_reset.CODE_TTL_SECONDS // 60)
        record_account_event(user, "password-reset-requested", request)
    else:
        password_reset.burn_dummy_code(email)
    return Response(
        {"message": GENERIC_SENT, "resend_after": password_reset.RESEND_COOLDOWN_SECONDS}, status=status.HTTP_200_OK
    )


class ForgotPasswordEndpoint(APIView):
    """Step 1 of a password reset: send a one-time code to the address."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        return request_reset_code(request)


class PasswordResetCodeVerifyEndpoint(APIView):
    """Step 2: check the code. A correct one is used up and exchanged for a reset token (valid 10 minutes, once)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        email = _clean_email(request.data.get("email"))
        code = "".join(character for character in str(request.data.get("code") or "") if character.isdigit())
        if email is None or len(code) != password_reset.CODE_DIGITS:
            return _error("Enter the 6-digit code from the email.", "INVALID_CODE")
        outcome, token = password_reset.verify_code(email, code)
        if outcome == "ok":
            return Response({"token": token}, status=status.HTTP_200_OK)
        if outcome == "locked":
            return _error(
                "Too many wrong codes. Ask for a new code and try again.",
                "CODE_LOCKED",
                status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if outcome == "expired":
            return _error("This code has expired or was already used. Ask for a new one.", "CODE_EXPIRED")
        return _error(WRONG_CODE, "INVALID_CODE")


class PasswordResetCompleteEndpoint(APIView):
    """
    Step 3: set the new password with the reset token from step 2. The password must meet the same strength rule as
    everywhere else. Every session of the account is signed out; two-factor sign-in, where it applies, still applies
    at the next sign-in.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        email = _clean_email(request.data.get("email"))
        token = str(request.data.get("token") or "")
        password = request.data.get("password") or ""
        confirm = request.data.get("confirm_password")
        if email is None or not password_reset.token_is_valid(email, token):
            return _error("This reset has expired. Start again and ask for a new code.", "RESET_EXPIRED")
        if not isinstance(password, str) or not password:
            return _error("Enter a new password.", "INVALID_PASSWORD")
        if confirm is not None and confirm != password:
            return _error("The two passwords don't match.", "PASSWORD_MISMATCH")
        if zxcvbn(password)["score"] < 3:
            return _error(
                "That password is too easy to guess. Use a longer one with a mix of words, numbers and symbols.",
                "PASSWORD_TOO_WEAK",
            )
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        # the token is used up only now that the new password is acceptable
        if user is None or not password_reset.use_token(email, token):
            return _error("This reset has expired. Start again and ask for a new code.", "RESET_EXPIRED")
        # Checked by zxcvbn above
        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        user.set_password(password)
        user.is_password_autoset = False
        user.save()
        # everyone signed in as this account is signed out
        Session.objects.filter(user_id=str(user.id)).delete()
        record_account_event(user, "password-reset", request)
        password_reset_done.delay(user.email)
        return Response(
            {"message": "Your password has been reset. Sign in with your new password."}, status=status.HTTP_200_OK
        )


class ResetPasswordEndpoint(View):
    """
    The old emailed-link reset. Passwords are now only reset with an emailed code, so a link (including one sent
    before this change) leads to the code flow instead of changing the password.
    """

    def post(self, request, uidb64, token):
        url = urljoin(
            base_host(request=request, is_app=True),
            "accounts/forgot-password?" + urlencode({"error_code": "RESET_LINK_RETIRED"}),
        )
        return HttpResponseRedirect(url)
