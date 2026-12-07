import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import type { TQaModule } from "@plane/types";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { useQaCompactHeader } from "./compact";
import { QaSelect } from "./select";

type TQaModuleContext = {
  modules: TQaModule[] | undefined;
  module: TQaModule | undefined;
  isLoading: boolean;
  setModuleId: (moduleId: string) => void;
  refreshModules: () => Promise<unknown>;
};

const QaModuleContext = createContext<TQaModuleContext | null>(null);

const storageKey = (projectId: string) => `qa-module:${projectId}`;

export const qaModulesKey = (projectId: string) => `QA_MODULES_${projectId}`;

/** The project's QA modules and the one the QA pages show, remembered per project on this device. */
export function QaModuleProvider(props: { workspaceSlug: string; projectId: string; children: React.ReactNode }) {
  const { workspaceSlug, projectId, children } = props;
  const {
    data: modules,
    isLoading,
    mutate,
  } = useSWR(projectId ? qaModulesKey(projectId) : null, () => qaService.listModules(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });
  const [moduleId, setModuleIdState] = useState<string | undefined>(() =>
    typeof window === "undefined" ? undefined : (window.localStorage.getItem(storageKey(projectId)) ?? undefined)
  );
  useEffect(() => {
    setModuleIdState(window.localStorage.getItem(storageKey(projectId)) ?? undefined);
  }, [projectId]);

  const setModuleId = useCallback(
    (id: string) => {
      setModuleIdState(id);
      window.localStorage.setItem(storageKey(projectId), id);
    },
    [projectId]
  );
  const module = modules?.find((m) => m.id === moduleId) ?? modules?.[0];
  const value = useMemo(
    () => ({ modules, module, isLoading, setModuleId, refreshModules: () => mutate() }),
    [modules, module, isLoading, setModuleId, mutate]
  );
  return <QaModuleContext.Provider value={value}>{children}</QaModuleContext.Provider>;
}

export const useQaModule = (): TQaModuleContext => {
  const context = useContext(QaModuleContext);
  if (!context) throw new Error("useQaModule must be used inside QaModuleProvider");
  return context;
};

/**
 * "Module [BPS ▾]": picks the module every QA page shows. The modules are the project's own (the Modules tab);
 * QA never creates them.
 */
export function QaModuleSwitcher(props: { workspaceSlug: string; projectId: string }) {
  const { workspaceSlug, projectId } = props;
  const { modules, module, isLoading, setModuleId } = useQaModule();
  const { compact } = useQaCompactHeader();
  if (isLoading) return null;
  return (
    <div className="flex items-center gap-2 py-2">
      {modules?.length ? (
        <div className="flex items-center gap-2 text-13 text-secondary">
          {!compact && <span>Module</span>}
          <QaSelect
            variant="inline"
            ariaLabel="Module"
            value={module?.id ?? ""}
            onChange={setModuleId}
            options={modules.map((m) => ({
              value: m.id,
              label: m.name,
              hint: `${m.service_count} services · ${m.case_count.toLocaleString()} cases`,
            }))}
          />
        </div>
      ) : (
        <Link
          href={`/${workspaceSlug}/projects/${projectId}/modules`}
          className="text-12 font-medium text-accent-primary hover:underline"
        >
          No modules yet: create one in Modules →
        </Link>
      )}
    </div>
  );
}
