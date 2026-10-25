# Python imports
import uuid
import logging

# Django imports
from django.contrib.auth import logout
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_control
from django.views.decorators.vary import vary_on_cookie
from django.core.validators import validate_email

# Third party imports
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

# Module imports
from plane.utils.global_teams import sync_project_teamspaces
from plane.app.serializers import (
    AccountSerializer,
    IssueActivitySerializer,
    ProfileSerializer,
    UserMeSerializer,
    UserMeSettingsSerializer,
    UserSerializer,
)
from plane.app.views.base import BaseAPIView, BaseViewSet
from plane.db.models import (
    Account,
    IssueActivity,
    Profile,
    ProjectMember,
    User,
    WorkspaceMember,
    WorkspaceMemberInvite,
    Session,
    TelegramConnection,
)
from plane.utils import telegram
from plane.license.models import Instance, InstanceAdmin
from plane.utils.paginator import BasePaginator
from plane.utils.order_queryset import ACTIVITY_ORDER_BY_ALLOWLIST, sanitize_order_by
from plane.authentication.utils.host import user_ip
from plane.bgtasks.user_deactivation_email_task import user_deactivation_email
from plane.utils.host import base_host
from plane.bgtasks.user_email_update_task import send_email_update_magic_code, send_email_update_confirmation
from plane.bgtasks.signup_verification_task import signup_verification_email
from plane.authentication.email_codes import EmailCodes
from plane.authentication.rate_limit import EmailVerificationThrottle


logger = logging.getLogger("plane")


email_change_codes = EmailCodes("email_change")


class UserEndpoint(BaseViewSet):
    serializer_class = UserSerializer
    model = User
    use_read_replica = True

    def get_object(self):
        return self.request.user

    def get_throttles(self):
        """
        Apply rate limiting to specific endpoints.
        """
        if self.action == "generate_email_verification_code":
            return [EmailVerificationThrottle()]
        return super().get_throttles()

    @method_decorator(cache_control(private=True, max_age=12))
    @method_decorator(vary_on_cookie)
    def retrieve(self, request):
        serialized_data = UserMeSerializer(request.user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    @method_decorator(cache_control(private=True, max_age=12))
    @method_decorator(vary_on_cookie)
    def retrieve_user_settings(self, request):
        serialized_data = UserMeSettingsSerializer(request.user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    def retrieve_instance_admin(self, request):
        instance = Instance.objects.first()
        is_admin = InstanceAdmin.objects.filter(instance=instance, user=request.user).exists()
        return Response({"is_instance_admin": is_admin}, status=status.HTTP_200_OK)

    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    def _validate_new_email(self, user, new_email):
        """
        Validate the new email address.

        Args:
            user: The User instance
            new_email: The new email address to validate

        Returns:
            Response object with error if validation fails, None if validation passes
        """
        if not new_email:
            return Response(
                {"error": "Email is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate email format
        try:
            validate_email(new_email)
        except Exception:
            return Response(
                {"error": "Invalid email format"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if email is the same as current email
        if new_email == user.email:
            return Response(
                {"error": "New email must be different from current email"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return None

    def generate_email_verification_code(self, request):
        """
        Generate and send a magic code to the new email address for verification.
        Rate limited to 3 requests per hour per user (enforced by EmailVerificationThrottle).
        Additional per-email cooldown of 60 seconds prevents rapid repeated requests.
        """
        user = self.get_object()
        new_email = request.data.get("email", "").strip().lower()

        # Validate the new email
        validation_error = self._validate_new_email(user, new_email)
        if validation_error:
            return validation_error

        # The same answer whether or not the address already has an account (signed-in people can't use this to find
        # out who has one): a free address gets a code, a taken one gets a notice and a code that is never sent.
        key = f"{user.id}:{new_email}"
        if User.objects.filter(email=new_email).exclude(id=user.id).exists():
            email_change_codes.burn_dummy_code(key)
            signup_verification_email.delay(new_email, "email_change_taken")
        else:
            code = email_change_codes.issue_code(key)
            send_email_update_magic_code.delay(new_email, code)
        return Response({"message": "Verification code sent to email"}, status=status.HTTP_200_OK)

    def update_email(self, request):
        """
        Verify the magic code and update the user's email address.
        This endpoint verifies the code and updates the existing user record
        without creating a new user, ensuring the user ID remains unchanged.
        """
        user = self.get_object()
        new_email = request.data.get("email", "").strip().lower()
        code = request.data.get("code", "").strip()

        # Validate the new email
        validation_error = self._validate_new_email(user, new_email)
        if validation_error:
            return validation_error

        if not code:
            return Response(
                {"error": "Verification code is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Verify the code: wrong ones count, and after MAX_ATTEMPTS the code is void (no guessing someone else's code)
        outcome, _token = email_change_codes.verify_code(f"{user.id}:{new_email}", code)
        if outcome == "locked":
            return Response(
                {"error": "Too many wrong codes. Ask for a new code and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if outcome != "ok":
            return Response(
                {"error": "Verification code has expired or is invalid"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Final check: ensure email is still available (might have been taken between code generation and update)
        if User.objects.filter(email=new_email).exclude(id=user.id).exists():
            return Response(
                {"error": "An account with this email already exists"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        old_email = user.email
        # Update the email - this updates the existing user record without creating a new user
        user.email = new_email
        # Reset email verification status when email is changed
        user.is_email_verified = False
        user.save()

        # Logout the user
        logout(request)

        # Send confirmation email to the new email address
        send_email_update_confirmation.delay(new_email)
        # send the email to the old email address
        send_email_update_confirmation.delay(old_email)

        # Return updated user data
        serialized_data = UserMeSerializer(user).data
        return Response(serialized_data, status=status.HTTP_200_OK)

    def deactivate(self, request):
        # Check all workspace user is active
        user = self.get_object()

        # Instance admin check
        if InstanceAdmin.objects.filter(user=user).exists():
            return Response(
                {"error": "You cannot deactivate your account since you are an instance admin"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Members and guests can't remove themselves: their workspace admin decides (Settings > Members)
        if WorkspaceMember.objects.filter(member=request.user, is_active=True, role__lt=20).exists():
            return Response(
                {
                    "error": "Only workspace admins can deactivate their account. "
                    "Ask your workspace admin to remove you."
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # An admin may leave only where someone else stays admin (or nobody else is left)
        def leaves_without_admin(memberships, model, scope):
            for membership in memberships:
                if membership.role != 20:
                    continue
                others = model.objects.filter(is_active=True, **{scope: getattr(membership, scope)}).exclude(
                    member=request.user
                )
                if others.exists() and not others.filter(role=20).exists():
                    return True
            return False

        projects_to_deactivate = list(ProjectMember.objects.filter(member=request.user, is_active=True))
        if leaves_without_admin(projects_to_deactivate, ProjectMember, "project_id"):
            return Response(
                {"error": "You cannot deactivate account as you are the only admin in some projects."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        workspaces_to_deactivate = list(WorkspaceMember.objects.filter(member=request.user, is_active=True))
        if leaves_without_admin(workspaces_to_deactivate, WorkspaceMember, "workspace_id"):
            return Response(
                {"error": "You cannot deactivate account as you are the only admin in some workspaces."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for membership in projects_to_deactivate + workspaces_to_deactivate:
            membership.is_active = False

        ProjectMember.objects.bulk_update(projects_to_deactivate, ["is_active"], batch_size=100)
        # they leave every project teamspace too
        sync_project_teamspaces({membership.project_id for membership in projects_to_deactivate}, request.user)

        WorkspaceMember.objects.bulk_update(workspaces_to_deactivate, ["is_active"], batch_size=100)

        # Delete all workspace invites
        WorkspaceMemberInvite.objects.filter(email=user.email).delete()

        # Delete all sessions
        Session.objects.filter(user_id=request.user.id).delete()

        # Profile updates
        profile = Profile.objects.get(user=user)

        # Reset onboarding
        profile.last_workspace_id = None
        profile.is_tour_completed = False
        profile.is_onboarded = False
        profile.onboarding_step = {
            "workspace_join": False,
            "profile_complete": False,
            "workspace_create": False,
            "workspace_invite": False,
        }
        profile.save()

        # Reset password
        user.is_password_autoset = True
        # A random throwaway password for a deactivated account
        # nosemgrep: python.django.security.audit.unvalidated-password.unvalidated-password
        user.set_password(uuid.uuid4().hex)

        # Deactivate the user
        user.is_active = False
        user.last_logout_ip = user_ip(request=request)
        user.last_logout_time = timezone.now()
        user.save()

        # a deactivated account gets nothing in Telegram any more
        telegram.disconnect(user.id, TelegramConnection.Reason.ACCOUNT_DEACTIVATED, by=user, request=request)

        # Send an email to the user
        user_deactivation_email.delay(base_host(request=request, is_app=True), user.id)

        # Logout the user
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserSessionEndpoint(BaseAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        if request.user.is_authenticated:
            user = User.objects.get(pk=request.user.id)
            serializer = UserMeSerializer(user)
            data = {"is_authenticated": True}
            data["user"] = serializer.data
            return Response(data, status=status.HTTP_200_OK)
        else:
            return Response({"is_authenticated": False}, status=status.HTTP_200_OK)


class UpdateUserOnBoardedEndpoint(BaseAPIView):
    def patch(self, request):
        profile = Profile.objects.get(user_id=request.user.id)
        profile.is_onboarded = request.data.get("is_onboarded", False)
        profile.save()
        return Response({"message": "Updated successfully"}, status=status.HTTP_200_OK)


class UpdateUserTourCompletedEndpoint(BaseAPIView):
    def patch(self, request):
        profile = Profile.objects.get(user_id=request.user.id)
        profile.is_tour_completed = request.data.get("is_tour_completed", False)
        profile.save()
        return Response({"message": "Updated successfully"}, status=status.HTTP_200_OK)


class UserActivityEndpoint(BaseAPIView, BasePaginator):
    def get(self, request):
        queryset = IssueActivity.objects.filter(actor=request.user).select_related(
            "actor", "workspace", "issue", "project"
        )

        return self.paginate(
            order_by=sanitize_order_by(
                request.GET.get("order_by", "-created_at"),
                ACTIVITY_ORDER_BY_ALLOWLIST,
                "-created_at",
            ),
            request=request,
            queryset=queryset,
            on_results=lambda issue_activities: IssueActivitySerializer(issue_activities, many=True).data,
        )


class AccountEndpoint(BaseAPIView):
    def get(self, request, pk=None):
        if pk:
            account = Account.objects.get(pk=pk, user=request.user)
            serializer = AccountSerializer(account)
            return Response(serializer.data, status=status.HTTP_200_OK)

        account = Account.objects.filter(user=request.user)
        serializer = AccountSerializer(account, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        account = Account.objects.get(pk=pk, user=request.user)
        account.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfileEndpoint(BaseAPIView):
    @method_decorator(cache_control(private=True, max_age=12))
    @method_decorator(vary_on_cookie)
    def get(self, request):
        profile = Profile.objects.get(user=request.user)
        serializer = ProfileSerializer(profile)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        profile = Profile.objects.get(user=request.user)
        serializer = ProfileSerializer(profile, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
