import { useState } from "react";
import Link from "next/link";
// plane imports
import type { TQaRunSummary } from "@plane/types";
// services
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { qaService } from "@/services/qa.service";
// local imports
import { QaResultBar } from "./common";
import { qaPath } from "./constants";
import { qaToastError } from "./helpers";

type Props = {
  workspaceSlug: string;
  projectId: string;
  summary: TQaRunSummary | undefined;
  nameOf: (id: string | null | undefined) => string;
  canEdit: boolean;
  onRemarkSaved: () => void;
  /** the run the table shows: its services' QAs can be changed here */
  runId?: string;
  /** may change who tests each service (edit on Test runs, and the run not closed) */
  canAssign?: boolean;
  /** who may be picked (the tracker's teamspace members in the project) */
  memberIds?: string[];
  onAssigned?: () => void;
};

const NUMBER_COLUMNS: {
  key: "total" | "executed" | "passed" | "failed" | "blocked" | "not_applicable" | "deferred" | "not_run";
  label: string;
  tone?: string;
}[] = [
  { key: "total", label: "Total" },
  { key: "executed", label: "Executed" },
  { key: "passed", label: "Passed + Pass/remark", tone: "text-success-primary" },
  { key: "failed", label: "Failed", tone: "text-danger-primary" },
  { key: "blocked", label: "Blocked", tone: "text-warning-primary" },
  { key: "not_applicable", label: "N/A" },
  { key: "deferred", label: "Deferred" },
  { key: "not_run", label: "Not started" },
];

function RemarkCell(props: { value: string; canEdit: boolean; onSave: (value: string) => Promise<void> }) {
  const [value, setValue] = useState(props.value);
  const [focused, setFocused] = useState(false);
  if (!props.canEdit) return <span className="text-secondary">{props.value}</span>;
  return (
    <input
      className="w-full min-w-[140px] rounded border border-transparent bg-transparent px-1.5 py-0.5 text-12 text-secondary hover:border-subtle focus:border-accent-strong focus:outline-none"
      value={focused ? value : props.value}
      placeholder="Add a remark"
      aria-label="Remark"
      onFocus={() => {
        setValue(props.value);
        setFocused(true);
      }}
      onChange={(e) => setValue(e.target.value)}
      onBlur={() => {
        setFocused(false);
        if (value !== props.value) void props.onSave(value);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter") (e.target as HTMLInputElement).blur();
      }}
    />
  );
}

/** The Overall_Tracker: one row per service with its totals, remark and QA, and the module's totals. */
export function QaTrackerTable(props: Props) {
  const { workspaceSlug, projectId, summary, nameOf, canEdit, onRemarkSaved, runId, canAssign, memberIds } = props;
  /** Give a service's cases in the run to these QAs, split in case order. */
  const assign = async (serviceId: string, qaIds: string[]) => {
    if (!runId) return;
    try {
      await qaService.updateRun(workspaceSlug, projectId, runId, {
        services: [{ service_id: serviceId, assigned_qa_ids: qaIds }],
      });
      props.onAssigned?.();
    } catch (error) {
      qaToastError(error, "Not assigned");
    }
  };
  const saveRemark = async (serviceId: string, remark: string) => {
    try {
      await qaService.updateService(workspaceSlug, projectId, serviceId, { remark });
      onRemarkSaved();
    } catch (error) {
      qaToastError(error);
    }
  };
  return (
    <section className="overflow-x-auto rounded-lg border border-subtle" aria-label="Overall tracker">
      <h2 className="border-b border-subtle px-4 py-3 text-14 font-semibold text-primary">Overall tracker</h2>
      <table className="w-full min-w-[1080px] border-collapse text-13">
        <thead>
          <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
            <th className="px-3 py-2">S/N</th>
            <th className="px-3 py-2">Service</th>
            {NUMBER_COLUMNS.map((c) => (
              <th key={c.key} className="px-2 py-2 text-right">
                {c.label}
              </th>
            ))}
            <th className="w-32 px-3 py-2">Progress</th>
            <th className="px-3 py-2">Remark</th>
            <th className="px-3 py-2">Assigned QA</th>
          </tr>
        </thead>
        <tbody>
          {summary?.services.map((s, i) => (
            <tr key={s.service_id} className="border-t border-subtle">
              <td className="px-3 py-1.5 text-12 text-tertiary">{i + 1}</td>
              <td className="px-3 py-1.5">
                <Link
                  className="text-primary hover:underline"
                  href={`${qaPath(workspaceSlug, projectId, "cases")}?service=${s.service_id}`}
                >
                  {s.name}
                </Link>
              </td>
              {NUMBER_COLUMNS.map((c) => (
                <td key={c.key} className={`px-2 py-1.5 text-right ${s[c.key] ? (c.tone ?? "") : "text-tertiary"}`}>
                  {s[c.key].toLocaleString()}
                </td>
              ))}
              <td className="px-3 py-1.5">
                <QaResultBar counts={s} />
              </td>
              <td className="px-3 py-1.5">
                <RemarkCell value={s.remark} canEdit={canEdit} onSave={(remark) => saveRemark(s.service_id, remark)} />
              </td>
              <td className="px-3 py-1 text-12 text-secondary">
                {canAssign && runId ? (
                  <div className="w-56">
                    <MemberDropdown
                      projectId={projectId}
                      memberIds={memberIds}
                      multiple
                      value={s.qa_ids}
                      onChange={(ids: string[]) => void assign(s.service_id, ids)}
                      buttonVariant="transparent-with-text"
                      buttonClassName="w-full justify-start"
                      buttonContainerClassName="w-full"
                      placeholder="No QA yet"
                      showUserDetails
                    />
                  </div>
                ) : s.qa_ids.length ? (
                  s.qa_ids.map((id) => nameOf(id)).join(", ")
                ) : (
                  "—"
                )}
              </td>
            </tr>
          ))}
        </tbody>
        {summary && (
          <tfoot>
            <tr className="border-t border-subtle bg-layer-1 font-semibold">
              <td className="px-3 py-2" colSpan={2}>
                Total
              </td>
              {NUMBER_COLUMNS.map((c) => (
                <td key={c.key} className="px-2 py-2 text-right text-primary">
                  {summary.totals[c.key].toLocaleString()}
                </td>
              ))}
              <td className="px-3 py-2" colSpan={3} />
            </tr>
          </tfoot>
        )}
      </table>
    </section>
  );
}
