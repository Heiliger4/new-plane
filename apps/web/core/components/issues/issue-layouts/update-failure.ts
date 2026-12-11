import { TOAST_TYPE, setToast } from "@plane/propel/toast";

/**
 * When the server refuses a change to a work item (e.g. it's late and its delay isn't decided, or sub-work items are
 * still open), the store puts it back as it was and the person sees why, as a notice rather than an error. Anything
 * else is an unexpected failure. Without this, a change made from a board card or a spreadsheet cell just snaps back.
 */
export const showWorkItemUpdateFailure = (err: unknown, title = "This work item can't be changed") => {
  const reason = (err as { error?: unknown } | undefined)?.error;
  if (typeof reason === "string" && reason) {
    setToast({ type: TOAST_TYPE.INFO, title, message: reason });
    return;
  }
  setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "Error while updating work item" });
};
