import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft, Pencil, Plus, Trash2, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { ISearchIssueResponse, TPlanDeliverableDetail, TPlanScopeEntry, TPlanScopeItem } from "@plane/types";
import { AlertModalCore, CustomSelect, Loader, TextArea } from "@plane/ui";
import { cn, generateWorkItemLink, renderFormattedPayloadDate } from "@plane/utils";
// components
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import { DateDropdown } from "@/components/dropdowns/date";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { ModuleDropdown } from "@/components/dropdowns/module/dropdown";
import { StateDropdown } from "@/components/dropdowns/state/dropdown";
// hooks
import { useModule } from "@/hooks/store/use-module";
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { IssueService } from "@/services/issue";
import { ProjectReleaseService } from "@/services/project-release.service";
// local imports
import { PlanDeliverableModal } from "../deliverable-modal";
import {
  PlanProgress,
  StatusChip,
  deliverableKey,
  getPlanErrorMessage,
  planKey,
  planService,
  shortDate,
  useMemberName,
} from "../helpers";
import { DeliverableActions } from "./actions";
import { DeliverableRemarks } from "./remarks";

type Props = { workspaceSlug: string; projectId: string; deliverableId: string };

const releaseService = new ProjectReleaseService();
const issueService = new IssueService();
const payloadDate = (date: Date | null) => (date ? (renderFormattedPayloadDate(date) ?? null) : null);
const KIND_LABEL: Record<TPlanScopeEntry["kind"], string> = {
  module: "Module",
  release: "Release",
  issue: "Work item",
};

function Property(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1.5 text-12">
      <span className="text-tertiary">{props.label}</span>
      <span className="text-right text-secondary">{props.children}</span>
    </div>
  );
}

export const PlanDeliverableRoot = observer(function PlanDeliverableRoot(props: Props) {
  const { workspaceSlug, projectId, deliverableId } = props;
  const router = useAppRouter();
  const memberName = useMemberName();
  const { fetchModulesSlim } = useModule();
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  const [addItemsOpen, setAddItemsOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [openScope, setOpenScope] = useState<Record<string, boolean>>({});
  const [pending, setPending] = useState("");
  const [manual, setManual] = useState("");

  const { data, mutate, error } = useSWR<TPlanDeliverableDetail>(
    deliverableKey(deliverableId),
    () => planService.getDeliverable(workspaceSlug, projectId, deliverableId),
    { refreshInterval: 15000 }
  );
  const { data: plan } = useSWR(planKey(projectId), () => planService.getPlan(workspaceSlug, projectId));
  const { data: releases } = useSWR(project?.release_view ? `PLAN_RELEASES_${projectId}` : null, () =>
    releaseService.list(workspaceSlug, projectId)
  );

  useEffect(() => {
    void fetchModulesSlim(workspaceSlug, projectId);
  }, [fetchModulesSlim, workspaceSlug, projectId]);

  useEffect(() => {
    setPending(data?.pending_reason ?? "");
    setManual(data?.manual_progress?.toString() ?? "");
  }, [data?.pending_reason, data?.manual_progress]);

  if (error) return <div className="p-page-x py-6 text-13 text-danger-primary">{getPlanErrorMessage(error)}</div>;
  if (!data)
    return (
      <Loader className="space-y-3 px-page-x py-6">
        <Loader.Item height="60px" />
        <Loader.Item height="300px" />
      </Loader>
    );

  const canEdit = data.can_edit;
  const canKeep = data.can_keep;
  const phase = plan?.phases.find((item) => item.id === data.phase_id);
  const planHref = `/${workspaceSlug}/projects/${projectId}/plan`;
  const scopedModules = data.scope.filter((entry) => entry.kind === "module").map((entry) => entry.target_id);
  const pickedIds = new Set(data.scope.filter((entry) => entry.kind === "issue").map((entry) => entry.target_id));
  const scopedReleases = new Set(
    data.scope.filter((entry) => entry.kind === "release").map((entry) => entry.target_id)
  );

  const itemHref = (item: TPlanScopeItem) =>
    generateWorkItemLink({
      workspaceSlug,
      projectId,
      issueId: item.id,
      projectIdentifier: item.project_identifier,
      sequenceId: item.sequence_id,
    });
  // a work item's state, changed in place
  const changeState = async (item: TPlanScopeItem, stateId: string) => {
    if (stateId === item.state_id) return;
    try {
      await issueService.patchIssue(workspaceSlug, item.project_id, item.id, { state_id: stateId });
      await mutate();
    } catch (reason) {
      setToast({ type: TOAST_TYPE.ERROR, title: "State not changed", message: getPlanErrorMessage(reason) });
    }
  };
  const stateControl = (item: TPlanScopeItem) => (
    <>
      {item.sub_total > 0 && (
        <span
          className={`flex-shrink-0 rounded px-1 text-11 ${item.sub_done < item.sub_total ? "bg-warning-subtle text-warning-primary" : "bg-layer-2 text-tertiary"}`}
          title="Sub-work items done"
        >
          {item.sub_done}/{item.sub_total} sub
        </span>
      )}
      <StateDropdown
        value={item.state_id}
        projectId={item.project_id}
        onChange={(stateId) => void changeState(item, stateId)}
        disabled={!(canEdit || canKeep)}
        buttonVariant="border-with-text"
        buttonClassName="h-6 text-11"
        className="flex-shrink-0"
        dropdownArrow
      />
    </>
  );

  const save = async (action: () => Promise<unknown>) => {
    try {
      const result = await action();
      if (result && typeof result === "object" && "scope" in result)
        await mutate(result as TPlanDeliverableDetail, false);
      else await mutate();
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(err) });
    }
  };

  const addScope = (body: { module_ids?: string[]; issue_ids?: string[]; release_ids?: string[] }) =>
    save(() => planService.addScope(workspaceSlug, projectId, deliverableId, body));
  const removeScope = (scopeId: string) =>
    save(() => planService.removeScope(workspaceSlug, projectId, deliverableId, scopeId));
  const patch = (body: Parameters<typeof planService.updateDeliverable>[3]) =>
    save(() => planService.updateDeliverable(workspaceSlug, projectId, deliverableId, body));

  const onModulesChange = (ids: string[]) => {
    const added = ids.filter((id) => !scopedModules.includes(id));
    const removed = data.scope.filter((entry) => entry.kind === "module" && !ids.includes(entry.target_id));
    if (added.length) void addScope({ module_ids: added });
    for (const entry of removed) void removeScope(entry.id);
  };

  const onIssuesAdd = async (issues: ISearchIssueResponse[]) => {
    await addScope({ issue_ids: issues.map((issue) => issue.id) });
  };

  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <ExistingIssuesListModal
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        isOpen={addItemsOpen}
        handleClose={() => setAddItemsOpen(false)}
        // with modules in scope, their work items only: picking some narrows the module to them
        searchParams={scopedModules.length ? { in_modules: scopedModules.join(",") } : {}}
        shouldHideIssue={(issue) => pickedIds.has(issue.id)}
        handleOnSubmit={onIssuesAdd}
      />
      {plan && (
        <PlanDeliverableModal
          isOpen={editOpen}
          onClose={() => setEditOpen(false)}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          phases={plan.phases}
          data={{ ...data, description: data.description ?? "" }}
          onSaved={() => void mutate()}
        />
      )}
      <AlertModalCore
        isOpen={deleteOpen}
        handleClose={() => setDeleteOpen(false)}
        handleSubmit={() =>
          void planService
            .deleteDeliverable(workspaceSlug, projectId, deliverableId)
            .then(() => router.push(planHref))
            .catch((err) => setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(err) }))
        }
        isSubmitting={false}
        title="Delete this deliverable?"
        content="Its scope links, actions and updates go with it. The work items stay."
      />

      <div className="flex flex-col gap-6 px-page-x py-5 lg:flex-row">
        {/* main */}
        <div className="min-w-0 flex-grow space-y-6">
          <div className="space-y-2">
            <Link href={planHref} className="flex items-center gap-1 text-12 text-tertiary hover:text-primary">
              <ArrowLeft className="h-3 w-3" /> Plan{phase ? ` · ${phase.name}` : ""}
            </Link>
            <div className="flex flex-wrap items-center gap-2">
              <StatusChip status={data.status} />
              {data.overdue_days > 0 && (
                <span className="rounded bg-danger-subtle px-1.5 py-0.5 text-11 font-medium text-danger-primary">
                  Overdue +{data.overdue_days} days
                </span>
              )}
              {data.added_after_baseline && (
                <span className="rounded bg-accent-subtle px-1.5 py-0.5 text-11 text-accent-primary">
                  New requirement
                </span>
              )}
            </div>
            <div className="flex items-start justify-between gap-3">
              <h2 className="text-20 font-semibold text-primary">{data.name}</h2>
              {canEdit && (
                <div className="flex gap-1">
                  <Button variant="secondary" size="sm" prependIcon={<Pencil />} onClick={() => setEditOpen(true)}>
                    Edit
                  </Button>
                  <Button variant="secondary" size="sm" prependIcon={<Trash2 />} onClick={() => setDeleteOpen(true)}>
                    Delete
                  </Button>
                </div>
              )}
            </div>
            {data.description && <p className="text-13 whitespace-pre-line text-secondary">{data.description}</p>}
          </div>

          {/* scope */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-14 font-medium text-primary">Scope</h3>
              <div className="flex items-center gap-3 text-12 text-tertiary">
                {data.is_manual ? "manual" : `${data.items_done} of ${data.items_total} done`}
                <PlanProgress value={data.progress} status={data.status} />
              </div>
            </div>
            <div className="divide-y divide-subtle rounded-md border border-subtle">
              {data.scope.length === 0 && (
                <div className="px-3 py-4 text-12 text-tertiary">
                  Nothing linked yet. Progress is set by hand until you add a module, work items or a release.
                </div>
              )}
              {data.scope.map((entry) => {
                const items = data.items.filter((item) => item.scope_ids.includes(entry.id));
                const done = items.filter((item) => item.state_group === "completed").length;
                const open = openScope[entry.id] ?? false;
                const single = entry.kind === "issue" ? items[0] : undefined;
                return (
                  <div key={entry.id}>
                    <div className="flex items-center gap-2 px-3 py-2 text-13">
                      {entry.kind === "issue" ? (
                        <div className="flex flex-grow items-center gap-2">
                          <span className="text-11 text-tertiary">{KIND_LABEL[entry.kind]}</span>
                          {single ? (
                            <>
                              <Link href={itemHref(single)} className="font-medium text-primary hover:underline">
                                {entry.name}
                              </Link>
                              {single.shared && (
                                <span className="ml-auto rounded bg-layer-2 px-1 text-11 text-tertiary">shared</span>
                              )}
                            </>
                          ) : (
                            <span className="text-tertiary">{entry.name}</span>
                          )}
                        </div>
                      ) : null}
                      {entry.kind === "issue" && single && stateControl(single)}
                      {entry.kind !== "issue" && (
                        <button
                          type="button"
                          className="flex flex-grow items-center gap-2 text-left"
                          onClick={() => setOpenScope({ ...openScope, [entry.id]: !open })}
                          aria-expanded={open}
                        >
                          <span className="text-11 text-tertiary">{KIND_LABEL[entry.kind]}</span>
                          <span className="font-medium text-primary">{entry.name}</span>
                          <span className="rounded bg-success-subtle px-1 text-11 text-success-primary">live</span>
                          <span className="text-12 text-tertiary">
                            {done} of {items.length} done
                          </span>
                        </button>
                      )}
                      {canEdit && (
                        <button
                          type="button"
                          className="grid h-6 w-6 place-items-center rounded text-tertiary hover:bg-layer-1 hover:text-danger-primary"
                          onClick={() => void removeScope(entry.id)}
                          aria-label={`Remove ${entry.name}`}
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                    {open && entry.kind !== "issue" && (
                      <div className="space-y-1 pb-2 pl-6">
                        {items.map((item) => (
                          <div
                            key={item.id}
                            className="flex items-center gap-2 rounded py-0.5 pr-3 text-12 hover:bg-layer-1"
                          >
                            <Link href={itemHref(item)} className="flex min-w-0 flex-grow items-center gap-2">
                              <span className="font-mono text-tertiary">{item.identifier}</span>
                              <span className="truncate text-secondary hover:text-primary">{item.name}</span>
                            </Link>
                            {item.shared && (
                              <span className="rounded bg-layer-2 px-1 text-11 text-tertiary">shared</span>
                            )}
                            {stateControl(item)}
                          </div>
                        ))}
                        {items.length === 0 && <div className="text-12 text-tertiary">No work items in it yet.</div>}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {canEdit && (
              <div className="flex flex-wrap items-center gap-2">
                <ModuleDropdown
                  projectId={projectId}
                  value={scopedModules}
                  onChange={onModulesChange}
                  multiple
                  buttonVariant="border-with-text"
                  button={
                    <span className="flex items-center gap-1 rounded border border-subtle px-2 py-1 text-12 text-secondary hover:bg-layer-1">
                      <Plus className="h-3 w-3" /> Add module
                    </span>
                  }
                />
                <button
                  type="button"
                  className="flex items-center gap-1 rounded border border-subtle px-2 py-1 text-12 text-secondary hover:bg-layer-1"
                  onClick={() => setAddItemsOpen(true)}
                >
                  <Plus className="h-3 w-3" /> Add work items
                </button>
                {releases && (
                  <CustomSelect
                    value={null}
                    onChange={(releaseId: string) => void addScope({ release_ids: [releaseId] })}
                    customButton={
                      <span className="flex items-center gap-1 rounded border border-subtle px-2 py-1 text-12 text-secondary hover:bg-layer-1">
                        <Plus className="h-3 w-3" /> Add release
                      </span>
                    }
                    noChevron
                  >
                    {releases
                      .filter((release) => !scopedReleases.has(release.id))
                      .map((release) => (
                        <CustomSelect.Option key={release.id} value={release.id}>
                          {release.name}
                        </CustomSelect.Option>
                      ))}
                  </CustomSelect>
                )}
              </div>
            )}
          </section>

          <DeliverableActions
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            deliverable={data}
            onChange={() => void mutate()}
          />
          <div id="remarks" className="scroll-mt-4">
            <DeliverableRemarks
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              deliverable={data}
              onChange={() => void mutate()}
            />
          </div>
        </div>

        {/* properties */}
        <aside className="w-full flex-shrink-0 space-y-4 lg:w-72">
          <div className="rounded-md border border-subtle px-3 py-2">
            <div className="py-1 text-12 font-medium text-primary">Properties</div>
            <Property label="Phase">
              {canEdit && plan ? (
                <CustomSelect
                  value={data.phase_id}
                  onChange={(phaseId: string) => void patch({ phase_id: phaseId })}
                  label={phase?.name ?? "—"}
                  buttonClassName="text-12"
                  placement="bottom-end"
                >
                  {plan.phases.map((item) => (
                    <CustomSelect.Option key={item.id} value={item.id}>
                      {item.name}
                    </CustomSelect.Option>
                  ))}
                </CustomSelect>
              ) : (
                (phase?.name ?? "—")
              )}
            </Property>
            <Property label="Owner">
              {canEdit ? (
                <MemberDropdown
                  projectId={projectId}
                  value={data.owner_id}
                  onChange={(ownerId) => void patch({ owner_id: ownerId === data.owner_id ? null : ownerId })}
                  multiple={false}
                  showUserDetails
                  buttonVariant="transparent-with-text"
                  placeholder="No owner"
                />
              ) : (
                memberName(data.owner_id) || "—"
              )}
            </Property>
            <Property label="Status">
              <StatusChip status={data.status} />
            </Property>
            <Property label="Start">
              {canEdit ? (
                <DateDropdown
                  value={data.start_date}
                  onChange={(date) => void patch({ start_date: payloadDate(date) })}
                  buttonVariant="transparent-with-text"
                  placeholder="—"
                />
              ) : (
                shortDate(data.start_date) || "—"
              )}
            </Property>
            <Property label="Baseline due">{shortDate(data.baseline_due_date) || "—"}</Property>
            <Property label="Current due">
              <span className={cn("flex items-center gap-1", { "text-danger-primary": data.slip_days > 0 })}>
                {canEdit ? (
                  <DateDropdown
                    value={data.due_date}
                    onChange={(date) => void patch({ due_date: payloadDate(date) })}
                    buttonVariant="transparent-with-text"
                    placeholder="—"
                  />
                ) : (
                  shortDate(data.due_date) || "—"
                )}
                {data.slip_days > 0 && ` +${data.slip_days}d`}
              </span>
            </Property>
            <Property label="Added">
              {data.added_after_baseline ? "After the baseline" : "Before the baseline"}
            </Property>
          </div>

          <div className="space-y-2 rounded-md border border-subtle px-3 py-3">
            <div className="text-12 font-medium text-primary">Owner's part</div>
            {data.scope.length === 0 && (
              <label className="flex items-center justify-between gap-2 text-12 text-tertiary">
                Progress %
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={manual}
                  disabled={!canKeep}
                  onChange={(event) => setManual(event.target.value)}
                  onBlur={() => {
                    if (manual !== (data.manual_progress?.toString() ?? ""))
                      void patch({ manual_progress: manual === "" ? null : Number(manual) });
                  }}
                  className="w-20 rounded border border-subtle bg-transparent px-2 py-1 text-right text-13 text-primary"
                />
              </label>
            )}
            <TextArea
              value={pending}
              disabled={!canKeep}
              onChange={(event) => setPending(event.target.value)}
              onBlur={() => {
                if (pending.trim() !== (data.pending_reason ?? "")) void patch({ pending_reason: pending.trim() });
              }}
              placeholder="Waiting on someone outside? Say who."
              className="min-h-16 w-full text-12"
            />
            <p className="text-11 text-tertiary">Completed is set when every linked work item is done.</p>
          </div>
        </aside>
      </div>
    </div>
  );
});
