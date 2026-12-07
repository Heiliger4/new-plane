import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ChevronDown, ChevronRight, Flag, MoreHorizontal, Plus } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanDeliverable, TPlanPhase, TProjectPlan } from "@plane/types";
import { AlertModalCore, CustomMenu, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// local imports
import { PlanDeliverableModal } from "../deliverable-modal";
import {
  HealthChip,
  PlanProgress,
  StatusChip,
  getPlanErrorMessage,
  planKey,
  planService,
  shortDate,
  useMemberName,
} from "../helpers";
import { PlanPhaseModal } from "./phase-modal";
import { PlanTimeline } from "./timeline";

type Props = { workspaceSlug: string; projectId: string };

function Stat(props: { label: string; value: string | number; note?: string; tone?: "danger" }) {
  return (
    <div className="min-w-32 flex-1 rounded-md border border-subtle bg-layer-1 px-4 py-3">
      <div className="text-12 text-tertiary">{props.label}</div>
      <div className={cn("text-20 font-semibold text-primary", { "text-danger-primary": props.tone === "danger" })}>
        {props.value}
      </div>
      {props.note && <div className="text-11 text-tertiary">{props.note}</div>}
    </div>
  );
}

const phaseSummary = (rows: TPlanDeliverable[]) => {
  if (!rows.length) return { text: "No deliverables", progress: 0 };
  const done = rows.filter((row) => row.status === "completed").length;
  const late = rows.filter((row) => row.overdue_days > 0).length;
  const progress = Math.round(rows.reduce((sum, row) => sum + row.progress, 0) / rows.length);
  if (done === rows.length) return { text: `${rows.length} · all completed`, progress };
  return {
    text: [`${rows.length}`, `${done} completed`, late ? `${late} overdue` : ""].filter(Boolean).join(" · "),
    progress,
  };
};

export const ProjectPlanRoot = observer(function ProjectPlanRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
  const memberName = useMemberName();
  const [view, setView] = useState<"table" | "timeline">("table");
  const [closed, setClosed] = useState<Record<string, boolean>>({});
  const [modal, setModal] = useState<{ phaseId?: string } | null>(null);
  const [phaseModal, setPhaseModal] = useState<{ phase?: TPlanPhase } | null>(null);
  const [baselineOpen, setBaselineOpen] = useState(false);

  const {
    data: plan,
    mutate,
    error,
  } = useSWR<TProjectPlan>(planKey(projectId), () => planService.getPlan(workspaceSlug, projectId), {
    refreshInterval: 30000,
  });
  const { data: updates } = useSWR(`PLAN_UPDATES_${projectId}`, () =>
    planService.listUpdates(workspaceSlug, projectId)
  );
  const lastPublished = updates?.find((update) => update.status === "published");

  const byPhase = useMemo(() => {
    const map: Record<string, TPlanDeliverable[]> = {};
    for (const row of plan?.deliverables ?? []) (map[row.phase_id] ??= []).push(row);
    return map;
  }, [plan]);

  if (error) return <div className="p-page-x py-6 text-13 text-danger-primary">{getPlanErrorMessage(error)}</div>;
  if (!plan)
    return (
      <Loader className="space-y-3 px-page-x py-6">
        <Loader.Item height="72px" />
        <Loader.Item height="320px" />
      </Loader>
    );

  const { summary, can_edit: canEdit } = plan;
  const health = lastPublished?.health || summary.suggested_health;
  const deliverableHref = (id: string) => `/${workspaceSlug}/projects/${projectId}/plan/deliverables/${id}`;

  const run = async (action: () => Promise<unknown>, success?: string) => {
    try {
      await action();
      await mutate();
      if (success) setToast({ type: TOAST_TYPE.SUCCESS, title: "Done", message: success });
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(err) });
    }
  };

  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <PlanDeliverableModal
        isOpen={!!modal}
        onClose={() => setModal(null)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        phases={plan.phases}
        phaseId={modal?.phaseId}
        onSaved={() => void mutate()}
      />
      <PlanPhaseModal
        isOpen={!!phaseModal}
        phase={phaseModal?.phase}
        onClose={() => setPhaseModal(null)}
        onSubmit={(name) =>
          run(() =>
            phaseModal?.phase
              ? planService.updatePhase(workspaceSlug, projectId, phaseModal.phase.id, { name })
              : planService.createPhase(workspaceSlug, projectId, name)
          )
        }
      />
      <AlertModalCore
        isOpen={baselineOpen}
        handleClose={() => setBaselineOpen(false)}
        handleSubmit={() =>
          void run(() => planService.setBaseline(workspaceSlug, projectId), "Baseline set.").then(() =>
            setBaselineOpen(false)
          )
        }
        isSubmitting={false}
        variant="primary"
        title="Set the baseline?"
        content="Today's dates become the baseline. Later date changes show as slips, and new deliverables as new requirements."
        primaryButtonText={{ loading: "Setting", default: "Set baseline" }}
      />

      {/* header */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-page-x pt-5">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <h2 className="text-16 font-semibold text-primary">Implementation plan</h2>
            <HealthChip health={health} suffix={lastPublished ? shortDate(lastPublished.week_start) : "suggested"} />
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-12 text-tertiary">
            <span>{plan.baseline_at ? `Baseline ${shortDate(plan.baseline_at)}` : "No baseline"}</span>
            <span>·</span>
            <span>{plan.phases.length} phases</span>
            <span>·</span>
            <span>{summary.deliverables} deliverables</span>
            <span>·</span>
            <span className="flex items-center gap-1">
              PM
              <MemberDropdown
                showUserDetails
                projectId={projectId}
                value={plan.manager_id}
                multiple={false}
                disabled={!canEdit}
                onChange={(managerId) =>
                  void run(() =>
                    planService.setManager(workspaceSlug, projectId, managerId === plan.manager_id ? null : managerId)
                  )
                }
                buttonVariant="transparent-with-text"
                placeholder="None"
              />
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-md border border-subtle p-0.5">
            {(["table", "timeline"] as const).map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => setView(value)}
                aria-pressed={view === value}
                className={cn("rounded px-2 py-0.5 text-12 text-tertiary capitalize", {
                  "bg-layer-1 text-primary": view === value,
                })}
              >
                {value}
              </button>
            ))}
          </div>
          <Link href={`/${workspaceSlug}/projects/${projectId}/plan/updates`}>
            <Button variant="secondary" size="sm">
              Status updates
            </Button>
          </Link>
          {canEdit && (
            <>
              <Button variant="secondary" size="sm" prependIcon={<Flag />} onClick={() => setBaselineOpen(true)}>
                {plan.baseline_at ? "Re-baseline" : "Set baseline"}
              </Button>
              <Button variant="primary" size="sm" prependIcon={<Plus />} onClick={() => setModal({})}>
                Add deliverable
              </Button>
            </>
          )}
        </div>
      </div>

      {/* totals */}
      <div className="flex flex-wrap gap-3 px-page-x py-4">
        <Stat label="Overall" value={`${summary.progress}%`} />
        <Stat label="Completed" value={summary.completed} note={`of ${summary.deliverables}`} />
        <Stat
          label="In progress"
          value={summary.in_progress}
          note={summary.pending ? `${summary.pending} waiting outside` : undefined}
        />
        <Stat
          label="Overdue"
          value={summary.overdue}
          note={summary.overdue ? `longest: +${summary.longest_overdue_days} days` : undefined}
          tone={summary.overdue ? "danger" : undefined}
        />
        <Stat label="New requirements" value={summary.new_requirements} note="after the baseline" />
      </div>

      {view === "timeline" ? (
        <PlanTimeline plan={plan} deliverableHref={deliverableHref} />
      ) : (
        <div className="px-page-x pb-8">
          <div className="overflow-x-auto rounded-md border border-subtle">
            <table className="w-full min-w-[900px] text-13">
              <thead>
                <tr className="border-b border-subtle bg-layer-1 text-left text-12 text-tertiary">
                  <th className="px-3 py-2 font-medium">Deliverable</th>
                  <th className="w-36 px-3 py-2 font-medium">Owner</th>
                  <th className="w-32 px-3 py-2 font-medium">Due</th>
                  <th className="w-32 px-3 py-2 font-medium">Progress</th>
                  <th className="w-28 px-3 py-2 font-medium">Status</th>
                  <th className="w-64 px-3 py-2 font-medium">Latest remark</th>
                </tr>
              </thead>
              {plan.phases.map((phase) => {
                const rows = byPhase[phase.id] ?? [];
                const info = phaseSummary(rows);
                const isClosed = closed[phase.id] ?? (rows.length > 0 && info.progress === 100);
                return (
                  <tbody key={phase.id} className="border-b border-subtle last:border-b-0">
                    <tr className="bg-layer-1/50">
                      <td colSpan={6} className="px-3 py-2">
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            className="flex flex-grow items-center gap-2 text-left"
                            onClick={() => setClosed({ ...closed, [phase.id]: !isClosed })}
                            aria-expanded={!isClosed}
                          >
                            {isClosed ? (
                              <ChevronRight className="h-3.5 w-3.5 text-tertiary" />
                            ) : (
                              <ChevronDown className="h-3.5 w-3.5 text-tertiary" />
                            )}
                            <span className="font-medium text-primary">{phase.name}</span>
                            <span className="text-12 text-tertiary">{info.text}</span>
                          </button>
                          {rows.length > 0 && (
                            <PlanProgress
                              value={info.progress}
                              status={info.progress === 100 ? "completed" : "in_progress"}
                            />
                          )}
                          {canEdit && (
                            <CustomMenu
                              ellipsis={false}
                              customButton={<MoreHorizontal className="h-4 w-4 text-tertiary" />}
                              placement="bottom-end"
                            >
                              <CustomMenu.MenuItem onClick={() => setModal({ phaseId: phase.id })}>
                                Add deliverable
                              </CustomMenu.MenuItem>
                              <CustomMenu.MenuItem onClick={() => setPhaseModal({ phase })}>Rename</CustomMenu.MenuItem>
                              <CustomMenu.MenuItem
                                onClick={() =>
                                  void run(() => planService.deletePhase(workspaceSlug, projectId, phase.id))
                                }
                              >
                                Delete
                              </CustomMenu.MenuItem>
                            </CustomMenu>
                          )}
                        </div>
                      </td>
                    </tr>
                    {!isClosed &&
                      rows.map((row) => (
                        <tr key={row.id} className="border-t border-subtle hover:bg-layer-1">
                          <td className="px-3 py-2 pl-8">
                            <Link href={deliverableHref(row.id)} className="font-medium text-primary hover:underline">
                              {row.name}
                            </Link>
                            <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-11 text-tertiary">
                              {row.is_manual ? (
                                <span>manual</span>
                              ) : (
                                <span>
                                  {(row.scope ?? []).map((entry) => entry.name).join(" + ") || "No scope yet"}
                                  {" · "}
                                  {row.items_done}/{row.items_total} done
                                </span>
                              )}
                              {row.added_after_baseline && (
                                <span className="rounded bg-accent-subtle px-1 text-accent-primary">
                                  New requirement
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-2 text-secondary">{memberName(row.owner_id) || "—"}</td>
                          <td className="px-3 py-2">
                            <div className={cn("text-secondary", { "text-danger-primary": row.overdue_days > 0 })}>
                              {row.due_date ? shortDate(row.due_date) : "No date"}
                            </div>
                            {(row.overdue_days > 0 || row.slip_days > 0) && (
                              <div className="text-11 text-danger-primary">
                                {row.overdue_days > 0 ? `+${row.overdue_days} days` : `slipped ${row.slip_days} days`}
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            <PlanProgress value={row.progress} status={row.status} />
                          </td>
                          <td className="px-3 py-2">
                            <StatusChip status={row.status} />
                          </td>
                          <td className="px-3 py-2 text-12 text-secondary">
                            <span className="line-clamp-2">{row.pending_reason || row.latest_remark || ""}</span>
                          </td>
                        </tr>
                      ))}
                    {!isClosed && rows.length === 0 && canEdit && (
                      <tr className="border-t border-subtle">
                        <td colSpan={6} className="px-3 py-2 pl-8">
                          <button
                            type="button"
                            className="flex items-center gap-1 text-12 text-tertiary hover:text-primary"
                            onClick={() => setModal({ phaseId: phase.id })}
                          >
                            <Plus className="h-3 w-3" /> Add deliverable
                          </button>
                        </td>
                      </tr>
                    )}
                  </tbody>
                );
              })}
            </table>
          </div>
          <div className="mt-3 flex items-center justify-between text-12 text-tertiary">
            {canEdit ? (
              <button
                type="button"
                className="flex items-center gap-1 hover:text-primary"
                onClick={() => setPhaseModal({})}
              >
                <Plus className="h-3 w-3" /> Add phase
              </button>
            ) : (
              <span />
            )}
            <span>Progress comes from each deliverable's scope. Manual rows are set by their owner.</span>
          </div>
        </div>
      )}
    </div>
  );
});
