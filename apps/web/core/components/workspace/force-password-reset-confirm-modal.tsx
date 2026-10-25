import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { AlertModalCore } from "@plane/ui";
// hooks
import { useMember } from "@/hooks/store/use-member";

type Props = {
  isOpen: boolean;
  workspaceSlug: string;
  userDetails: { id: string; display_name: string };
  onClose: () => void;
};

export const ForcePasswordResetConfirmModal = observer(function ForcePasswordResetConfirmModal(props: Props) {
  const { isOpen, workspaceSlug, userDetails, onClose } = props;
  // states
  const [isSubmitting, setIsSubmitting] = useState(false);
  // store hooks
  const {
    workspace: { forceMemberPasswordReset },
  } = useMember();

  const handleSubmit = async () => {
    setIsSubmitting(true);
    try {
      await forceMemberPasswordReset(workspaceSlug, userDetails.id);
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Password change required",
        message: `${userDetails.display_name} must set a new password before continuing.`,
      });
      onClose();
    } catch (err: unknown) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Error!",
        message:
          (err as { error?: string } | undefined)?.error ?? "Couldn't force a password change. Please try again.",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AlertModalCore
      isOpen={isOpen}
      handleClose={onClose}
      handleSubmit={() => void handleSubmit()}
      isSubmitting={isSubmitting}
      variant="primary"
      title="Force password change?"
      content={
        <>
          <span className="font-medium text-primary">{userDetails.display_name}</span> will be locked out of all
          workspace data until they choose a new password. If they are signed in right now, the lock applies
          immediately.
        </>
      }
      primaryButtonText={{ loading: "Applying", default: "Force password change" }}
    />
  );
});
