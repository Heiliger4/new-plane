import { useState } from "react";
import { observer } from "mobx-react";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IProjectRelease } from "@plane/types";
import { AlertModalCore } from "@plane/ui";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
// local imports
import { getReleaseErrorMessage } from "./helpers";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  onDeleted?: () => void;
  workspaceSlug: string;
  projectId: string;
  release: IProjectRelease;
};

export const DeleteProjectReleaseModal = observer(function DeleteProjectReleaseModal(props: Props) {
  const { isOpen, onClose, onDeleted, workspaceSlug, projectId, release } = props;
  const [isDeleting, setIsDeleting] = useState(false);
  const { deleteRelease } = useProjectRelease();

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteRelease(workspaceSlug, projectId, release.id);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Release deleted." });
      onClose();
      onDeleted?.();
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(error) });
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
      title="Delete release"
      content={
        <>
          Delete <span className="font-medium text-primary">{release.name}</span>? Its work items stay in the project;
          they are only unlinked from this release.
        </>
      }
    />
  );
});
