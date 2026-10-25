import type { TReleaseStatus } from "@plane/types";

export const PROJECT_RELEASE_STATUSES: {
  key: TReleaseStatus;
  label: string;
  /** tailwind classes for the status badge */
  className: string;
}[] = [
  { key: "unreleased", label: "Unreleased", className: "bg-layer-2 text-secondary" },
  { key: "released", label: "Released", className: "bg-success-subtle text-success-primary" },
  { key: "cancelled", label: "Cancelled", className: "bg-danger-subtle text-danger-primary" },
];

export const PROJECT_RELEASE_STATUS_MAP = Object.fromEntries(
  PROJECT_RELEASE_STATUSES.map((status) => [status.key, status])
) as Record<TReleaseStatus, (typeof PROJECT_RELEASE_STATUSES)[number]>;
