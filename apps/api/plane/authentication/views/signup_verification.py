# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

# Module imports
from plane.authentication import signup_verification
from plane.authentication.email_codes import CODE_DIGITS, RESEND_COOLDOWN_SECONDS
from plane.authentication.rate_limit import AuthenticationThrottle
from plane.authentication.views.app.password_management import WRONG_CODE, _clean_email, _error, _instance_ready

GENERIC_SENT = (
    "We've emailed this address. If it can be used for a new account, the email has a 6-digit code that works for "
    "10 minutes."
)


class SignUpCodeSendEndpoint(APIView):
    """Step 1 of signing up with a password (web app and public spaces): email the address a code."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        problem = _instance_ready()
        if problem:
            return problem
        email = _clean_email(request.data.get("email"))
        if email is None:
            return _error("Enter a valid email address.", "INVALID_EMAIL")
        allowed, wait = signup_verification.codes.can_send(email)
        if not allowed:
            return _error(
                f"Please wait {wait} seconds before asking for another code.",
                "RATE_LIMIT_EXCEEDED",
                status.HTTP_429_TOO_MANY_REQUESTS,
                retry_after=wait,
            )
        signup_verification.send_code(email)
        return Response({"message": GENERIC_SENT, "resend_after": RESEND_COOLDOWN_SECONDS}, status=status.HTTP_200_OK)


class SignUpCodeVerifyEndpoint(APIView):
    """Step 2: a correct code is used up and exchanged for a sign-up token (valid 10 minutes, once)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        email = _clean_email(request.data.get("email"))
        code = "".join(character for character in str(request.data.get("code") or "") if character.isdigit())
        if email is None or len(code) != CODE_DIGITS:
            return _error("Enter the 6-digit code from the email.", "INVALID_CODE")
        outcome, token = signup_verification.codes.verify_code(email, code)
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
