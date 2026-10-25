import { useState } from "react";
import { observer } from "mobx-react";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IProjectTeam } from "@plane/types";
import { AlertModalCore } from "@plane/ui";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onDeleted?: () => void;
  workspaceSlug: string;
  projectId: string;
  teamspace: IProjectTeam;
};

export const DeleteProjectTeamspaceModal = observer(function DeleteProjectTeamspaceModal(props: Props) {
  const { isOpen, onClose, onDeleted, workspaceSlug, projectId, teamspace } = props;
  const [isDeleting, setIsDeleting] = useState(false);
  const { deleteTeamspace } = useProjectTeamspace();

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteTeamspace(workspaceSlug, projectId, teamspace.id);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Teamspace deleted." });
      onClose();
      onDeleted?.();
    } catch {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message: "Teamspace could not be deleted. Please try again.",
      });
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <AlertModalCore
      isOpen={isOpen}
      handleClose={() => !isDeleting && onClose()}
      handleSubmit={() => void handleDelete()}
      isSubmitting={isDeleting}
      title="Delete teamspace"
      content={
        <>
          Delete <span className="font-medium text-primary">{teamspace.name}</span>? Its pages, views and comments are
          removed. Work items stay in the project.
        </>
      }
    />
  );
});
