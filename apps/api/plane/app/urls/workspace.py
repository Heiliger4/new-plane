from django.urls import path

from plane.app.views.workspace.notification_settings import WorkspaceNotificationSettingsEndpoint
from plane.app.views.workspace.deadline import (
    ApprovalsSummaryEndpoint,
    DeadlineChangeDecideEndpoint,
    DeadlineChangeListEndpoint,
    DeadlineMetricsEndpoint,
    DeadlineSettingEndpoint,
    DelayCaseDecideEndpoint,
    DelayCaseDetailEndpoint,
    DelayCaseExportEndpoint,
    DelayCaseListEndpoint,
    DelayCaseSubmitEndpoint,
    WorkItemDeadlineEndpoint,
    WorkItemDeadlineRequestEndpoint,
)


from plane.app.views.workspace.member_avatar import (
    WorkspaceMemberAvatarEndpoint,
    WorkspaceMemberAvatarUploadEndpoint,
)
from plane.app.views.workspace.telegram import (
    WorkspaceMemberTelegramDisconnectEndpoint,
    WorkspaceMemberTelegramEndpoint,
)
from plane.app.views import (
    MyFeaturePermissionsEndpoint,
    AssistantRuleDetailEndpoint,
    WorkspaceActivityLogEndpoint,
    DirectMessageEndpoint,
    DirectMessageDetailEndpoint,
    DirectMessageListEndpoint,
    WorkspaceActivityLogExportEndpoint,
    WorkspaceAnnouncementEndpoint,
    WorkspaceAnnouncementImageEndpoint,
    WorkspaceAnnouncementReadEndpoint,
    WorkspaceSecurityEndpoint,
    AssistantRulesEndpoint,
    CEOAssistantConversationDetailEndpoint,
    CEOAssistantConversationsEndpoint,
    CEOAssistantAskStreamEndpoint,
    CEOAssistantEndpoint,
    CEOAssistantSpeakEndpoint,
    CEOAssistantStopEndpoint,
    CEOAssistantTranscribeEndpoint,
    DashboardOverviewEndpoint,
    DashboardProjectsEndpoint,
    DashboardProjectItemsEndpoint,
    DashboardSprintEndpoint,
    DashboardModuleEndpoint,
    DashboardTeamspacesEndpoint,
    DashboardTeamspaceWorkloadEndpoint,
    DashboardMemberSprintItemsEndpoint,
    DashboardPeopleEndpoint,
    DashboardPersonItemsEndpoint,
    DashboardOnHoldEndpoint,
    DashboardOverdueEndpoint,
    WorkspaceRoleEndpoint,
    WorkspaceMemberRoleEndpoint,
    UserWorkspaceInvitationsViewSet,
    WorkSpaceViewSet,
    WorkspaceJoinEndpoint,
    WorkSpaceMemberViewSet,
    WorkspaceMemberDirectCreateEndpoint,
    WorkspaceMemberForcePasswordResetEndpoint,
    WorkspaceMemberDetailsEndpoint,
    WorkspaceMemberPasswordResetEndpoint,
    WorkspaceMemberReactivateEndpoint,
    WorkspaceInvitationsViewset,
    WorkspaceMemberUserEndpoint,
    WorkspaceMemberUserViewsEndpoint,
    WorkSpaceAvailabilityCheckEndpoint,
    UserLastProjectWithWorkspaceEndpoint,
    WorkspaceThemeViewSet,
    WorkspaceUserProfileStatsEndpoint,
    WorkspaceUserActivityEndpoint,
    WorkspaceUserProfileEndpoint,
    WorkspaceUserProfileIssuesEndpoint,
    WorkspaceLabelsEndpoint,
    WorkspaceProjectMemberEndpoint,
    WorkspaceUserPropertiesEndpoint,
    WorkspaceStatesEndpoint,
    WorkspaceEstimatesEndpoint,
    ExportWorkspaceUserActivityEndpoint,
    WorkspaceModulesEndpoint,
    WorkspaceCyclesEndpoint,
    WorkspaceFavoriteEndpoint,
    WorkspaceFavoriteGroupEndpoint,
    WorkspaceDraftIssueViewSet,
    QuickLinkViewSet,
    UserRecentVisitViewSet,
    WorkspaceHomePreferenceViewSet,
    WorkspaceStickyViewSet,
    WorkspaceUserPreferenceViewSet,
)


urlpatterns = [
    path(
        "workspace-slug-check/",
        WorkSpaceAvailabilityCheckEndpoint.as_view(),
        name="workspace-availability",
    ),
    path(
        "workspaces/",
        WorkSpaceViewSet.as_view({"get": "list", "post": "create"}),
        name="workspace",
    ),
    path(
        "workspaces/<str:slug>/",
        WorkSpaceViewSet.as_view(
            {
                "get": "retrieve",
                "put": "update",
                "patch": "partial_update",
                "delete": "destroy",
            }
        ),
        name="workspace",
    ),
    path(
        "workspaces/<str:slug>/invitations/",
        WorkspaceInvitationsViewset.as_view({"get": "list", "post": "create"}),
        name="workspace-invitations",
    ),
    path(
        "workspaces/<str:slug>/invitations/<uuid:pk>/",
        WorkspaceInvitationsViewset.as_view({"delete": "destroy", "get": "retrieve", "patch": "partial_update"}),
        name="workspace-invitations",
    ),
    # user workspace invitations
    path(
        "users/me/workspaces/invitations/",
        UserWorkspaceInvitationsViewSet.as_view({"get": "list", "post": "create"}),
        name="user-workspace-invitations",
    ),
    path(
        "workspaces/<str:slug>/invitations/<uuid:pk>/join/",
        WorkspaceJoinEndpoint.as_view(),
        name="workspace-join",
    ),
    # user join workspace
    path(
        "workspaces/<str:slug>/members/",
        WorkSpaceMemberViewSet.as_view({"get": "list"}),
        name="workspace-member",
    ),
    path(
        "workspaces/<str:slug>/project-members/",
        WorkspaceProjectMemberEndpoint.as_view(),
        name="workspace-member-roles",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/",
        WorkSpaceMemberViewSet.as_view({"patch": "partial_update", "delete": "destroy", "get": "retrieve"}),
        name="workspace-member",
    ),
    path(
        "workspaces/<str:slug>/members/create-user/",
        WorkspaceMemberDirectCreateEndpoint.as_view(),
        name="workspace-member-create-user",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/force-password-reset/",
        WorkspaceMemberForcePasswordResetEndpoint.as_view(),
        name="workspace-member-force-password-reset",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/reset-password/",
        WorkspaceMemberPasswordResetEndpoint.as_view(),
        name="workspace-member-reset-password",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/details/",
        WorkspaceMemberDetailsEndpoint.as_view(),
        name="workspace-member-details",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/avatar/",
        WorkspaceMemberAvatarEndpoint.as_view(),
        name="workspace-member-avatar",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/avatar/<uuid:asset_id>/",
        WorkspaceMemberAvatarUploadEndpoint.as_view(),
        name="workspace-member-avatar-upload",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/reactivate/",
        WorkspaceMemberReactivateEndpoint.as_view(),
        name="workspace-member-reactivate",
    ),
    path(
        "workspaces/<str:slug>/members/telegram/",
        WorkspaceMemberTelegramEndpoint.as_view(),
        name="workspace-member-telegram",
    ),
    path(
        "workspaces/<str:slug>/members/<uuid:pk>/telegram/disconnect/",
        WorkspaceMemberTelegramDisconnectEndpoint.as_view(),
        name="workspace-member-telegram-disconnect",
    ),
    path(
        "workspaces/<str:slug>/direct-messages/",
        DirectMessageListEndpoint.as_view(),
        name="workspace-direct-message-list",
    ),
    path(
        "workspaces/<str:slug>/direct-messages/<uuid:user_id>/",
        DirectMessageEndpoint.as_view(),
        name="workspace-direct-messages",
    ),
    path(
        "workspaces/<str:slug>/direct-messages/<uuid:user_id>/<uuid:message_id>/",
        DirectMessageDetailEndpoint.as_view(),
        name="workspace-direct-message-detail",
    ),
    path(
        "workspaces/<str:slug>/activity-log/",
        WorkspaceActivityLogEndpoint.as_view(),
        name="workspace-activity-log",
    ),
    path(
        "workspaces/<str:slug>/activity-log/export/",
        WorkspaceActivityLogExportEndpoint.as_view(),
        name="workspace-activity-log-export",
    ),
    path(
        "workspaces/<str:slug>/announcement/",
        WorkspaceAnnouncementEndpoint.as_view(),
        name="workspace-announcement",
    ),
    path(
        "workspaces/<str:slug>/announcement/image/",
        WorkspaceAnnouncementImageEndpoint.as_view(),
        name="workspace-announcement-image",
    ),
    path(
        "workspaces/<str:slug>/announcement/read/",
        WorkspaceAnnouncementReadEndpoint.as_view(),
        name="workspace-announcement-read",
    ),
    path(
        "workspaces/<str:slug>/announcement/image/<uuid:asset_id>/",
        WorkspaceAnnouncementImageEndpoint.as_view(),
        name="workspace-announcement-image-detail",
    ),
    path(
        "workspaces/<str:slug>/notification-settings/",
        WorkspaceNotificationSettingsEndpoint.as_view(),
        name="workspace-notification-settings",
    ),
    # missed deadlines and their approvals
    path("workspaces/<str:slug>/deadline-settings/", DeadlineSettingEndpoint.as_view(), name="deadline-settings"),
    path("workspaces/<str:slug>/approvals/summary/", ApprovalsSummaryEndpoint.as_view(), name="approvals-summary"),
    path("workspaces/<str:slug>/delay-cases/", DelayCaseListEndpoint.as_view(), name="delay-cases"),
    path("workspaces/<str:slug>/delay-cases/export/", DelayCaseExportEndpoint.as_view(), name="delay-cases-export"),
    path("workspaces/<str:slug>/delay-cases/<uuid:case_id>/", DelayCaseDetailEndpoint.as_view(), name="delay-case"),
    path(
        "workspaces/<str:slug>/delay-cases/<uuid:case_id>/submit/",
        DelayCaseSubmitEndpoint.as_view(),
        name="delay-case-submit",
    ),
    path(
        "workspaces/<str:slug>/delay-cases/<uuid:case_id>/decide/",
        DelayCaseDecideEndpoint.as_view(),
        name="delay-case-decide",
    ),
    path("workspaces/<str:slug>/deadline-changes/", DeadlineChangeListEndpoint.as_view(), name="deadline-changes"),
    path(
        "workspaces/<str:slug>/deadline-changes/<uuid:change_id>/decide/",
        DeadlineChangeDecideEndpoint.as_view(),
        name="deadline-change-decide",
    ),
    path("workspaces/<str:slug>/deadline-metrics/", DeadlineMetricsEndpoint.as_view(), name="deadline-metrics"),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/deadline/",
        WorkItemDeadlineEndpoint.as_view(),
        name="work-item-deadline",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/deadline/request/",
        WorkItemDeadlineRequestEndpoint.as_view(),
        name="work-item-deadline-request",
    ),
    path(
        "workspaces/<str:slug>/security/",
        WorkspaceSecurityEndpoint.as_view(),
        name="workspace-security",
    ),
    path("workspaces/<str:slug>/assistant/ask/", CEOAssistantEndpoint.as_view(), name="ceo-assistant-ask"),
    path(
        "workspaces/<str:slug>/assistant/ask/stream/",
        CEOAssistantAskStreamEndpoint.as_view(),
        name="ceo-assistant-ask-stream",
    ),
    path("workspaces/<str:slug>/assistant/stop/", CEOAssistantStopEndpoint.as_view(), name="ceo-assistant-stop"),
    path("workspaces/<str:slug>/assistant/speak/", CEOAssistantSpeakEndpoint.as_view(), name="ceo-assistant-speak"),
    path(
        "workspaces/<str:slug>/assistant/transcribe/",
        CEOAssistantTranscribeEndpoint.as_view(),
        name="ceo-assistant-transcribe",
    ),
    path(
        "workspaces/<str:slug>/assistant/conversations/",
        CEOAssistantConversationsEndpoint.as_view(),
        name="ceo-assistant-conversations",
    ),
    path(
        "workspaces/<str:slug>/assistant/conversations/<uuid:conversation_id>/",
        CEOAssistantConversationDetailEndpoint.as_view(),
        name="ceo-assistant-conversation",
    ),
    path("workspaces/<str:slug>/assistant/rules/", AssistantRulesEndpoint.as_view(), name="assistant-rules"),
    path(
        "workspaces/<str:slug>/assistant/rules/<uuid:rule_id>/",
        AssistantRuleDetailEndpoint.as_view(),
        name="assistant-rule",
    ),
    path(
        "workspaces/<str:slug>/permissions/me/",
        MyFeaturePermissionsEndpoint.as_view(),
        name="workspace-my-feature-permissions",
    ),
    path("workspaces/<str:slug>/dashboard/overview/", DashboardOverviewEndpoint.as_view(), name="dashboard-overview"),
    path("workspaces/<str:slug>/dashboard/projects/", DashboardProjectsEndpoint.as_view(), name="dashboard-projects"),
    path(
        "workspaces/<str:slug>/dashboard/projects/<uuid:project_id>/",
        DashboardProjectsEndpoint.as_view(),
        name="dashboard-project",
    ),
    path(
        "workspaces/<str:slug>/dashboard/projects/<uuid:project_id>/items/",
        DashboardProjectItemsEndpoint.as_view(),
        name="dashboard-project-items",
    ),
    path(
        "workspaces/<str:slug>/dashboard/projects/<uuid:project_id>/sprints/<uuid:cycle_id>/",
        DashboardSprintEndpoint.as_view(),
        name="dashboard-project-sprint",
    ),
    path(
        "workspaces/<str:slug>/dashboard/projects/<uuid:project_id>/modules/<uuid:module_id>/",
        DashboardModuleEndpoint.as_view(),
        name="dashboard-project-module",
    ),
    path("workspaces/<str:slug>/dashboard/people/", DashboardPeopleEndpoint.as_view(), name="dashboard-people"),
    path(
        "workspaces/<str:slug>/dashboard/people/<uuid:member_id>/items/",
        DashboardPersonItemsEndpoint.as_view(),
        name="dashboard-person-items",
    ),
    path("workspaces/<str:slug>/dashboard/overdue/", DashboardOverdueEndpoint.as_view(), name="dashboard-overdue"),
    path("workspaces/<str:slug>/dashboard/on-hold/", DashboardOnHoldEndpoint.as_view(), name="dashboard-on-hold"),
    path(
        "workspaces/<str:slug>/dashboard/teamspaces/",
        DashboardTeamspacesEndpoint.as_view(),
        name="dashboard-teamspaces",
    ),
    path(
        "workspaces/<str:slug>/dashboard/teamspaces/<uuid:team_id>/",
        DashboardTeamspacesEndpoint.as_view(),
        name="dashboard-teamspace",
    ),
    path(
        "workspaces/<str:slug>/dashboard/teamspaces/<uuid:team_id>/sprints/<uuid:cycle_id>/workload/",
        DashboardTeamspaceWorkloadEndpoint.as_view(),
        name="dashboard-teamspace-workload",
    ),
    path(
        "workspaces/<str:slug>/dashboard/teamspaces/<uuid:team_id>/sprints/<uuid:cycle_id>/workload/<uuid:member_id>/items/",
        DashboardMemberSprintItemsEndpoint.as_view(),
        name="dashboard-teamspace-member-items",
    ),
    path("workspaces/<str:slug>/roles/", WorkspaceRoleEndpoint.as_view(), name="workspace-roles"),
    path("workspaces/<str:slug>/roles/<uuid:role_id>/", WorkspaceRoleEndpoint.as_view(), name="workspace-role"),
    path(
        "workspaces/<str:slug>/roles/members/<uuid:member_id>/",
        WorkspaceMemberRoleEndpoint.as_view(),
        name="workspace-member-role",
    ),
    path(
        "workspaces/<str:slug>/members/leave/",
        WorkSpaceMemberViewSet.as_view({"post": "leave"}),
        name="leave-workspace-members",
    ),
    path(
        "users/last-visited-workspace/",
        UserLastProjectWithWorkspaceEndpoint.as_view(),
        name="workspace-project-details",
    ),
    path(
        "workspaces/<str:slug>/workspace-members/me/",
        WorkspaceMemberUserEndpoint.as_view(),
        name="workspace-member-details",
    ),
    path(
        "workspaces/<str:slug>/workspace-views/",
        WorkspaceMemberUserViewsEndpoint.as_view(),
        name="workspace-member-views-details",
    ),
    path(
        "workspaces/<str:slug>/workspace-themes/",
        WorkspaceThemeViewSet.as_view({"get": "list", "post": "create"}),
        name="workspace-themes",
    ),
    path(
        "workspaces/<str:slug>/workspace-themes/<uuid:pk>/",
        WorkspaceThemeViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="workspace-themes",
    ),
    path(
        "workspaces/<str:slug>/user-stats/<uuid:user_id>/",
        WorkspaceUserProfileStatsEndpoint.as_view(),
        name="workspace-user-stats",
    ),
    path(
        "workspaces/<str:slug>/user-activity/<uuid:user_id>/",
        WorkspaceUserActivityEndpoint.as_view(),
        name="workspace-user-activity",
    ),
    path(
        "workspaces/<str:slug>/user-activity/<uuid:user_id>/export/",
        ExportWorkspaceUserActivityEndpoint.as_view(),
        name="export-workspace-user-activity",
    ),
    path(
        "workspaces/<str:slug>/user-profile/<uuid:user_id>/",
        WorkspaceUserProfileEndpoint.as_view(),
        name="workspace-user-profile-page",
    ),
    path(
        "workspaces/<str:slug>/user-issues/<uuid:user_id>/",
        WorkspaceUserProfileIssuesEndpoint.as_view(),
        name="workspace-user-profile-issues",
    ),
    path(
        "workspaces/<str:slug>/labels/",
        WorkspaceLabelsEndpoint.as_view(),
        name="workspace-labels",
    ),
    path(
        "workspaces/<str:slug>/user-properties/",
        WorkspaceUserPropertiesEndpoint.as_view(),
        name="workspace-user-filters",
    ),
    path(
        "workspaces/<str:slug>/states/",
        WorkspaceStatesEndpoint.as_view(),
        name="workspace-state",
    ),
    path(
        "workspaces/<str:slug>/estimates/",
        WorkspaceEstimatesEndpoint.as_view(),
        name="workspace-estimate",
    ),
    path(
        "workspaces/<str:slug>/modules/",
        WorkspaceModulesEndpoint.as_view(),
        name="workspace-modules",
    ),
    path(
        "workspaces/<str:slug>/cycles/",
        WorkspaceCyclesEndpoint.as_view(),
        name="workspace-cycles",
    ),
    path(
        "workspaces/<str:slug>/user-favorites/",
        WorkspaceFavoriteEndpoint.as_view(),
        name="workspace-user-favorites",
    ),
    path(
        "workspaces/<str:slug>/user-favorites/<uuid:favorite_id>/",
        WorkspaceFavoriteEndpoint.as_view(),
        name="workspace-user-favorites",
    ),
    path(
        "workspaces/<str:slug>/user-favorites/<uuid:favorite_id>/group/",
        WorkspaceFavoriteGroupEndpoint.as_view(),
        name="workspace-user-favorites-groups",
    ),
    path(
        "workspaces/<str:slug>/draft-issues/",
        WorkspaceDraftIssueViewSet.as_view({"get": "list", "post": "create"}),
        name="workspace-draft-issues",
    ),
    path(
        "workspaces/<str:slug>/draft-issues/<uuid:pk>/",
        WorkspaceDraftIssueViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="workspace-drafts-issues",
    ),
    path(
        "workspaces/<str:slug>/draft-to-issue/<uuid:draft_id>/",
        WorkspaceDraftIssueViewSet.as_view({"post": "create_draft_to_issue"}),
        name="workspace-drafts-issues",
    ),
    # quick link
    path(
        "workspaces/<str:slug>/quick-links/",
        QuickLinkViewSet.as_view({"get": "list", "post": "create"}),
        name="workspace-quick-links",
    ),
    path(
        "workspaces/<str:slug>/quick-links/<uuid:pk>/",
        QuickLinkViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="workspace-quick-links",
    ),
    # Widgets
    path(
        "workspaces/<str:slug>/home-preferences/",
        WorkspaceHomePreferenceViewSet.as_view(),
        name="workspace-home-preference",
    ),
    path(
        "workspaces/<str:slug>/home-preferences/<str:key>/",
        WorkspaceHomePreferenceViewSet.as_view(),
        name="workspace-home-preference",
    ),
    path(
        "workspaces/<str:slug>/recent-visits/",
        UserRecentVisitViewSet.as_view({"get": "list"}),
        name="workspace-recent-visits",
    ),
    path(
        "workspaces/<str:slug>/stickies/",
        WorkspaceStickyViewSet.as_view({"get": "list", "post": "create"}),
        name="workspace-sticky",
    ),
    path(
        "workspaces/<str:slug>/stickies/<uuid:pk>/",
        WorkspaceStickyViewSet.as_view({"get": "retrieve", "patch": "partial_update", "delete": "destroy"}),
        name="workspace-sticky",
    ),
    # User Preference
    path(
        "workspaces/<str:slug>/sidebar-preferences/",
        WorkspaceUserPreferenceViewSet.as_view(),
        name="workspace-user-preference",
    ),
]
