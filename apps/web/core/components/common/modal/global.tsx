import { lazy, Suspense } from "react";
import { observer } from "mobx-react";
// components
import { BacklogExitModal } from "@/components/issues/backlog-exit/modal";
import { HandoffModal } from "@/components/issues/handoff/modal";

const ProfileSettingsModal = lazy(() =>
  import("@/components/settings/profile/modal").then((module) => ({
    default: module.ProfileSettingsModal,
  }))
);

type TGlobalModalsProps = {
  workspaceSlug: string;
};

/**
 * GlobalModals component manages all workspace-level modals across Eaglelion applications.
 *
 * This includes:
 * - Profile settings modal
 * - Planning a work item that leaves Backlog without its dates or an assignee
 */
export const GlobalModals = observer(function GlobalModals(_props: TGlobalModalsProps) {
  return (
    <Suspense fallback={null}>
      <ProfileSettingsModal />
      <BacklogExitModal />
      <HandoffModal />
    </Suspense>
  );
});
