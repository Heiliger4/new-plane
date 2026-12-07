import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
// plane imports
import type { TQaTracker } from "@plane/types";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { useQaCompactHeader } from "./compact";
import { QaSelect } from "./select";

type TQaTrackerContext = {
  /** the trackers the project uses */
  trackers: TQaTracker[];
  tracker: TQaTracker | undefined;
  setTrackerId: (trackerId: string) => void;
  isLoading: boolean;
  refreshTrackers: () => Promise<unknown>;
};

const QaTrackerContext = createContext<TQaTrackerContext | null>(null);

const storageKey = (projectId: string) => `qa-tracker:${projectId}`;

export const qaProjectTrackersKey = (projectId: string) => `QA_PROJECT_TRACKERS_${projectId}`;

/**
 * The trackers a project uses (QA, Security, Call center ...) and the one the Issue tracker shows, remembered per
 * project on this device. Every project request is sent for that tracker; switching clears the cached pages.
 */
export function QaTrackerProvider(props: { workspaceSlug: string; projectId: string; children: React.ReactNode }) {
  const { workspaceSlug, projectId, children } = props;
  const { mutate: globalMutate } = useSWRConfig();
  const {
    data: all,
    isLoading,
    mutate,
  } = useSWR(
    projectId ? qaProjectTrackersKey(projectId) : null,
    () => qaService.listProjectTrackers(workspaceSlug, projectId),
    { revalidateOnFocus: false }
  );
  const trackers = useMemo(() => (all ?? []).filter((t) => t.enabled), [all]);
  const [trackerId, setTrackerIdState] = useState<string | undefined>(() =>
    typeof window === "undefined" ? undefined : (window.localStorage.getItem(storageKey(projectId)) ?? undefined)
  );
  const tracker = trackers.find((t) => t.id === trackerId) ?? trackers[0];
  // the service sends this tracker with every project request; set before the pages below fetch
  qaService.setTracker(tracker?.id);
  useEffect(() => () => qaService.setTracker(undefined), []);

  const setTrackerId = useCallback(
    (id: string) => {
      window.localStorage.setItem(storageKey(projectId), id);
      qaService.setTracker(id);
      // the cached QA pages belong to the old tracker
      void globalMutate(
        (key) => typeof key === "string" && key.startsWith("QA_") && !key.startsWith("QA_PROJECT_TRACKERS_"),
        undefined,
        { revalidate: true }
      );
      setTrackerIdState(id);
    },
    [projectId, globalMutate]
  );

  const value = useMemo(
    () => ({ trackers, tracker, setTrackerId, isLoading, refreshTrackers: () => mutate() }),
    [trackers, tracker, setTrackerId, isLoading, mutate]
  );
  return <QaTrackerContext.Provider value={value}>{children}</QaTrackerContext.Provider>;
}

/** The project's tracker context, or null outside the Issue tracker (the workspace settings pass a tracker instead). */
export const useQaTrackerOptional = () => useContext(QaTrackerContext);

export const useQaTracker = (): TQaTrackerContext => {
  const context = useContext(QaTrackerContext);
  if (!context) throw new Error("useQaTracker must be used inside QaTrackerProvider");
  return context;
};

/** "[● QA ▾]": picks the tracker the Issue tracker shows. */
export function QaTrackerSwitcher(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const { trackers, tracker, setTrackerId, isLoading } = useQaTracker();
  const { compact } = useQaCompactHeader();
  if (isLoading) return null;
  if (!trackers.length)
    return (
      <Link
        href={`/${workspaceSlug}/settings/projects/${projectId}/features/qa`}
        className="py-2 text-12 font-medium text-accent-primary hover:underline"
      >
        Choose this project's trackers →
      </Link>
    );
  return (
    <div className="flex items-center gap-2 py-2 text-13 text-secondary">
      {!compact && <span>Tracker</span>}
      <QaSelect
        variant="inline"
        ariaLabel="Tracker"
        value={tracker?.id ?? ""}
        onChange={setTrackerId}
        options={trackers.map((t) => ({ value: t.id, label: t.name, color: t.color }))}
      />
    </div>
  );
}
