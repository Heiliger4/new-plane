import { useEffect, useState } from "react";

const KEY = "qa-compact-header";
const EVENT = "qa-compact-header";
/** The tab bar's slot that a page's toolbar moves into when the header is compact. */
export const QA_TOOLBAR_SLOT_ID = "qa-toolbar-slot";

const read = () => typeof window !== "undefined" && window.localStorage.getItem(KEY) === "1";

/**
 * Whether the Issue tracker header is folded: one row, with the page's toolbar in the tab bar and the tracker and
 * module pickers without their labels. Remembered on this device and shared by every part of the header.
 */
export const useQaCompactHeader = () => {
  const [compact, setCompact] = useState(read);
  useEffect(() => {
    const sync = () => setCompact(read());
    window.addEventListener(EVENT, sync);
    return () => window.removeEventListener(EVENT, sync);
  }, []);
  const toggle = (next: boolean) => {
    window.localStorage.setItem(KEY, next ? "1" : "0");
    window.dispatchEvent(new Event(EVENT));
  };
  return { compact, setCompact: toggle };
};
