from django.urls import path

from plane.app.views.user.response_encryption import ResponseEncryptionKeyEndpoint
from plane.app.views.user.telegram import UserTelegramEndpoint
from plane.app.views.user.teamspaces import UserTeamspacesEndpoint
from plane.app.views.telegram import TelegramWebhookEndpoint
from plane.app.views import (
    TwoFactorRecoveryCodesEndpoint,
    TwoFactorSetupEndpoint,
    TwoFactorStatusEndpoint,
    TwoFactorVerifyEndpoint,
    WorkspaceMemberTwoFactorResetEndpoint,
    AccountEndpoint,
    ProfileEndpoint,
    UpdateUserOnBoardedEndpoint,
    UpdateUserTourCompletedEndpoint,
    UserActivityEndpoint,
    UserActivityGraphEndpoint,
    ## User
    UserEndpoint,
    UserIssueCompletedGraphEndpoint,
    UserWorkspaceDashboardEndpoint,
    UserSessionEndpoint,
    ## End User
    ## Workspaces
    UserWorkSpacesEndpoint,
)

urlpatterns = [
    # keys for encrypted API responses (X-Encrypt-Response: true)
    # Telegram mention notifications: the person's own connection, and Telegram's webhook
    path("users/me/telegram/", UserTelegramEndpoint.as_view(), name="user-telegram"),
    path("users/me/teamspaces/", UserTeamspacesEndpoint.as_view(), name="user-teamspaces"),
    path("telegram/webhook/", TelegramWebhookEndpoint.as_view(), name="telegram-webhook"),
    path(
        "users/me/response-encryption-keys/",
        ResponseEncryptionKeyEndpoint.as_view(),
        name="response-encryption-keys",
    ),
    path(
        "users/me/response-encryption-keys/<str:key_id>/",
        ResponseEncryptionKeyEndpoint.as_view(),
        name="response-encryption-key",
    ),
    # two-factor authentication (authenticator app)
    path("users/me/two-factor/", TwoFactorStatusEndpoint.as_view(), name="two-factor-status"),
    path("users/me/two-factor/setup/", TwoFactorSetupEndpoint.as_view(), name="two-factor-setup"),
    path("users/me/two-factor/verify/", TwoFactorVerifyEndpoint.as_view(), name="two-factor-verify"),
    path(
        "users/me/two-factor/recovery-codes/",
        TwoFactorRecoveryCodesEndpoint.as_view(),
        name="two-factor-recovery-codes",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:member_id>/two-factor/",
        WorkspaceMemberTwoFactorResetEndpoint.as_view(),
        name="workspace-member-two-factor-reset",
    ),
    # User Profile
    path(
        "users/me/",
        UserEndpoint.as_view({"get": "retrieve", "patch": "partial_update", "delete": "deactivate"}),
        name="users",
    ),
    path("users/session/", UserSessionEndpoint.as_view(), name="user-session"),
    path(
        "users/me/settings/",
        UserEndpoint.as_view({"get": "retrieve_user_settings"}),
        name="users",
    ),
    path(
        "users/me/email/generate-code/",
        UserEndpoint.as_view({"post": "generate_email_verification_code"}),
        name="user-email-verify-code",
    ),
    path(
        "users/me/email/",
        UserEndpoint.as_view({"patch": "update_email"}),
        name="user-email-update",
    ),
    # Profile
    path("users/me/profile/", ProfileEndpoint.as_view(), name="accounts"),
    # End profile
    # Accounts
    path("users/me/accounts/", AccountEndpoint.as_view(), name="accounts"),
    path("users/me/accounts/<uuid:pk>/", AccountEndpoint.as_view(), name="accounts"),
    ## End Accounts
    path(
        "users/me/instance-admin/",
        UserEndpoint.as_view({"get": "retrieve_instance_admin"}),
        name="users",
    ),
    path("users/me/onboard/", UpdateUserOnBoardedEndpoint.as_view(), name="user-onboard"),
    path(
        "users/me/tour-completed/",
        UpdateUserTourCompletedEndpoint.as_view(),
        name="user-tour",
    ),
    path("users/me/activities/", UserActivityEndpoint.as_view(), name="user-activities"),
    # user workspaces
    path("users/me/workspaces/", UserWorkSpacesEndpoint.as_view(), name="user-workspace"),
    # User Graphs
    path(
        "users/me/workspaces/<str:slug>/activity-graph/",
        UserActivityGraphEndpoint.as_view(),
        name="user-activity-graph",
    ),
    path(
        "users/me/workspaces/<str:slug>/issues-completed-graph/",
        UserIssueCompletedGraphEndpoint.as_view(),
        name="completed-graph",
    ),
    path(
        "users/me/workspaces/<str:slug>/dashboard/",
        UserWorkspaceDashboardEndpoint.as_view(),
        name="user-workspace-dashboard",
    ),
    ## End User Graph
]
