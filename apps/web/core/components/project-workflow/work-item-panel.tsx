import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Check, ChevronDown, CornerUpLeft } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { StateGroupIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TFeatureWorkflow, TFeatureWorkflowStep, TWorkflowStepItem } from "@plane/types";
import { cn, generateWorkItemLink } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// local imports
import { featureWorkflowKey, workflowService } from "./helpers";
import { useWorkflowVisible } from "./view-state";
import { WorkflowSendBackModal } from "./send-back-modal";

type Props = { workspaceSlug: string; projectId: string; issueId: string; disabled: boolean };

const STEP_LOOK = {
  done: "border-success-primary bg-success-primary text-on-color",
};

function Stepper(props: { steps: TFeatureWorkflowStep[] }) {
  return (
    <div className="overflow-x-auto">
      <ol className="flex w-full min-w-max items-start">
        {props.steps.map((step, position) => (
          <li key={step.id} className={cn("flex items-start", position < props.steps.length - 1 && "flex-1")}>
            <div className="flex w-[88px] flex-shrink-0 flex-col items-center gap-1 text-center">
              {step.status === "done" ? (
                <span className={cn("flex size-7 items-center justify-center rounded-full border-2", STEP_LOOK.done)}>
                  <Check className="size-4" strokeWidth={3} />
                </span>
              ) : (
                <span
                  className="flex size-7 items-center justify-center"
                  title={step.status === "now" ? "Now" : "Next"}
                >
                  <StateGroupIcon stateGroup={step.status === "now" ? "started" : "backlog"} className="size-6" />
                </span>
              )}
              <span className="text-12 font-semibold text-primary">{step.name}</span>
              <span className="line-clamp-2 text-11 text-tertiary">{step.team_names.join(" · ") || "—"}</span>
            </div>
            {position < props.steps.length - 1 && (
              <span
                aria-hidden
                className={cn(
                  "mt-3.5 h-0.5 min-w-4 flex-1",
                  step.status === "done" ? "bg-success-primary" : "bg-layer-3"
                )}
              />
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

export const WorkItemWorkflowPanel = observer(function WorkItemWorkflowPanel(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  const {
    issue: { getIssueById },
    fetchIssue,
    fetchSubIssues,
  } = useIssueDetail();
  const issue = getIssueById(issueId);
  // guests never see it
  const enabled = useWorkflowVisible(workspaceSlug, projectId);
  // the key follows this item's state, so moving it here shows the next steps starting
  const { data, mutate } = useSWR(
    enabled ? [featureWorkflowKey(issueId), issue?.state_id] : null,
    () => workflowService.feature(workspaceSlug, projectId, issueId),
    { refreshInterval: 20000, keepPreviousData: true }
  );
  const [adding, setAdding] = useState(false);
  // the stepper already sums the steps up: their work items show on demand
  const [expanded, setExpanded] = useState(false);
  const [sending, setSending] = useState<{ step: TFeatureWorkflowStep; item: TWorkflowStepItem } | null>(null);

  if (!enabled || !data) return null;
  const hasItems = data.steps.some((step) => step.items.length > 0);
  if (!hasItems && !data.can_add_steps) return null;

  const ref = (sequence: number) => `${data.feature.project_identifier}-${sequence}`;
  const link = (id: string, sequence: number) =>
    generateWorkItemLink({
      workspaceSlug,
      projectId,
      issueId: id,
      projectIdentifier: data.feature.project_identifier,
      sequenceId: sequence,
    });
  const done = data.steps.filter((step) => step.status === "done").length;

  const refresh = async (next: TFeatureWorkflow) => {
    await mutate(next, { revalidate: false });
    await Promise.all([
      fetchIssue(workspaceSlug, projectId, issueId).catch(() => undefined),
      fetchSubIssues(workspaceSlug, projectId, data.feature.id).catch(() => undefined),
    ]);
  };

  const addSteps = async () => {
    setAdding(true);
    try {
      await refresh(await workflowService.addSteps(workspaceSlug, projectId, issueId));
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Steps added" });
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error ?? "Couldn't add the steps.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Not added", message });
    } finally {
      setAdding(false);
    }
  };

  return (
    <section className="flex flex-col gap-4 rounded-lg border border-subtle p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex flex-wrap items-baseline gap-2">
          <h3 className="text-14 font-semibold text-primary">Workflow</h3>
          {data.current_issue_id && (
            <span className="text-12 text-tertiary">
              a step of{" "}
              <Link
                href={link(data.feature.id, data.feature.sequence_id)}
                className="text-accent-primary hover:underline"
              >
                {ref(data.feature.sequence_id)} {data.feature.name}
              </Link>
            </span>
          )}
        </div>
        {hasItems && (
          <div className="flex items-center gap-2">
            <span className="text-12 text-tertiary">
              {done} of {data.steps.length} steps done
            </span>
            <Button
              variant="ghost"
              size="base"
              aria-expanded={expanded}
              aria-controls={`workflow-items-${issueId}`}
              appendIcon={<ChevronDown className={cn("transition-transform", expanded && "rotate-180")} />}
              onClick={() => setExpanded((open) => !open)}
            >
              {expanded ? "Hide" : "Show"}
            </Button>
          </div>
        )}
      </div>

      <Stepper steps={data.steps} />

      {!hasItems ? (
        <div className="flex flex-wrap items-center gap-3 rounded-md bg-layer-1 p-3">
          <span className="text-13 text-secondary">
            Add one sub-work item per step, assigned to each teamspace's lead.
          </span>
          {!disabled && (
            <Button variant="primary" size="lg" onClick={addSteps} loading={adding}>
              Add the steps
            </Button>
          )}
        </div>
      ) : (
        expanded && (
          <div id={`workflow-items-${issueId}`} className="flex flex-col divide-y divide-subtle">
            {data.steps.flatMap((step) =>
              step.items.map((item) => {
                const current = item.issue_id === data.current_issue_id;
                const canSend =
                  !disabled &&
                  step.send_back_to.length > 0 &&
                  (item.state_group === "unstarted" || item.state_group === "started");
                return (
                  <div
                    key={item.issue_id}
                    className={cn(
                      "grid grid-cols-[110px_minmax(0,1fr)_auto_190px_96px] items-center gap-3 py-2 text-13",
                      current && "rounded-md bg-accent-subtle px-2"
                    )}
                  >
                    <span className={cn("truncate", current ? "font-semibold text-accent-primary" : "text-tertiary")}>
                      {item.team_name || step.name}
                    </span>
                    <span className="flex min-w-0 items-center gap-2">
                      <Link
                        href={link(item.issue_id, item.sequence_id)}
                        className="flex-shrink-0 text-12 text-tertiary hover:text-accent-primary hover:underline"
                      >
                        {ref(item.sequence_id)}
                      </Link>
                      <Link
                        href={link(item.issue_id, item.sequence_id)}
                        className="truncate text-primary hover:underline"
                      >
                        {item.name}
                      </Link>
                      {item.rework_count > 0 && (
                        <span className="flex-shrink-0 rounded bg-danger-subtle px-1.5 py-0.5 text-11 font-medium text-danger-primary">
                          Reworked ×{item.rework_count}
                        </span>
                      )}
                    </span>
                    <ButtonAvatars showTooltip userIds={item.assignee_ids} size="sm" />
                    <span className="flex min-w-0 items-center gap-1.5" title={`State: ${item.state_name}`}>
                      <StateGroupIcon stateGroup={item.state_group} />
                      <span className="truncate font-medium text-primary">{item.label}</span>
                      {item.label !== item.state_name && (
                        <span className="truncate text-11 text-tertiary">{item.state_name}</span>
                      )}
                    </span>
                    <span className="flex justify-end">
                      {canSend && (
                        <Button
                          variant="secondary"
                          size="base"
                          prependIcon={<CornerUpLeft />}
                          onClick={() => setSending({ step, item })}
                        >
                          Send back
                        </Button>
                      )}
                    </span>
                  </div>
                );
              })
            )}
          </div>
        )
      )}

      {sending && (
        <WorkflowSendBackModal
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          workflow={data}
          step={sending.step}
          item={sending.item}
          onClose={() => setSending(null)}
          onDone={async (next) => {
            setSending(null);
            await refresh(next);
          }}
        />
      )}
    </section>
  );
});
