import { createContext } from "react";

/** Set while notifications are shown in the inbox panel: opening one navigates to it and closes the panel */
export const InboxPanelContext = createContext<{ close: () => void } | null>(null);
