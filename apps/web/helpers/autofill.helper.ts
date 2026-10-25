import type { AnimationEvent, FocusEvent } from "react";

/**
 * Browsers fill saved emails and passwords into a field without telling the page, so a form that keeps the value in
 * its state still thinks the field is empty, and its next render wipes what the browser filled in (the saved
 * password then seems impossible to edit). Call this on focus and on the autofill animation (the
 * disable-autofill-style class starts one) to take over whatever the field already shows.
 */
export const adoptAutofill = (
  event: FocusEvent<HTMLInputElement> | AnimationEvent<HTMLInputElement>,
  current: string,
  update: (value: string) => void
) => {
  if ("animationName" in event && event.animationName !== "autofill-detected") return;
  const value = event.currentTarget.value;
  if (value && value !== current) update(value);
};
