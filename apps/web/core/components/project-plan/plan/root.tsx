import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ChevronDown, ChevronRight, Flag, MessageSquare, MoreHorizontal, Plus } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import type { TPlanDeliverable, TPlanPhase, TProjectPlan } from "@plane/types";
import { AlertModalCore, CustomMenu, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
// local imports
import { PlanDeliverableModal } from "../deliverable-modal";
import {
  HealthChip,
  PlanProgress,
  ProgressRing,
  StatusChip,
  getPlanErrorMessage,
  planKey,
  planService,
  shortDate,
} from "../helpers";
import { PlanManagers, ZoomAvatar } from "./plan-managers";
import { PlanPhaseModal } from "./phase-modal";
import { PlanTimeline } from "./timeline";

type Props = { workspaceSlug: string; projectId: string };

/** One figure in the totals strip; its detail shows on hover. */
function Stat(props: { value: string | number; label: string; title?: string; tone?: "danger" }) {
  return (
    <div title={props.title} className="flex items-baseline gap-1.5 px-4 py-2 first:pl-0">
      <span
        className={cn("text-16 font-semibold text-primary tabular-nums", {
          "text-danger-primary": props.tone === "danger",
        })}
      >
        {props.value}
      </span>
      <span className="text-12 text-tertiary">{props.label}</span>
    </div>
  );
}

const phaseSummary = (rows: TPlanDeliverable[]) => ({
  done: rows.filter((row) => row.status === "completed").length,
  late: rows.filter((row) => row.overdue_days > 0).length,
  progress: rows.length ? Math.round(rows.reduce((sum, row) => sum + row.progress, 0) / rows.length) : 0,
});

export const ProjectPlanRoot = observer(function ProjectPlanRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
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
              <PlanManagers workspaceSlug={workspaceSlug} projectId={projectId} managerIds={plan.manager_ids} />
            </span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex h-7 items-center rounded-md border border-subtle p-0.5">
            {(["table", "timeline"] as const).map((value) => (
              <button
                key={value}
                type="button"
                onClick={() => setView(value)}
                aria-pressed={view === value}
                className={cn("h-full rounded px-2 text-12 text-tertiary capitalize", {
                  "bg-layer-1 text-primary": view === value,
                })}
              >
                {value}
              </button>
            ))}
          </div>
          <Link href={`/${workspaceSlug}/projects/${projectId}/plan/updates`} className="flex">
            <Button variant="secondary" size="sm" className="h-7">
              Updates
            </Button>
          </Link>
          {canEdit && (
            <>
              <Tooltip tooltipContent={plan.baseline_at ? "Re-baseline" : "Set baseline"} position="bottom">
                <Button
                  variant="secondary"
                  size="sm"
                  aria-label={plan.baseline_at ? "Re-baseline" : "Set baseline"}
                  className="h-7 w-7 justify-center px-0"
                  onClick={() => setBaselineOpen(true)}
                >
                  <Flag className="size-3.5" />
                </Button>
              </Tooltip>
              <Button variant="primary" size="sm" className="h-7" prependIcon={<Plus />} onClick={() => setModal({})}>
                Deliverable
              </Button>
            </>
          )}
        </div>
      </div>

      {/* totals */}
      <div className="px-page-x">
        <div className="mt-4 mb-3 flex flex-wrap items-center divide-x divide-subtle border-b border-subtle pb-3">
          <Stat value={`${summary.progress}%`} label="overall" />
          <Stat value={`${summary.completed}/${summary.deliverables}`} label="done" />
          <Stat
            value={summary.in_progress}
            label="in progress"
            title={summary.pending ? `${summary.pending} waiting outside` : undefined}
          />
          <Stat
            value={summary.overdue}
            label="overdue"
            title={summary.overdue ? `Longest +${summary.longest_overdue_days}d` : undefined}
            tone={summary.overdue ? "danger" : undefined}
          />
          <Stat value={summary.new_requirements} label="new" title="Added after the baseline" />
        </div>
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
                  <th className="w-20 px-3 py-2 font-medium">Owner</th>
                  <th className="w-28 px-3 py-2 font-medium">Due</th>
                  <th className="w-32 px-3 py-2 font-medium">Progress</th>
                  <th className="w-36 px-3 py-2 font-medium">Status</th>
                  <th className="w-10 px-3 py-2" aria-label="Remark" />
                </tr>
              </thead>
              {plan.phases.map((phase) => {
                const rows = byPhase[phase.id] ?? [];
                const info = phaseSummary(rows);
                const isClosed = closed[phase.id] ?? (rows.length > 0 && info.progress === 100);
                return (
                  <tbody key={phase.id} className="border-b border-subtle last:border-b-0">
                    <tr className="bg-layer-1/50">
                      <td colSpan={6} className="px-3 py-1.5">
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
                            <ProgressRing value={info.progress} />
                            <span className="font-medium text-primary">{phase.name}</span>
                            <span className="text-12 text-tertiary tabular-nums">
                              {info.done}/{rows.length}
                            </span>
                            {info.late > 0 && <span className="text-12 text-danger-primary">{info.late} late</span>}
                          </button>
                          {rows.length > 0 && (
                            <span className="text-12 text-secondary tabular-nums">{info.progress}%</span>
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
                          <td className="px-3 py-2 pl-9">
                            <div className="flex min-w-0 items-center gap-2">
                              <Link
                                href={deliverableHref(row.id)}
                                className="truncate font-medium text-primary hover:underline"
                              >
                                {row.name}
                              </Link>
                              {!row.is_manual && (
                                <Tooltip
                                  tooltipContent={
                                    (row.scope ?? []).map((entry) => entry.name).join(" + ") || "No scope"
                                  }
                                  position="top"
                                >
                                  <span className="flex-shrink-0 text-11 text-tertiary tabular-nums">
                                    {row.items_done}/{row.items_total}
                                  </span>
                                </Tooltip>
                              )}
                              {row.added_after_baseline && (
                                <span
                                  title="Added after the baseline"
                                  className="flex-shrink-0 rounded-sm bg-accent-subtle px-1 text-11 text-accent-primary"
                                >
                                  New
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-2">
                            {row.owner_id ? (
                              <ZoomAvatar userId={row.owner_id} />
                            ) : (
                              <span className="text-tertiary">—</span>
                            )}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span className={cn("text-secondary", { "text-danger-primary": row.overdue_days > 0 })}>
                              {row.due_date ? shortDate(row.due_date) : "—"}
                            </span>
                            {(row.overdue_days > 0 || row.slip_days > 0) && (
                              <span
                                className="ml-1.5 text-11 text-danger-primary"
                                title={row.overdue_days > 0 ? "Overdue" : "Slipped from the baseline"}
                              >
                                +{row.overdue_days > 0 ? row.overdue_days : row.slip_days}d
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-2">
                            <PlanProgress value={row.progress} status={row.status} />
                          </td>
                          <td className="px-3 py-2">
                            <StatusChip status={row.status} />
                          </td>
                          <td className="px-3 py-2">
                            {(row.pending_reason || row.latest_remark) && (
                              <Tooltip tooltipContent={row.pending_reason || row.latest_remark} position="left">
                                <Link
                                  href={`${deliverableHref(row.id)}#remarks`}
                                  className="flex text-tertiary hover:text-primary"
                                  aria-label="Updates"
                                >
                                  <MessageSquare className="size-3.5" />
                                </Link>
                              </Tooltip>
                            )}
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
                            <Plus className="h-3 w-3" /> Deliverable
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
                <Plus className="h-3 w-3" /> Phase
              </button>
            ) : (
              <span />
            )}
          </div>
        </div>
      )}
    </div>
  );
});
