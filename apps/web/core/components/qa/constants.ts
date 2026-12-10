import type { TQaRunStatus } from "@plane/types";

export const QA_RUN_STATUS: Record<TQaRunStatus, { label: string; className: string }> = {
  active: { label: "Active", className: "bg-accent-subtle text-accent-primary" },
  planned: { label: "Planned", className: "bg-layer-2 text-secondary" },
  closed: { label: "Closed", className: "bg-success-subtle text-success-primary" },
};

/**
 * The result series of every QA chart: passed, failed, blocked. Status colours with a reserved meaning, checked for
 * colour-blind separation on the light and the dark surface (each mode has its own steps). Not run is the empty track.
 * They always appear with a label or legend, never colour alone.
 */
export const QA_SERIES = [
  { key: "passed", label: "Passed", className: "bg-[#2E8B57] dark:bg-[#3FA672]" },
  { key: "failed", label: "Failed", className: "bg-[#B42318] dark:bg-[#C93A33]" },
  { key: "blocked", label: "Blocked", className: "bg-[#D98E04] dark:bg-[#C09016]" },
] as const;

export const qaPath = (workspaceSlug: string, projectId: string, suffix = "") =>
  `/${workspaceSlug}/projects/${projectId}/qa${suffix ? `/${suffix}` : ""}`;

/** A video link, the same rule the API checks. */
// a video link (Jam, Loom, YouTube, Google Drive ...): any https address
export const JAM_LINK = /^https:\/\/[^\s/?#@]+\.[^\s/?#@]+(?:[/?#]\S*)?$/;

/** How a help desk caller reached us. */
export const CALLER_CHANNELS = [
  { value: "phone", label: "Phone" },
  { value: "email", label: "Email" },
  { value: "branch", label: "Branch" },
  { value: "app", label: "App" },
  { value: "social", label: "Social" },
];
