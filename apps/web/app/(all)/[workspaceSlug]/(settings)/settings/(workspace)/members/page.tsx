import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
// types
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getButtonStyling } from "@plane/propel/button";
import { SearchIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { CustomMenu } from "@plane/ui";
import { ChevronDown } from "lucide-react";
import type { IWorkspaceBulkInviteFormData } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { CountChip } from "@/components/common/count-chip";
import { PageHead } from "@/components/core/page-title";
import { MemberListFiltersDropdown } from "@/components/project/dropdowns/filters/member-list";
import { WorkspaceMembersList } from "@/components/workspace/settings/members-list";
import { useWorkspaceRoles } from "@/components/workspace-roles/use-workspace-roles";
import { GOLD_TEXT } from "@/components/branding/eaglelion";
import { SettingsBrandBand } from "@/components/settings/heading";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SendWorkspaceInvitationModal } from "@/components/workspace/members";
import { DirectCreateUserModal } from "@/components/workspace/direct-create-user-modal";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { MembersWorkspaceSettingsHeader } from "./header";

const WorkspaceMembersSettingsPage = observer(function WorkspaceMembersSettingsPage({ params }: Route.ComponentProps) {
  // states
  const [inviteModal, setInviteModal] = useState(false);
  const [directCreateModal, setDirectCreateModal] = useState(false);
  const [searchQuery, setSearchQuery] = useState<string>("");
  // router
  const { workspaceSlug } = params;
  // store hooks
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const {
    workspace: { workspaceMemberIds, inviteMembersToWorkspace, filtersStore },
  } = useMember();
  const { currentWorkspace } = useWorkspace();
  const { t } = useTranslation();
  // the roles filter lists every workspace role (Admin, C-Suite, Director, custom ones), matched by who holds it
  const { data: workspaceRoles } = useWorkspaceRoles(workspaceSlug);
  const roleOptions = useMemo(
    () => (workspaceRoles?.roles ?? []).map((role) => ({ value: role.id, label: role.name })),
    [workspaceRoles]
  );
  useEffect(() => {
    filtersStore.setRoleAssignments(workspaceRoles?.assignments ?? {});
  }, [filtersStore, workspaceRoles]);

  // derived values
  const canPerformWorkspaceAdminActions = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const canPerformWorkspaceMemberActions = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );

  const handleWorkspaceInvite = async (data: IWorkspaceBulkInviteFormData) => {
    try {
      await inviteMembersToWorkspace(workspaceSlug, data);

      setInviteModal(false);

      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Success!",
        message: t("workspace_settings.settings.members.invitations_sent_successfully"),
      });
    } catch (error: unknown) {
      // the server's reason (e.g. who is already registered) comes as `error` on the response body
      const message =
        error && typeof error === "object" && "error" in error && typeof error.error === "string"
          ? error.error
          : undefined;
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: `${message ?? t("something_went_wrong_please_try_again")}`,
      });

      throw error;
    }
  };

  // Handler for role filter updates
  const handleRoleFilterUpdate = (role: string) => {
    const currentFilters = filtersStore.filters;
    const currentRoles = currentFilters?.roles || [];
    const updatedRoles = currentRoles.includes(role) ? currentRoles.filter((r) => r !== role) : [...currentRoles, role];

    filtersStore.updateFilters({
      roles: updatedRoles.length > 0 ? updatedRoles : undefined,
    });
  };

  // derived values
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - Members` : undefined;
  const appliedRoleFilters = filtersStore.filters?.roles || [];

  // if user is not authorized to view this page
  if (workspaceUserInfo && !canPerformWorkspaceMemberActions) {
    return <NotAuthorizedView section="settings" className="h-auto" />;
  }

  return (
    <SettingsContentWrapper header={<MembersWorkspaceSettingsHeader />} hugging>
      <PageHead title={pageTitle} />
      <SendWorkspaceInvitationModal
        isOpen={inviteModal}
        onClose={() => setInviteModal(false)}
        onSubmit={handleWorkspaceInvite}
      />
      <DirectCreateUserModal
        isOpen={directCreateModal}
        workspaceSlug={workspaceSlug}
        onClose={() => setDirectCreateModal(false)}
      />
      <section
        className={cn("size-full", {
          "opacity-60": !canPerformWorkspaceMemberActions,
        })}
      >
        <SettingsBrandBand className="mb-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-col gap-1">
              <p className={`text-11 font-semibold tracking-[0.3em] uppercase ${GOLD_TEXT}`}>Eaglelion System Group</p>
              <h4 className="flex items-center gap-2.5 text-h3-medium">
                {t("workspace_settings.settings.members.title")}
                {workspaceMemberIds && workspaceMemberIds.length > 0 && (
                  <CountChip count={workspaceMemberIds.length} className="m-auto h-5" />
                )}
              </h4>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1.5 rounded-md border border-subtle bg-surface-1 px-2.5 py-1.5">
                <SearchIcon className="h-3.5 w-3.5 text-placeholder" />
                <input
                  className="w-full max-w-[234px] border-none bg-transparent text-body-xs-regular outline-none placeholder:text-placeholder"
                  placeholder={`${t("search")}...`}
                  value={searchQuery}
                  // eslint-disable-next-line jsx-a11y/no-autofocus
                  autoFocus
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
              <MemberListFiltersDropdown
                appliedFilters={appliedRoleFilters}
                handleUpdate={handleRoleFilterUpdate}
                memberType="workspace"
                roleOptions={roleOptions}
              />
              {canPerformWorkspaceAdminActions && (
                <CustomMenu
                  customButton={
                    <span className={cn(getButtonStyling("primary", "lg"), "gap-1.5")}>
                      {t("workspace_settings.settings.members.add_member")}
                      <ChevronDown className="size-3.5" />
                    </span>
                  }
                  placement="bottom-end"
                  closeOnSelect
                  // the band above is its own layer, so the menu opens at the page root to sit over the table
                  portalElement={typeof document === "undefined" ? null : document.body}
                >
                  <CustomMenu.MenuItem onClick={() => setInviteModal(true)}>Invite by email</CustomMenu.MenuItem>
                  <CustomMenu.MenuItem onClick={() => setDirectCreateModal(true)}>
                    Create account directly
                  </CustomMenu.MenuItem>
                </CustomMenu>
              )}
            </div>
          </div>
        </SettingsBrandBand>
        <WorkspaceMembersList searchQuery={searchQuery} isAdmin={canPerformWorkspaceAdminActions} />
      </section>
    </SettingsContentWrapper>
  );
});

export default WorkspaceMembersSettingsPage;
