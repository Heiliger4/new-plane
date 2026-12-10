import { useMemo, useState } from "react";
import useSWR from "swr";
import { Search } from "lucide-react";
// plane imports
import type { TQaService, TQaTestCase } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass } from "./helpers";
import { QaSelect } from "./select";

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** the module's services */
  services: TQaService[];
  serviceId: string;
  onServiceChange: (serviceId: string) => void;
  caseIds: string[];
  onCasesChange: (caseIds: string[]) => void;
  error?: React.ReactNode;
};

type Group = { id: string; name: string; cases: TQaTestCase[] };

function Check(props: { checked: boolean; partly?: boolean; onChange: (checked: boolean) => void; label: string }) {
  return (
    <input
      type="checkbox"
      className="size-3.5 flex-shrink-0 accent-[var(--color-accent-primary,#A03A43)]"
      checked={props.checked}
      ref={(element) => {
        if (element) element.indeterminate = !!props.partly && !props.checked;
      }}
      aria-label={props.label}
      onChange={(event) => props.onChange(event.target.checked)}
    />
  );
}

/**
 * Add to defect: the service the defect is in, and the test cases it breaks, as a checklist grouped by section
 * (search, and one box per section to check all of its cases).
 */
export function WorkItemCasePicker(props: Props) {
  const { workspaceSlug, projectId, services, serviceId, caseIds, onCasesChange } = props;
  const [query, setQuery] = useState("");
  const { data: cases, isLoading } = useSWR(serviceId ? `QA_PICK_CASES_${serviceId}` : null, () =>
    qaService.listCases(workspaceSlug, projectId, serviceId)
  );
  const service = services.find((s) => s.id === serviceId);
  const chosen = useMemo(() => new Set(caseIds), [caseIds]);

  const groups = useMemo<Group[]>(() => {
    const words = query.trim().toLowerCase();
    const shown = (cases ?? []).filter(
      (c) => !words || c.title.toLowerCase().includes(words) || c.key.toLowerCase().includes(words)
    );
    const sections = [...(service?.sections ?? [])].map((section) => ({
      id: section.id,
      name: section.name,
      cases: shown.filter((c) => c.section_id === section.id),
    }));
    const loose = shown.filter((c) => !c.section_id || !sections.some((section) => section.id === c.section_id));
    return [...sections, { id: "", name: sections.length ? "Other" : "Test cases", cases: loose }].filter(
      (group) => group.cases.length
    );
  }, [cases, query, service]);

  const setMany = (ids: string[], on: boolean) => {
    const next = new Set(chosen);
    for (const id of ids) {
      if (on) next.add(id);
      else next.delete(id);
    }
    onCasesChange([...next]);
  };

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-subtle p-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
        <div>
          <span className="mb-1 block text-12 font-medium text-secondary">Service</span>
          <QaSelect
            ariaLabel="Service"
            value={serviceId}
            placeholder={services.length ? "Choose…" : "No services"}
            disabled={!services.length}
            onChange={props.onServiceChange}
            options={services.map((s) => ({
              value: s.id,
              label: s.name,
              hint: s.case_count != null ? `${s.case_count} cases` : undefined,
            }))}
          />
        </div>
        {serviceId && <span className="pb-1.5 text-12 text-secondary">{caseIds.length} selected</span>}
      </div>

      {serviceId && (
        <>
          <label className="relative block">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-tertiary" />
            <input
              className={cn(inputClass, "pl-8")}
              placeholder="Search"
              aria-label="Search test cases"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <div className="max-h-72 overflow-y-auto rounded-md border border-subtle">
            {isLoading ? (
              <Loader className="space-y-2 p-2">
                <Loader.Item height="28px" />
                <Loader.Item height="28px" />
                <Loader.Item height="28px" />
              </Loader>
            ) : !groups.length ? (
              <p className="p-3 text-12 text-tertiary">{query ? "No matches" : "No test cases"}</p>
            ) : (
              groups.map((group) => {
                const ids = group.cases.map((c) => c.id);
                const count = ids.filter((id) => chosen.has(id)).length;
                return (
                  <div key={group.id || "none"} className="border-b border-subtle last:border-b-0">
                    <label className="sticky top-0 flex cursor-pointer items-center gap-2 bg-layer-1 px-3 py-1.5 text-12 font-medium text-secondary">
                      <Check
                        checked={count === ids.length}
                        partly={count > 0}
                        onChange={(on) => setMany(ids, on)}
                        label={`All of ${group.name}`}
                      />
                      <span className="min-w-0 flex-1 truncate">{group.name}</span>
                      <span className="text-11 text-tertiary">
                        {count}/{ids.length}
                      </span>
                    </label>
                    {group.cases.map((c) => (
                      <label
                        key={c.id}
                        className="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-13 text-primary hover:bg-layer-1"
                      >
                        <Check checked={chosen.has(c.id)} onChange={(on) => setMany([c.id], on)} label={c.key} />
                        <span className="w-14 flex-shrink-0 text-12 text-tertiary">{c.key}</span>
                        <span className="min-w-0 flex-1 truncate">{c.title}</span>
                      </label>
                    ))}
                  </div>
                );
              })
            )}
          </div>
        </>
      )}
      {props.error}
    </div>
  );
}
