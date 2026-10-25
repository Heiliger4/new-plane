import { useCallback, useState } from "react";
import type { ReactNode } from "react";
import { AlertModalCore } from "@plane/ui";

type TConfirmOptions = {
  title: string;
  content: ReactNode;
  /** the confirm button's label (default "Confirm") */
  confirmText?: string;
  variant?: "danger" | "primary";
};

type TPending = TConfirmOptions & { resolve: (confirmed: boolean) => void };

/**
 * The app's own confirmation dialog instead of the browser's: `if (!(await confirm({...}))) return;`. Render `dialog`
 * somewhere in the component.
 */
export function useConfirm() {
  const [pending, setPending] = useState<TPending | null>(null);

  const confirm = useCallback(
    (options: TConfirmOptions) => new Promise<boolean>((resolve) => setPending({ ...options, resolve })),
    []
  );

  const finish = (confirmed: boolean) => {
    pending?.resolve(confirmed);
    setPending(null);
  };

  const dialog = pending ? (
    <AlertModalCore
      isOpen
      title={pending.title}
      content={pending.content}
      variant={pending.variant ?? "danger"}
      isSubmitting={false}
      primaryButtonText={{ loading: "Working…", default: pending.confirmText ?? "Confirm" }}
      secondaryButtonText="Cancel"
      handleClose={() => finish(false)}
      handleSubmit={() => finish(true)}
    />
  ) : null;

  return { confirm, dialog };
}
