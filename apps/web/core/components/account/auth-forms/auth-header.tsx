import { observer } from "mobx-react";
import useSWR from "swr";
import { useTranslation } from "@plane/i18n";
import type { IWorkspaceMemberInvitation } from "@plane/types";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
import { WorkspaceLogo } from "@/components/workspace/logo";
// helpers
import { EAuthModes, EAuthSteps } from "@/helpers/authentication.helper";
// services
import { WorkspaceService } from "@/services/workspace.service";

type TAuthHeader = {
  workspaceSlug: string | undefined;
  invitationId: string | undefined;
  invitationEmail: string | undefined;
  authMode: EAuthModes;
  currentAuthStep: EAuthSteps;
};

const Titles = {
  [EAuthModes.SIGN_IN]: {
    [EAuthSteps.EMAIL]: {
      header: "Welcome back",
      subHeader: "Sign in to Eaglelion System Group",
    },
    [EAuthSteps.VERIFY_EMAIL]: {
      header: "Check your email",
      subHeader: "Enter the code we sent to confirm your address",
    },
    [EAuthSteps.PASSWORD]: {
      header: "Welcome back",
      subHeader: "Enter your password to continue",
    },
    [EAuthSteps.UNIQUE_CODE]: {
      header: "Check your email",
      subHeader: "Enter the code we sent you",
    },
  },
  [EAuthModes.SIGN_UP]: {
    [EAuthSteps.EMAIL]: {
      header: "Join the team",
      subHeader: "Create your Eaglelion System Group account",
    },
    [EAuthSteps.VERIFY_EMAIL]: {
      header: "Check your email",
      subHeader: "Enter the code we sent to confirm your address",
    },
    [EAuthSteps.PASSWORD]: {
      header: "Join the team",
      subHeader: "Choose a password",
    },
    [EAuthSteps.UNIQUE_CODE]: {
      header: "Check your email",
      subHeader: "Enter the code we sent you",
    },
  },
};

const workSpaceService = new WorkspaceService();

export const AuthHeader = observer(function AuthHeader(props: TAuthHeader) {
  const { workspaceSlug, invitationId, invitationEmail, authMode, currentAuthStep } = props;
  // plane imports
  const { t } = useTranslation();

  const { data: invitation, isLoading } = useSWR(
    workspaceSlug && invitationId ? `WORKSPACE_INVITATION_${workspaceSlug}_${invitationId}` : null,
    async () => workspaceSlug && invitationId && workSpaceService.getWorkspaceInvitation(workspaceSlug, invitationId),
    {
      revalidateOnFocus: false,
      shouldRetryOnError: false,
    }
  );

  const getHeaderSubHeader = (
    step: EAuthSteps,
    mode: EAuthModes,
    pendingInvitation: IWorkspaceMemberInvitation | undefined,
    email: string | undefined
  ) => {
    if (pendingInvitation && email && pendingInvitation.email === email && pendingInvitation.workspace) {
      const workspace = pendingInvitation.workspace;
      return {
        header: (
          <div className="relative inline-flex items-center gap-2">
            {t("common.join")}{" "}
            <WorkspaceLogo logo={workspace?.logo_url} name={workspace?.name} classNames="size-9 flex-shrink-0" />{" "}
            {workspace.name}
          </div>
        ),
        subHeader:
          mode == EAuthModes.SIGN_UP
            ? "Create an account to start managing work with your team."
            : "Log in to start managing work with your team.",
      };
    }

    return Titles[mode][step];
  };

  const { header, subHeader } = getHeaderSubHeader(currentAuthStep, authMode, invitation || undefined, invitationEmail);

  if (isLoading)
    return (
      <div className="flex h-full w-full items-center justify-center">
        <LogoSpinner />
      </div>
    );

  return <AuthHeaderBase subHeader={subHeader} header={header} />;
});

type TAuthHeaderBase = {
  header: React.ReactNode;
  subHeader: string;
};

export function AuthHeaderBase(props: TAuthHeaderBase) {
  return (
    <div className="flex flex-col gap-1.5 text-center">
      <span className="text-[1.75rem] leading-tight font-bold tracking-tight text-primary">{props.header}</span>
      <span className="text-14 text-secondary">{props.subHeader}</span>
    </div>
  );
}
