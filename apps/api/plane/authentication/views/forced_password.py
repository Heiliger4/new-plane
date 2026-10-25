# Third party imports
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

# Module imports
from plane.utils.activity_log import record_account_event
from plane.authentication.utils.login import user_login
from plane.authentication import two_factor
from plane.authentication.utils.redirection_path import get_redirection_path
from plane.db.models import User, UserAuditLog
from plane.utils.user_audit import get_password_policy_error, log_user_audit


class ForcedPasswordChangeThrottle(UserRateThrottle):
    rate = "5/minute"
    scope = "forced_password_change"


class CompleteForcedPasswordChangeEndpoint(APIView):
    """
    The only write a locked session can make: set a new password, clear the
    lock and promote the session to a normal one.
    """

    throttle_classes = [ForcedPasswordChangeThrottle]

    def post(self, request):
        user = User.objects.get(pk=request.user.id)

        if not user.is_password_change_required:
            return Response(
                {"error": "No password change is required for this account."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current_password = request.data.get("current_password")
        new_password = request.data.get("new_password")
        confirm_password = request.data.get("confirm_password")

        # Accounts that never had a known password (magic code / OAuth) can't
        # supply one; their authenticated session is the proof of identity.
        if not user.is_password_autoset and not user.check_password(current_password):
            return Response(
                {"error": "The current password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not new_password or new_password != confirm_password:
            return Response(
                {"error": "The new passwords do not match."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        policy_error = get_password_policy_error(new_password)
        if policy_error:
            return Response({"error": policy_error}, status=status.HTTP_400_BAD_REQUEST)

        if user.check_password(new_password):
            return Response(
                {"error": "The new password must be different from the temporary password."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Checked by get_password_policy_error above
        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        user.set_password(new_password)
        user.is_password_autoset = False
        user.is_password_change_required = False
        user.save()
        record_account_event(user, "password-changed", request)

        # Re-login rotates the session key (the password hash changed) and
        # clears the restricted window.
        user_login(request=request, user=user, is_app=True)

        log_user_audit(
            request=request,
            action=UserAuditLog.Action.FORCED_PASSWORD_CHANGED,
            target_user=user,
        )

        return Response(
            {
                "redirect_url": (
                    two_factor.confirm_path(get_redirection_path(user=user))
                    if two_factor.is_pending(request, user, get_redirection_path(user=user))
                    else f"/{get_redirection_path(user=user)}"
                )
            },
            status=status.HTTP_200_OK,
        )
