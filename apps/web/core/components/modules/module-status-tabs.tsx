import { observer } from "mobx-react";
// plane imports
import { MODULE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { cn } from "@plane/utils";
// hooks
import { useModule } from "@/hooks/store/use-module";
import { useModuleFilter } from "@/hooks/store/use-module-filter";

/** Modules: the project's module states as tabs, with counts (labels are in the Filters menu). */
export const ModuleStatusTabs = observer(function ModuleStatusTabs(props: { projectId: string }) {
  const { projectId } = props;
  const { t } = useTranslation();
  const { getProjectModuleIds, getModuleById } = useModule();
  const { currentProjectFilters, updateFilters } = useModuleFilter();

  const modules = (getProjectModuleIds(projectId) ?? []).map((id) => getModuleById(id)).filter((m) => !!m);
  const status = currentProjectFilters?.status?.[0] ?? "";
  const countOf = (value: string) => modules.filter((m) => (m?.status ?? "").toLowerCase() === value).length;

  const tabs = [
    { value: "", label: "All", count: modules.length },
    ...MODULE_STATUS.map((s) => ({ value: s.value, label: t(s.i18n_label), count: countOf(s.value), color: s.color })),
  ];

  return (
    <nav className="flex flex-wrap items-center gap-1 border-b border-subtle px-page-x" aria-label="Module state">
      {tabs.map((tab) => {
        const active = tab.value === status;
        return (
          <button
            key={tab.value || "all"}
            type="button"
            aria-pressed={active}
            onClick={() => updateFilters(projectId, { status: tab.value ? [tab.value] : [] })}
            className={cn(
              "-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-13 font-medium",
              active ? "border-accent-primary text-primary" : "border-transparent text-secondary hover:text-primary"
            )}
          >
            {"color" in tab && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: tab.color }} />}
            {tab.label}
            <span
              className={cn(
                "rounded-full px-1.5 text-11",
                active ? "bg-accent-subtle text-accent-primary" : "bg-layer-1 text-tertiary"
              )}
            >
              {tab.count}
            </span>
          </button>
        );
      })}
    </nav>
  );
});
