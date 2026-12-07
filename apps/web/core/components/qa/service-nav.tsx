import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { Layers, PanelLeftClose, Pencil, Search, Trash2 } from "lucide-react";
// plane imports
import type { TQaService } from "@plane/types";
import { Avatar, CustomMenu } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// local imports
import { QaResultBar } from "./common";

const pct = (part: number, whole: number) => (whole ? Math.round((part * 100) / whole) : 0);

/** How much of a service is tested, as a small ring with the share in it. */
function ProgressRing(props: { value: number; tone: string }) {
  const r = 13;
  const circumference = 2 * Math.PI * r;
  return (
    <span className="relative grid h-9 w-9 flex-shrink-0 place-items-center">
      <svg viewBox="0 0 32 32" className="absolute inset-0 h-full w-full -rotate-90" aria-hidden>
        <circle
          cx="16"
          cy="16"
          r={r}
          fill="none"
          strokeWidth="3"
          stroke="currentColor"
          className="text-tertiary opacity-20"
        />
        <circle
          cx="16"
          cy="16"
          r={r}
          fill="none"
          strokeWidth="3"
          strokeLinecap="round"
          stroke="currentColor"
          className={props.tone}
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - props.value / 100)}
        />
      </svg>
      <span className="text-10 font-semibold text-secondary tabular-nums">{props.value}</span>
    </span>
  );
}

/**
 * Test cases → the services of the module: each with how much is tested in the chosen run (ring and bar), its
 * QAs and pass rate. Searchable; the chosen one is marked.
 */
export const QaServiceNav = observer(function QaServiceNav(props: {
  services: TQaService[];
  selectedId: string | undefined;
  onSelect: (id: string) => void;
  onCollapse: () => void;
  nameOf: (id: string | null | undefined) => string;
  hasRun: boolean;
  /** rename or delete a service (those who may edit test cases) */
  onRename?: (service: TQaService) => void;
  onDelete?: (service: TQaService) => void;
}) {
  const { services, selectedId, onSelect, onCollapse, nameOf, hasRun, onRename, onDelete } = props;
  const { getUserDetails } = useMember();
  const [search, setSearch] = useState("");
  const term = search.trim().toLowerCase();
  const shown = useMemo(
    () => (term ? services.filter((s) => s.name.toLowerCase().includes(term)) : services),
    [services, term]
  );
  const totals = services.reduce(
    (sum, s) => ({
      total: sum.total + (s.counts?.total ?? s.case_count ?? 0),
      executed: sum.executed + (s.counts?.executed ?? 0),
    }),
    { total: 0, executed: 0 }
  );

  return (
    <aside className="flex flex-shrink-0 flex-col border-b border-subtle bg-surface-1 lg:w-72 lg:border-r lg:border-b-0">
      <div className="flex flex-col gap-2.5 border-b border-subtle px-3 pt-3 pb-3">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-tertiary" />
          <span className="text-13 font-semibold text-primary">Services</span>
          <span className="rounded-full bg-layer-2 px-1.5 text-11 font-medium text-secondary tabular-nums">
            {services.length}
          </span>
          <button
            type="button"
            onClick={onCollapse}
            className="ml-auto grid h-7 w-7 place-items-center rounded-md text-tertiary hover:bg-layer-1 hover:text-primary"
            aria-label="Collapse services"
            title="Collapse"
          >
            <PanelLeftClose className="h-3.5 w-3.5" />
          </button>
        </div>
        {hasRun && (
          <div className="flex flex-col gap-1">
            <div className="flex justify-between text-11 text-tertiary">
              <span>Tested in this run</span>
              <span className="font-medium text-secondary tabular-nums">
                {totals.executed.toLocaleString()} / {totals.total.toLocaleString()}
              </span>
            </div>
            <span className="h-1.5 overflow-hidden rounded-full bg-layer-3">
              <span
                className="block h-full rounded-full bg-accent-primary"
                style={{ width: `${pct(totals.executed, totals.total)}%` }}
              />
            </span>
          </div>
        )}
        {services.length > 6 && (
          <label className="flex items-center gap-2 rounded-md border border-subtle bg-layer-1 px-2 py-1.5">
            <Search className="h-3.5 w-3.5 text-tertiary" />
            <input
              className="w-full bg-transparent text-12 text-primary outline-none placeholder:text-placeholder"
              placeholder="Find a service"
              value={search}
              aria-label="Find a service"
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
        )}
      </div>

      <ul className="flex flex-col gap-0.5 overflow-y-auto p-2">
        {shown.map((s) => {
          const c = s.counts;
          const total = c?.total ?? s.case_count ?? 0;
          // a service with cases that are not in the chosen run
          const outOfRun = hasRun && !c?.total && !!s.case_count;
          const tested = pct(c?.executed ?? 0, total);
          const passRate = c && c.executed ? pct(c.passed, c.executed) : null;
          const active = s.id === selectedId;
          const qas = s.qa_ids ?? [];
          return (
            <li key={s.id} className="group/row relative">
              <button
                type="button"
                onClick={() => onSelect(s.id)}
                aria-current={active ? "true" : undefined}
                className={cn(
                  "group relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left transition-colors",
                  active ? "bg-accent-primary/10" : "hover:bg-layer-1"
                )}
              >
                {active && <span className="absolute top-2 bottom-2 left-0 w-0.5 rounded-full bg-accent-primary" />}
                {hasRun ? (
                  <ProgressRing
                    value={tested}
                    tone={
                      c?.failed
                        ? "text-danger-primary"
                        : tested === 100
                          ? "text-success-primary"
                          : "text-accent-primary"
                    }
                  />
                ) : (
                  <span className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg bg-layer-2 text-11 font-semibold text-secondary">
                    {s.name.slice(0, 2).toUpperCase()}
                  </span>
                )}
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="flex items-center gap-2">
                    <span
                      className={cn(
                        "min-w-0 flex-1 truncate text-13",
                        active ? "font-semibold text-primary" : "text-primary"
                      )}
                    >
                      {s.name}
                    </span>
                    <span className="text-11 text-tertiary tabular-nums">
                      {outOfRun
                        ? `${s.case_count} · not in run`
                        : hasRun
                          ? `${(c?.executed ?? 0).toLocaleString()}/${total.toLocaleString()}`
                          : total}
                    </span>
                  </span>
                  {c && <QaResultBar counts={c} className="h-1" />}
                  {(qas.length > 0 || passRate !== null) && (
                    <span className="flex items-center gap-1.5">
                      {qas.length > 0 && (
                        <>
                          <span className="flex -space-x-1.5">
                            {qas.slice(0, 3).map((id) => {
                              const person = getUserDetails(id);
                              return (
                                <span key={id} className="ring-surface-1 rounded-full ring-2" title={nameOf(id)}>
                                  <Avatar
                                    name={person?.display_name}
                                    src={person?.avatar_url ? getFileURL(person.avatar_url) : undefined}
                                    size="sm"
                                  />
                                </span>
                              );
                            })}
                          </span>
                          <span className="min-w-0 flex-1 truncate text-11 text-tertiary">
                            {qas.length === 1 ? nameOf(qas[0]) : `${qas.length} QAs`}
                          </span>
                        </>
                      )}
                      {passRate !== null && (
                        <span
                          className={cn(
                            "ml-auto rounded px-1.5 text-10 font-semibold tabular-nums",
                            passRate >= 90
                              ? "bg-success-subtle text-success-primary"
                              : passRate >= 70
                                ? "bg-warning-subtle text-warning-primary"
                                : "bg-danger-subtle text-danger-primary"
                          )}
                          title="Pass rate (passed out of tested)"
                        >
                          {passRate}%
                        </span>
                      )}
                    </span>
                  )}
                </span>
              </button>
              {(onRename || onDelete) && (
                <div className="absolute top-1.5 right-1.5 opacity-0 group-hover/row:opacity-100 focus-within:opacity-100">
                  <CustomMenu
                    ellipsis
                    placement="bottom-end"
                    closeOnSelect
                    buttonClassName="h-6 w-6 rounded bg-surface-1"
                  >
                    {onRename && (
                      <CustomMenu.MenuItem onClick={() => onRename(s)}>
                        <span className="flex items-center gap-2">
                          <Pencil className="h-3.5 w-3.5" /> Rename
                        </span>
                      </CustomMenu.MenuItem>
                    )}
                    {onDelete && (
                      <CustomMenu.MenuItem onClick={() => onDelete(s)}>
                        <span className="flex items-center gap-2 text-danger-primary">
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </span>
                      </CustomMenu.MenuItem>
                    )}
                  </CustomMenu>
                </div>
              )}
            </li>
          );
        })}
        {!shown.length && <li className="px-3 py-6 text-center text-12 text-tertiary">No service matches.</li>}
      </ul>
    </aside>
  );
});
