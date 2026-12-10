import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Check, CornerUpLeft } from "lucide-react";
// plane imports
import type { TWorkflowBoardCell, TWorkflowBoardFeature, TWorkflowBoardItem } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// local imports
import { workflowService } from "./helpers";

type Props = { workspaceSlug: string; projectId: string };

type TFilter = "all" | "stuck" | "rework" | "active" | "done";

const FILTERS: { key: TFilter; name: string; test: (feature: TWorkflowBoardFeature) => boolean }[] = [
  { key: "all", name: "All features", test: () => true },
  { key: "active", name: "In progress", test: (f) => f.done < f.total },
  { key: "stuck", name: "Stuck", test: (f) => f.cells.some((c) => c.items.some((i) => i.stuck)) },
  { key: "rework", name: "Sent back", test: (f) => f.cells.some((c) => c.items.some((i) => i.rework_count > 0)) },
  { key: "done", name: "Done", test: (f) => f.total > 0 && f.done === f.total },
];

const itemLook = (item: TWorkflowBoardItem) => {
  if (item.state_group === "completed") return "done";
  if (item.state_group === "cancelled") return "cancelled";
  if (item.state_group === "backlog") return "waiting";
  if (item.stuck) return "stuck";
  return "now";
};

function Dot(props: { look: string }) {
  const { look } = props;
  return (
    <span
      className={cn(
        "flex size-4 flex-shrink-0 items-center justify-center rounded-full border-[1.5px] text-[9px] font-bold",
        look === "done" && "border-success-primary bg-success-primary text-on-color",
        look === "now" && "border-warning-primary text-warning-primary",
        look === "stuck" && "border-danger-primary text-danger-primary",
        (look === "waiting" || look === "cancelled") && "border-subtle"
      )}
    >
      {look === "done" ? (
        <Check className="size-2.5" strokeWidth={4} />
      ) : look === "now" ? (
        "●"
      ) : look === "stuck" ? (
        "!"
      ) : (
        ""
      )}
    </span>
  );
}

function Cell(props: { cell: TWorkflowBoardCell; onOpen: (issueId: string) => void }) {
  const { cell, onOpen } = props;
  if (cell.status === "none")
    return <div className="border-t border-subtle px-3 py-2.5 text-11 text-placeholder">—</div>;
  const looks = cell.items.map(itemLook);
  const stuck = looks.includes("stuck");
  const waiting = looks.every((look) => look === "waiting");
  return (
    <div
      className={cn(
        "flex flex-col gap-1.5 border-t border-subtle px-3 py-2.5",
        stuck ? "bg-danger-subtle" : cell.status === "now" && "bg-layer-1"
      )}
    >
      {waiting ? (
        <button
          type="button"
          onClick={() => cell.items[0] && onOpen(cell.items[0].issue_id)}
          className="text-left text-11 text-placeholder hover:text-secondary"
        >
          {cell.waits_for.length ? `waits for ${cell.waits_for.join(", ")}` : "waiting"}
        </button>
      ) : (
        cell.items.map((item, index) => (
          <button
            key={item.issue_id}
            type="button"
            onClick={() => onOpen(item.issue_id)}
            title={`${item.name} · state: ${item.state_name} · ${item.days_in_state}d`}
            className="group flex flex-col gap-0.5 rounded text-left"
          >
            <span className="flex items-center gap-1.5">
              <Dot look={looks[index]} />
              <span
                className={cn(
                  "truncate text-12 font-medium group-hover:underline",
                  looks[index] === "done" && "text-success-primary",
                  looks[index] === "now" && "text-warning-primary",
                  looks[index] === "stuck" && "text-danger-primary",
                  (looks[index] === "waiting" || looks[index] === "cancelled") && "text-placeholder"
                )}
              >
                {cell.items.length > 1 && item.team_name ? `${item.team_name}: ` : ""}
                {item.label}
              </span>
            </span>
            {(looks[index] === "now" || looks[index] === "stuck") && (
              <span className="flex items-center gap-1.5 pl-5 text-11 text-tertiary">
                <ButtonAvatars showTooltip userIds={item.assignee_ids} size="sm" />
                {item.days_in_state}d
              </span>
            )}
            {item.rework_count > 0 && (
              <span className="ml-5 inline-flex w-fit items-center gap-1 rounded bg-danger-subtle px-1 text-[10px] font-medium text-danger-primary">
                <CornerUpLeft className="size-2.5" /> Reworked ×{item.rework_count}
              </span>
            )}
          </button>
        ))
      )}
    </div>
  );
}

export const ProjectWorkflowLayout = observer(function ProjectWorkflowLayout(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { setPeekIssue } = useIssueDetail();
  const { data } = useSWR(`WORKFLOW_BOARD_${projectId}`, () => workflowService.board(workspaceSlug, projectId), {
    refreshInterval: 15000,
  });
  const [filter, setFilter] = useState<TFilter>("all");
  const counts = useMemo(
    () => Object.fromEntries(FILTERS.map((f) => [f.key, data?.features.filter(f.test).length ?? 0])),
    [data]
  );

  if (!data)
    return (
      <Loader className="space-y-3 p-5">
        <Loader.Item height="36px" />
        <Loader.Item height="300px" />
      </Loader>
    );

  const open = (issueId: string) => setPeekIssue({ workspaceSlug, projectId, issueId });
  const ref = (sequence: number) => `${data.project_identifier}-${sequence}`;
  const rows = data.features.filter(FILTERS.find((f) => f.key === filter)!.test);
  const columns = `220px repeat(${data.steps.length}, minmax(120px, 1fr))`;

  if (!data.enabled || data.steps.length === 0)
    return (
      <div className="p-8 text-13 text-secondary">
        No feature steps yet. A project admin sets them in Settings › Workflows.
      </div>
    );

  return (
    <div className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            type="button"
            aria-pressed={filter === f.key}
            onClick={() => setFilter(f.key)}
            className={cn(
              "rounded-full border px-2.5 py-1 text-12",
              filter === f.key
                ? "border-accent-strong bg-accent-subtle font-medium text-accent-primary"
                : "border-subtle text-secondary hover:bg-layer-1"
            )}
          >
            {f.name} · {counts[f.key]}
          </button>
        ))}
        <span className="ml-auto text-12 text-tertiary">
          Features down, steps across. Red: in one state {data.stuck_days}+ days. Click to open.
        </span>
      </div>

      {data.features.length === 0 ? (
        <div className="rounded-lg border border-dashed border-subtle p-6 text-13 text-secondary">
          No feature has its steps yet. Open a work item and click <b>Add the steps</b> in its Workflow section.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-subtle">
          <div className="grid" style={{ gridTemplateColumns: columns, minWidth: 220 + data.steps.length * 120 }}>
            <div className="sticky left-0 z-[1] bg-layer-1 px-3 py-2.5 text-12 font-medium text-tertiary">Feature</div>
            {data.steps.map((step) => (
              <div key={step.id} className="bg-layer-1 px-3 py-2.5">
                <div className="text-12 font-semibold text-primary">{step.name}</div>
                <div className="truncate text-11 text-tertiary">{step.team_names.join(" · ") || "—"}</div>
              </div>
            ))}
            {rows.map((feature) => (
              <div key={feature.id} className="contents">
                <button
                  type="button"
                  onClick={() => open(feature.id)}
                  className="sticky left-0 z-[1] flex flex-col gap-1 border-t border-subtle bg-surface-1 px-3 py-2.5 text-left hover:bg-layer-1"
                >
                  <span className="flex min-w-0 items-baseline gap-2">
                    <span className="flex-shrink-0 text-11 text-tertiary">{ref(feature.sequence_id)}</span>
                    <span className="truncate text-13 font-medium text-primary">{feature.name}</span>
                  </span>
                  <span className="flex flex-wrap items-center gap-1.5 text-11 text-tertiary">
                    <span className="rounded bg-layer-3 px-1.5 py-px text-primary">
                      {feature.done === feature.total ? "Done" : feature.current_steps.join(" · ") || "Waiting"}
                    </span>
                    {feature.done}/{feature.total}
                    {feature.target_date && <span>· due {renderFormattedDate(feature.target_date)}</span>}
                  </span>
                </button>
                {feature.cells.map((cell) => (
                  <Cell key={cell.step_id} cell={cell} onOpen={open} />
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
});
