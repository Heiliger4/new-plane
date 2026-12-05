import { observer } from "mobx-react";
import { Tag } from "lucide-react";
// plane imports
import { MODULE_STATUS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { CustomSearchSelect } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useLabel } from "@/hooks/store/use-label";
import { useModule } from "@/hooks/store/use-module";
import { useModuleFilter } from "@/hooks/store/use-module-filter";

/** Modules: the project's module states as tabs (with counts), and a filter by the project's labels. */
export const ModuleStatusTabs = observer(function ModuleStatusTabs(props: { projectId: string }) {
  const { projectId } = props;
  const { t } = useTranslation();
  const { getProjectModuleIds, getModuleById } = useModule();
  const { getProjectLabels } = useLabel();
  const { currentProjectFilters, updateFilters } = useModuleFilter();

  const modules = (getProjectModuleIds(projectId) ?? []).map((id) => getModuleById(id)).filter((m) => !!m);
  const labels = getProjectLabels(projectId) ?? [];
  const status = currentProjectFilters?.status?.[0] ?? "";
  const chosenLabels = currentProjectFilters?.labels ?? [];
  const countOf = (value: string) => modules.filter((m) => (m?.status ?? "").toLowerCase() === value).length;

  const tabs = [
    { value: "", label: "All", count: modules.length },
    ...MODULE_STATUS.map((s) => ({ value: s.value, label: t(s.i18n_label), count: countOf(s.value), color: s.color })),
  ];
  const chosen = labels.filter((l) => chosenLabels.includes(l.id));

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-page-x">
      <nav className="-mb-px flex flex-wrap items-center gap-1" aria-label="Module state">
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
      <CustomSearchSelect
        multiple
        value={chosenLabels}
        onChange={(ids: string[]) => updateFilters(projectId, { labels: ids })}
        maxHeight="lg"
        placement="bottom-end"
        buttonClassName={cn(
          "my-2 h-8 gap-2 rounded-md border bg-surface-1 px-2.5 text-13",
          chosen.length ? "border-accent-strong" : "border-subtle"
        )}
        optionsClassName="text-13"
        label={
          <span className="flex items-center gap-1.5">
            {chosen.length ? (
              <>
                <span className="flex -space-x-0.5">
                  {chosen.slice(0, 3).map((l) => (
                    <span
                      key={l.id}
                      className="h-2.5 w-2.5 rounded-full ring-2 ring-[var(--background-color-surface-1)]"
                      style={{ backgroundColor: l.color }}
                    />
                  ))}
                </span>
                <span className="text-primary">{chosen.length === 1 ? chosen[0].name : `${chosen.length} labels`}</span>
              </>
            ) : (
              <>
                <Tag className="h-3.5 w-3.5 text-tertiary" />
                <span className="text-secondary">Labels</span>
              </>
            )}
          </span>
        }
        options={labels.map((l) => ({
          value: l.id,
          query: l.name,
          content: (
            <span className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 flex-shrink-0 rounded-full" style={{ backgroundColor: l.color }} />
              {l.name}
            </span>
          ),
        }))}
        noResultsMessage="No labels"
      />
    </div>
  );
});
