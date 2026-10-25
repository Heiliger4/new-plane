import { useEffect } from "react";
import { observer } from "mobx-react";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
// components
import { CreateProjectModal } from "@/components/project/create-project-modal";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";

export type TWorkspaceLevelModalsProps = {
  workspaceSlug: string;
};

export const WorkspaceLevelModals = observer(function WorkspaceLevelModals(props: TWorkspaceLevelModalsProps) {
  const { workspaceSlug } = props;
  // store hooks
  const { isCreateProjectModalOpen, toggleCreateProjectModal } = useCommandPalette();
  const { canCreateProjects } = useFeaturePermissions(workspaceSlug);
  // only workspace admins create projects: explain instead of opening the form
  const isBlocked = isCreateProjectModalOpen && !canCreateProjects;
  useEffect(() => {
    if (!isBlocked) return;
    setToast({
      type: TOAST_TYPE.WARNING,
      title: "Only admins create projects",
      message: "Ask a workspace admin to create the project for you.",
    });
    toggleCreateProjectModal(false);
  }, [isBlocked, toggleCreateProjectModal]);

  return (
    <>
      <CreateProjectModal
        isOpen={isCreateProjectModalOpen && !isBlocked}
        onClose={() => toggleCreateProjectModal(false)}
        workspaceSlug={workspaceSlug.toString()}
      />
    </>
  );
});
