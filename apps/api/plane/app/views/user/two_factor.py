# Django imports
from django.shortcuts import get_object_or_404

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.authentication import two_factor
from plane.db.models import UserTwoFactor, WorkspaceMember
from plane.utils import totp
from plane.utils.activity_log import record_account_event

from ..base import BaseAPIView


def enrolment(user):
    return UserTwoFactor.objects.filter(user=user).first()


class TwoFactorStatusEndpoint(BaseAPIView):
    """Where the signed-in person stands: whether they have an authenticator and whether this session is confirmed."""

    def get(self, request):
        record = enrolment(request.user)
        return Response(
            {
                "required": two_factor.is_required_for(request.user),
                # the workspaces that make it mandatory, to explain why it is being asked for
                "required_by": two_factor.workspaces_requiring(request.user),
                "enrolled": bool(record and record.confirmed_at),
                "verified": two_factor.is_session_verified(request),
                "email": request.user.email,
                "display_name": request.user.display_name,
                "recovery_codes_left": len(record.recovery_code_hashes or []) if record and record.confirmed_at else 0,
            },
            status=status.HTTP_200_OK,
        )


class TwoFactorSetupEndpoint(BaseAPIView):
    """Start setting up an authenticator app: a new secret to add to the app. Only before it is turned on."""

    def post(self, request):
        record = enrolment(request.user)
        if record and record.confirmed_at:
            return Response(
                {"error": "Two-factor authentication is already set up. Ask an admin to reset it."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        secret, uri = two_factor.start_setup(request.user)
        return Response({"secret": secret, "otpauth_url": uri, "issuer": two_factor.ISSUER}, status=status.HTTP_200_OK)


class TwoFactorVerifyEndpoint(BaseAPIView):
    """
    Confirm this session with a code from the authenticator app (or a recovery code). The first time, this also
    turns two-factor authentication on and returns the recovery codes, shown once.
    """

    def post(self, request):
        user = request.user
        if two_factor.is_locked(user):
            return Response(
                {"error": "Too many wrong codes. Wait 10 minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        record = enrolment(user)
        if record is None:
            return Response({"error": "Set up your authenticator app first."}, status=status.HTTP_400_BAD_REQUEST)
        code = str(request.data.get("code") or "").strip()
        kind = None
        if record.confirmed_at:
            kind = two_factor.check_code(record, code)
            ok = kind is not None
        else:
            # while setting up, only a code from the app counts (no recovery codes exist yet)
            step = totp.matching_step(two_factor.secret_of(record), code)
            ok = step is not None
            if ok:
                record.last_used_step = step
                record.save(update_fields=["last_used_step", "updated_at"])
        if not ok:
            two_factor.record_failure(user)
            record_account_event(user, "two-factor-failed", request)
            return Response(
                {"error": "That code didn't work. Check the 6-digit code in your app and try again."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        two_factor.clear_failures(user)
        is_setup = not record.confirmed_at
        recovery_codes = two_factor.confirm(record) if is_setup else None
        two_factor.mark_session_verified(request)
        if is_setup:
            record_account_event(user, "two-factor-setup", request)
        elif kind == "recovery":
            record_account_event(user, "recovery-code-used", request)
        else:
            record_account_event(user, "two-factor-confirmed", request)
        return Response({"verified": True, "recovery_codes": recovery_codes}, status=status.HTTP_200_OK)


class TwoFactorRecoveryCodesEndpoint(BaseAPIView):
    """New recovery codes (the old ones stop working). Only from a confirmed session."""

    def post(self, request):
        record = enrolment(request.user)
        if not (record and record.confirmed_at) or not two_factor.is_session_verified(request):
            return Response({"error": "Confirm it's you first."}, status=status.HTTP_403_FORBIDDEN)
        codes, hashes = two_factor.new_recovery_codes()
        record.recovery_code_hashes = hashes
        record.save(update_fields=["recovery_code_hashes", "updated_at"])
        return Response({"recovery_codes": codes}, status=status.HTTP_200_OK)


class WorkspaceMemberTwoFactorResetEndpoint(BaseAPIView):
    """
    A workspace admin resets a member's authenticator (a lost or new phone); they set it up again on their next
    visit.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, member_id):
        member = get_object_or_404(WorkspaceMember, workspace__slug=slug, member_id=member_id, is_active=True)
        UserTwoFactor.objects.filter(user_id=member.member_id).delete(soft=False)
        record_account_event(member.member, "two-factor-reset", request, {"reset_by": request.user.display_name})
        return Response(status=status.HTTP_204_NO_CONTENT)
