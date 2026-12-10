import { useMemo, useState } from "react";
import { Check, ChevronDown, ChevronRight, ListFilter, Search, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// components
import { FiltersDropdown } from "@/components/issues/issue-layouts/filters/header/helpers/dropdown";

export type TQaFilterOption = { value: string; label: string; color?: string };
export type TQaFilterGroup = { key: string; label: string; icon: LucideIcon; options: TQaFilterOption[] };
/** the chosen values of each group; a group with none chosen does not filter */
export type TQaFilterValue = Record<string, string[]>;

type Props = {
  groups: TQaFilterGroup[];
  value: TQaFilterValue;
  onChange: (value: TQaFilterValue) => void;
};

const count = (value: TQaFilterValue) => Object.values(value).reduce((n, list) => n + list.length, 0);

/** The QA filter button: a searchable list of filters, each opening its values, as in Work items. */
export function QaFilterMenu(props: Props) {
  const { groups, value, onChange } = props;
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const term = search.trim().toLowerCase();

  const visible = useMemo(
    () =>
      groups
        .map((group) => ({
          ...group,
          options: term
            ? group.options.filter(
                (o) => o.label.toLowerCase().includes(term) || group.label.toLowerCase().includes(term)
              )
            : group.options,
        }))
        .filter((group) => group.options.length),
    [groups, term]
  );

  const toggle = (group: string, option: string) => {
    const current = value[group] ?? [];
    onChange({
      ...value,
      [group]: current.includes(option) ? current.filter((v) => v !== option) : [...current, option],
    });
  };

  const applied = count(value);

  return (
    <FiltersDropdown
      title="Filters"
      placement="bottom-start"
      isFiltersApplied={applied > 0}
      menuButton={
        <span
          className={cn(
            "relative flex h-8 items-center gap-2 rounded-md border bg-surface-1 px-2.5 text-13",
            applied
              ? "border-accent-strong text-accent-primary"
              : "border-subtle text-primary hover:bg-layer-transparent-hover"
          )}
        >
          <ListFilter className="h-3.5 w-3.5 text-secondary" />
          Filters
          {applied > 0 && (
            <span className="rounded-full bg-accent-primary px-1.5 text-10 text-on-color">{applied}</span>
          )}
        </span>
      }
    >
      <div className="border-b border-subtle p-2">
        <div className="flex items-center gap-1.5 rounded-md border border-subtle bg-layer-1 px-2 py-1">
          <Search className="h-3.5 w-3.5 text-tertiary" />
          <input
            className="w-full bg-transparent text-13 text-primary outline-none placeholder:text-placeholder"
            placeholder="Search"
            value={search}
            aria-label="Search filters"
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>
      <div className="overflow-y-auto p-1">
        {visible.map((group) => {
          const Icon = group.icon;
          const expanded = !!term || !!open[group.key];
          const chosen = value[group.key] ?? [];
          return (
            <div key={group.key}>
              <button
                type="button"
                onClick={() => setOpen((o) => ({ ...o, [group.key]: !o[group.key] }))}
                className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-13 text-secondary hover:bg-layer-transparent-hover hover:text-primary"
                aria-expanded={expanded}
              >
                <Icon className="h-4 w-4 flex-shrink-0" />
                <span className="flex-1">{group.label}</span>
                {chosen.length > 0 && <span className="text-11 text-accent-primary">{chosen.length}</span>}
                {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              </button>
              {expanded && (
                <div className="mb-1 ml-6">
                  {group.options.map((option) => {
                    const on = chosen.includes(option.value);
                    return (
                      <button
                        key={option.value}
                        type="button"
                        role="menuitemcheckbox"
                        aria-checked={on}
                        onClick={() => toggle(group.key, option.value)}
                        className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-13 text-primary hover:bg-layer-transparent-hover"
                      >
                        <span
                          className={cn(
                            "grid h-3.5 w-3.5 flex-shrink-0 place-items-center rounded-sm border",
                            on ? "border-accent-strong bg-accent-primary text-on-color" : "border-strong"
                          )}
                        >
                          {on && <Check className="h-2.5 w-2.5" />}
                        </span>
                        {option.color && (
                          <span
                            className="h-2 w-2 flex-shrink-0 rounded-full"
                            style={{ backgroundColor: option.color }}
                          />
                        )}
                        <span className="truncate">{option.label}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
        {!visible.length && <p className="px-2 py-3 text-center text-12 text-tertiary">No matches.</p>}
      </div>
    </FiltersDropdown>
  );
}

/** The chosen filters as chips under the toolbar, each removable, with Clear all. */
export function QaAppliedFilters(props: Props) {
  const { groups, value, onChange } = props;
  const active = groups.filter((g) => (value[g.key] ?? []).length);
  if (!active.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {active.map((group) => (
        <span
          key={group.key}
          className="flex flex-wrap items-center gap-1 rounded-md border border-subtle px-2 py-0.5 text-12"
        >
          <span className="text-tertiary">{group.label}:</span>
          {(value[group.key] ?? []).map((v) => {
            const option = group.options.find((o) => o.value === v);
            return (
              <span key={v} className="flex items-center gap-1 rounded bg-layer-1 py-0.5 pr-0.5 pl-1.5 text-primary">
                {option?.color && <span className="h-2 w-2 rounded-full" style={{ backgroundColor: option.color }} />}
                {option?.label ?? v}
                <button
                  type="button"
                  aria-label={`Remove ${option?.label ?? v}`}
                  onClick={() => onChange({ ...value, [group.key]: (value[group.key] ?? []).filter((x) => x !== v) })}
                  className="grid h-4 w-4 place-items-center rounded text-tertiary hover:text-primary"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            );
          })}
        </span>
      ))}
      <button type="button" onClick={() => onChange({})} className="text-12 text-accent-primary hover:underline">
        Clear all
      </button>
    </div>
  );
}

/** Whether a row passes the filters: values maps a group key to the row's value(s); groups it lacks are skipped. */
export const passesFilters = (value: TQaFilterValue, values: Record<string, string | string[] | undefined>) =>
  Object.entries(value).every(([group, chosen]) => {
    if (!chosen.length || !(group in values)) return true;
    const own = values[group];
    const list = Array.isArray(own) ? (own.length ? own : ["none"]) : [own || "none"];
    return list.some((v) => chosen.includes(v));
  });
