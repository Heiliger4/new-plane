import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";

import useSWR, { mutate } from "swr";
import { CheckCircle2, MailOpen } from "lucide-react";
// plane imports
import { ROLE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// types
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IWorkspaceMemberInvitation } from "@plane/types";
import { cn, truncateText } from "@plane/utils";
// assets
// components
import { EaglelionAuthShell } from "@/components/branding/auth-shell";
import { WorkspaceLogo } from "@/components/workspace/logo";
import { USER_WORKSPACES_LIST } from "@plane/constants";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserProfile } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
// plane web services
import { WorkspaceService } from "@/services/workspace.service";

const workspaceService = new WorkspaceService();

function UserInvitationsPage() {
  // states
  const [invitationsRespond, setInvitationsRespond] = useState<string[]>([]);
  const [isJoiningWorkspaces, setIsJoiningWorkspaces] = useState(false);
  // router
  const router = useAppRouter();
  // store hooks
  const { t } = useTranslation();
  const { data: currentUser } = useUser();
  const { updateUserProfile } = useUserProfile();

  const { fetchWorkspaces } = useWorkspace();

  const { data: invitations } = useSWR("USER_WORKSPACE_INVITATIONS", () => workspaceService.userWorkspaceInvitations());

  const redirectWorkspaceSlug =
    // currentUserSettings?.workspace?.last_workspace_slug ||
    // currentUserSettings?.workspace?.fallback_workspace_slug ||
    "";

  const handleInvitation = (workspace_invitation: IWorkspaceMemberInvitation, action: "accepted" | "withdraw") => {
    if (action === "accepted") {
      setInvitationsRespond((prevData) => [...prevData, workspace_invitation.id]);
    } else if (action === "withdraw") {
      setInvitationsRespond((prevData) => prevData.filter((item: string) => item !== workspace_invitation.id));
    }
  };

  const submitInvitations = () => {
    if (invitationsRespond.length === 0) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: t("error"),
        message: t("please_select_at_least_one_invitation"),
      });
      return;
    }

    setIsJoiningWorkspaces(true);

    workspaceService
      .joinWorkspaces({ invitations: invitationsRespond })
      .then(() => {
        mutate(USER_WORKSPACES_LIST);
        const firstInviteId = invitationsRespond[0];
        const redirectWorkspace = invitations?.find((i) => i.id === firstInviteId)?.workspace;
        updateUserProfile({ last_workspace_id: redirectWorkspace?.id })
          .then(() => {
            setIsJoiningWorkspaces(false);
            fetchWorkspaces().then(() => {
              router.push(`/${redirectWorkspace?.slug}`);
            });
          })
          .catch(() => {
            setToast({
              type: TOAST_TYPE.ERROR,
              title: t("error"),
              message: t("something_went_wrong_please_try_again"),
            });
            setIsJoiningWorkspaces(false);
          });
      })
      .catch((_err) => {
        setToast({
          type: TOAST_TYPE.ERROR,
          title: t("error"),
          message: t("something_went_wrong_please_try_again"),
        });
        setIsJoiningWorkspaces(false);
      });
  };

  return (
    <AuthenticationWrapper>
      <EaglelionAuthShell topRight={currentUser?.email}>
        {invitations ? (
          invitations.length > 0 ? (
            <div className="w-full max-w-md space-y-7">
              <div className="space-y-1.5">
                <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight text-primary">
                  {t("join_a_workspace")}
                </h1>
                <p className="text-14 text-secondary">{t("we_see_that_someone_has_invited_you_to_join_a_workspace")}</p>
              </div>
              <div className="max-h-[45vh] space-y-2.5 overflow-y-auto">
                {invitations.map((invitation) => {
                  const isSelected = invitationsRespond.includes(invitation.id);
                  return (
                    <button
                      type="button"
                      key={invitation.id}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-xl border px-4 py-3.5 text-left transition-colors",
                        isSelected
                          ? "border-[rgba(160,58,67,0.8)] bg-[rgba(160,58,67,0.1)]"
                          : "border-subtle bg-surface-1 hover:border-strong hover:bg-layer-1"
                      )}
                      onClick={() => handleInvitation(invitation, isSelected ? "withdraw" : "accepted")}
                    >
                      <WorkspaceLogo
                        logo={invitation.workspace.logo_url}
                        name={invitation.workspace.name}
                        classNames="size-10 flex-shrink-0"
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-14 font-semibold text-primary">
                          {truncateText(invitation.workspace.name, 30)}
                        </span>
                        <span className="block text-12 text-secondary">Join as {ROLE[invitation.role]}</span>
                      </span>
                      <CheckCircle2
                        className={cn(
                          "h-5 w-5 flex-shrink-0",
                          isSelected ? "text-[rgb(160,58,67)]" : "text-placeholder"
                        )}
                      />
                    </button>
                  );
                })}
              </div>
              <div className="flex items-center gap-3">
                <Button
                  variant="primary"
                  type="submit"
                  size="lg"
                  onClick={submitInvitations}
                  disabled={isJoiningWorkspaces || invitationsRespond.length === 0}
                  loading={isJoiningWorkspaces}
                >
                  {t("accept_and_join")}
                </Button>
                <Link href={`/${redirectWorkspaceSlug}`}>
                  <span>
                    <Button variant="secondary" size="lg">
                      {t("go_home")}
                    </Button>
                  </span>
                </Link>
              </div>
            </div>
          ) : (
            <div className="flex w-full max-w-sm flex-col items-center text-center">
              <span
                className="grid h-16 w-16 place-items-center rounded-2xl text-white shadow-raised-200"
                style={{ background: "linear-gradient(135deg, rgb(160,58,67), rgb(112,30,38))" }}
              >
                <MailOpen className="h-7 w-7" />
              </span>
              <h1 className="mt-6 text-[1.5rem] leading-tight font-bold tracking-tight text-primary">
                {t("no_pending_invites")}
              </h1>
              <p className="mt-2 text-14 text-secondary">
                {t("you_can_see_here_if_someone_invites_you_to_a_workspace")}
              </p>
              <Button variant="primary" size="lg" className="mt-6" onClick={() => router.push("/")}>
                {t("back_to_home")}
              </Button>
            </div>
          )
        ) : null}
      </EaglelionAuthShell>
    </AuthenticationWrapper>
  );
}

export default observer(UserInvitationsPage);
