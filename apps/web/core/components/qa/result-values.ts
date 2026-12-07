import { useMemo } from "react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import type {
  TQaCountsAs,
  TQaDefectStatusKind,
  TQaOption,
  TQaOptionKind,
  TQaResult,
  TQaResultValue,
  TQaTone,
} from "@plane/types";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { useQaTrackerOptional } from "./tracker-context";

/** The pill colours a result value can have. Text always stays readable on its own tint. */
export const QA_TONE_CLASS: Record<TQaTone, string> = {
  green: "bg-success-subtle text-success-primary",
  red: "bg-danger-subtle text-danger-primary",
  amber: "bg-warning-subtle text-warning-primary",
  blue: "bg-accent-subtle text-accent-primary",
  purple: "bg-[#EFEAFD] text-[#5B3FC4] dark:bg-[#2A2147] dark:text-[#C2B3FF]",
  gray: "bg-layer-2 text-secondary",
};

export const QA_TONES: { value: TQaTone; label: string }[] = [
  { value: "green", label: "Green" },
  { value: "red", label: "Red" },
  { value: "amber", label: "Amber" },
  { value: "blue", label: "Blue" },
  { value: "purple", label: "Purple" },
  { value: "gray", label: "Gray" },
];

export const QA_COUNTS_AS: { value: TQaCountsAs; label: string; description: string }[] = [
  { value: "passed", label: "Passed", description: "Executed, and counted in the pass rate" },
  { value: "failed", label: "Failed", description: "Executed; listed under Defects, and a bug can be raised" },
  { value: "blocked", label: "Blocked", description: "Not executed; shown as a blocked reason" },
  { value: "executed", label: "Executed", description: "Executed, but neither passed nor failed (Deferred, N/A)" },
  { value: "not_run", label: "Not run", description: "Not executed yet" },
];

export const QA_COUNTS_AS_LABEL = Object.fromEntries(QA_COUNTS_AS.map((c) => [c.value, c.label])) as Record<
  TQaCountsAs,
  string
>;

export const QA_STATUS_KINDS: { value: TQaDefectStatusKind; label: string; description: string }[] = [
  { value: "open", label: "Open", description: "Reported, waiting for someone to pick it up" },
  { value: "in_progress", label: "In progress", description: "A developer is working on it" },
  { value: "ready_for_test", label: "Ready for test", description: "Fixed, waiting for a QA to retest" },
  { value: "passed", label: "Passed retest", description: "Records Passed on its case in an open run" },
  { value: "failed", label: "Failed retest", description: "Records Failed on its case in an open run" },
  { value: "blocked", label: "Blocked", description: "Cannot be retested yet" },
  { value: "closed", label: "Closed", description: "Done; no more work" },
];

export const QA_STATUS_KIND_LABEL = Object.fromEntries(QA_STATUS_KINDS.map((k) => [k.value, k.label])) as Record<
  TQaDefectStatusKind,
  string
>;

/** The pill class of a result value: not-run values are a dashed outline, the rest their tone. */
export const resultClass = (value: Pick<TQaResultValue, "counts_as" | "tone"> | undefined) =>
  !value || value.counts_as === "not_run"
    ? "border border-dashed border-subtle text-tertiary"
    : (QA_TONE_CLASS[value.tone] ?? QA_TONE_CLASS.gray);

const builtin = (
  key: string,
  label: string,
  description: string,
  counts_as: TQaCountsAs,
  tone: TQaTone,
  shortcut: string,
  index: number
): TQaResultValue => ({
  id: key,
  key,
  label,
  description,
  counts_as,
  tone,
  shortcut,
  sort_order: (index + 1) * 1000,
  protected: ["passed", "failed", "not_executed"].includes(key),
  usage: 0,
});

/** The values every project starts with, shown until the project's own list has loaded. */
export const QA_DEFAULT_RESULT_VALUES: TQaResultValue[] = [
  ["passed", "Passed", "Worked as expected", "passed", "green", "p"],
  ["passed_remark", "Passed/Remark", "Passed, with a note worth reading", "passed", "green", "r"],
  ["failed", "Failed", "Differs from the expected result", "failed", "red", "f"],
  ["blocked_t", "Blocked/T", "Missing or wrong test data", "blocked", "amber", "t"],
  ["blocked_c", "Blocked/C", "A core (back-end) problem", "blocked", "amber", "c"],
  ["blocked_f", "Blocked/F", "An issue already reported", "blocked", "amber", "b"],
  ["blocked_n", "Blocked/N", "Not implemented yet", "blocked", "amber", "n"],
  ["deferred", "Deferred", "Moved to a later round on purpose", "executed", "gray", "d"],
  ["na", "N/A", "Does not apply to this release", "executed", "gray", "a"],
  ["not_executed", "Not run", "Not run yet", "not_run", "gray", "u"],
].map(([key, label, description, counts, tone, shortcut], index) =>
  builtin(key, label, description, counts as TQaCountsAs, tone as TQaTone, shortcut, index)
);

export const qaResultValuesKey = (workspaceSlug: string, tracker: string) =>
  `QA_RESULT_VALUES_${workspaceSlug}_${tracker}`;
export const qaDefectStatusesKey = (workspaceSlug: string, tracker: string) =>
  `QA_DEFECT_STATUSES_${workspaceSlug}_${tracker}`;
export const qaWorkspaceSettingsKey = (workspaceSlug: string, tracker: string) =>
  `QA_WORKSPACE_SETTINGS_${workspaceSlug}_${tracker}`;

/** The tracker a list is read for: the one given, else the Issue tracker's current one. */
const useTrackerId = (trackerId?: string) => {
  const context = useQaTrackerOptional();
  return trackerId ?? context?.tracker?.id;
};

const useWorkspaceSlug = (workspaceSlug?: string) => {
  const params = useParams();
  return workspaceSlug ?? (params?.workspaceSlug as string | undefined);
};

/**
 * The workspace's result values (Workspace settings → QA testing), in order. Reads the workspace from the route when
 * it is not given. Until they load, the built-in values stand in.
 */
export function useQaResultValues(workspaceSlug?: string, trackerId?: string) {
  const ws = useWorkspaceSlug(workspaceSlug);
  const tracker = useTrackerId(trackerId);
  const { data, mutate, isLoading } = useSWR(
    ws && tracker ? qaResultValuesKey(ws, tracker) : null,
    () => qaService.listResultValues(ws!, tracker!),
    {
      revalidateOnFocus: false,
    }
  );
  return useMemo(() => {
    const values = data ?? QA_DEFAULT_RESULT_VALUES;
    const byKey: Record<TQaResult, TQaResultValue> = Object.fromEntries(values.map((v) => [v.key, v]));
    const kindOf = (key: TQaResult | undefined) => (key ? byKey[key]?.counts_as : undefined) ?? "not_run";
    return {
      values,
      byKey,
      kindOf,
      isFailed: (key: TQaResult | undefined) => kindOf(key) === "failed",
      /** the blocked values, as the reports list blocked reasons */
      blocked: values
        .filter((v) => v.counts_as === "blocked")
        .map((v) => ({ key: v.key, label: v.description || v.label, short: v.label })),
      mutate,
      isLoading,
    };
  }, [data, mutate, isLoading]);
}

/** The workspace's defect statuses, in order. */
export function useQaDefectStatuses(workspaceSlug?: string, trackerId?: string) {
  const ws = useWorkspaceSlug(workspaceSlug);
  const tracker = useTrackerId(trackerId);
  return useSWR(
    ws && tracker ? qaDefectStatusesKey(ws, tracker) : null,
    () => qaService.listDefectStatuses(ws!, tracker!),
    {
      revalidateOnFocus: false,
    }
  );
}

/** The workspace's QA rules: bug fields, evidence and time tracking. */
export function useQaWorkspaceSettings(workspaceSlug?: string, trackerId?: string) {
  const ws = useWorkspaceSlug(workspaceSlug);
  const tracker = useTrackerId(trackerId);
  return useSWR(
    ws && tracker ? qaWorkspaceSettingsKey(ws, tracker) : null,
    () => qaService.getWorkspaceSettings(ws!, tracker!),
    {
      revalidateOnFocus: false,
    }
  );
}

export const qaOptionsKey = (workspaceSlug: string, kind: TQaOptionKind, tracker: string) =>
  `QA_OPTIONS_${workspaceSlug}_${tracker}_${kind}`;

/** The workspace's severities, priorities or labels, in order, with a lookup by key. */
export function useQaOptions(kind: TQaOptionKind, workspaceSlug?: string, trackerId?: string) {
  const ws = useWorkspaceSlug(workspaceSlug);
  const tracker = useTrackerId(trackerId);
  const { data, mutate } = useSWR(
    ws && tracker ? qaOptionsKey(ws, kind, tracker) : null,
    () => qaService.listOptions(ws!, kind, tracker!),
    {
      revalidateOnFocus: false,
    }
  );
  return useMemo(() => {
    const options = data ?? [];
    const byKey: Record<string, TQaOption> = Object.fromEntries(options.map((o) => [o.key, o]));
    return { options, byKey, mutate, isLoading: !data };
  }, [data, mutate]);
}
