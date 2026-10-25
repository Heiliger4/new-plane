# Python imports
from urllib.parse import urlencode

# Third party imports
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

# Django imports
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.http import HttpResponseRedirect
from django.utils.encoding import smart_bytes
from django.utils.http import urlsafe_base64_encode
from django.views import View

# Module imports
from plane.authentication.utils.host import base_host
from plane.authentication.rate_limit import AuthenticationThrottle
from plane.authentication.views.app.password_management import request_reset_code


def generate_password_token(user):
    uidb64 = urlsafe_base64_encode(smart_bytes(user.id))
    token = PasswordResetTokenGenerator().make_token(user)

    return uidb64, token


class ForgotPasswordSpaceEndpoint(APIView):
    """The same emailed-code reset as the web app (accounts are shared); the code is entered in the web app."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        return request_reset_code(request)


class ResetPasswordSpaceEndpoint(View):
    """Old emailed reset links no longer change the password; they lead to the code flow in the web app."""

    def post(self, request, uidb64, token):
        url = f"{base_host(request=request, is_app=True)}/accounts/forgot-password?{urlencode({'error_code': 'RESET_LINK_RETIRED'})}"  # noqa: E501
        return HttpResponseRedirect(url)
