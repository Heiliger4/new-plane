import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Check, Inbox, Plus, RotateCcw, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { TQaRequest, TQaRequestAction, TQaRequestStatus } from "@plane/types";
import { EModalPosition, EModalWidth, Loader, ModalCore } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
// hooks
import { useUser } from "@/hooks/store/user";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaEmpty } from "./common";
import { inputClass, labelClass, qaToastError, qaToastSuccess } from "./helpers";
import { useQaModule } from "./module-context";
import { QaSelect } from "./select";
import { QaWorkItemSelect } from "./work-item-select";
import type { TQaWorkItemRef } from "./work-item-select";
import { useQaTracker } from "./tracker-context";
import { useQaMembers, useQaRuns, useQaServices, useQaTrackerMemberIds } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

const FILTERS: { key: TQaRequestStatus; label: string }[] = [
  { key: "pending", label: "Waiting" },
  { key: "accepted", label: "Accepted" },
  { key: "done", label: "Tested" },
  { key: "declined", label: "Declined" },
];

const OUTCOME_CLASS: Record<string, string> = {
  passed: "bg-success-subtle text-success-primary",
  failed: "bg-danger-subtle text-danger-primary",
  blocked: "bg-warning-subtle text-warning-primary",
};

type TDialog = { kind: "accept" | "decline" | "done"; request: TQaRequest } | { kind: "new" } | null;

/** Send a work item to this tracker's intake. */
function NewRequestForm(
  props: Props & { onSubmit: (issueId: string, note: string) => Promise<void>; onCancel: () => void }
) {
  const [item, setItem] = useState<TQaWorkItemRef | null>(null);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  return (
    <div className="flex flex-col gap-4 p-5">
      <h3 className="text-16 font-semibold text-primary">New request</h3>
      <div>
        <span className={labelClass}>Work item</span>
        <QaWorkItemSelect
          workspaceSlug={props.workspaceSlug}
          projectId={props.projectId}
          value={item}
          onChange={setItem}
        />
      </div>
      <textarea
        className={inputClass}
        rows={3}
        placeholder="Note (optional)"
        aria-label="Note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={props.onCancel}>
          Cancel
        </Button>
        <Button
          variant="primary"
          disabled={!item}
          loading={saving}
          onClick={async () => {
            if (!item) return;
            setSaving(true);
            await props.onSubmit(item.id, note);
            setSaving(false);
          }}
        >
          Send
        </Button>
      </div>
    </div>
  );
}

/** Accept a request into a module (and service), with its QA and a due date. */
function AcceptForm(props: Props & { onSubmit: (action: TQaRequestAction) => Promise<void>; onCancel: () => void }) {
  const { workspaceSlug, projectId, onSubmit, onCancel } = props;
  const { modules, module: current } = useQaModule();
  const [moduleId, setModuleId] = useState(current?.id ?? "");
  const [serviceId, setServiceId] = useState("");
  const [qaId, setQaId] = useState<string | null>(null);
  const [due, setDue] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const { data: services } = useQaServices(workspaceSlug, projectId, moduleId || undefined);
  const { tracker } = useQaTracker();
  const needsService = !!tracker?.has_test_cases;
  // the open runs of the module it can join
  const { data: runs } = useQaRuns(workspaceSlug, projectId, needsService ? moduleId || undefined : undefined);
  const openRuns = (runs ?? []).filter((r) => r.status !== "closed");
  const [runId, setRunId] = useState("");
  const qaMemberIds = useQaTrackerMemberIds(workspaceSlug, projectId);
  return (
    <div className="flex flex-col gap-4 p-5">
      <h3 className="text-16 font-semibold text-primary">Accept for testing</h3>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <span className={labelClass}>Module</span>
          <QaSelect
            ariaLabel="Module"
            value={moduleId}
            placeholder="Choose a module"
            onChange={(value) => {
              setModuleId(value);
              setServiceId("");
              setRunId("");
            }}
            options={(modules ?? []).map((m) => ({ value: m.id, label: m.name }))}
          />
        </div>
        <div>
          <span className={labelClass}>Service</span>
          <QaSelect
            ariaLabel="Service"
            value={serviceId}
            placeholder={needsService ? "Choose a service" : "Any service"}
            onChange={setServiceId}
            options={[
              ...(needsService ? [] : [{ value: "", label: "Any service" }]),
              ...(services ?? []).map((s) => ({ value: s.id, label: s.name })),
            ]}
          />
        </div>
        {needsService && (
          <div className="sm:col-span-2">
            <span className={labelClass}>Test run</span>
            <QaSelect
              ariaLabel="Test run"
              value={runId}
              placeholder="No run yet"
              onChange={setRunId}
              options={[
                { value: "", label: "No run yet" },
                ...openRuns.map((r) => ({
                  value: r.id,
                  label: r.name,
                  hint: r.status === "planned" ? "Planned" : "Active",
                })),
              ]}
            />
            <p className="mt-1 text-11 text-tertiary">
              It becomes a test case of the service, under &quot;From intake&quot;.
            </p>
          </div>
        )}
        <div>
          <span className={labelClass}>QA</span>
          <div className="h-8">
            <MemberDropdown
              projectId={projectId}
              memberIds={qaMemberIds}
              multiple={false}
              value={qaId}
              onChange={setQaId}
              buttonVariant="border-with-text"
              buttonClassName="w-full justify-start"
              buttonContainerClassName="w-full"
              placeholder="Who tests it"
              showUserDetails
            />
          </div>
        </div>
        <div>
          <span className={labelClass}>Due</span>
          <input
            type="date"
            className={inputClass}
            value={due}
            onChange={(e) => setDue(e.target.value)}
            aria-label="Due"
          />
        </div>
      </div>
      <textarea
        className={inputClass}
        rows={2}
        placeholder="A note for the sender (optional)"
        aria-label="Note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button
          variant="primary"
          disabled={!moduleId || (needsService && !serviceId)}
          loading={saving}
          onClick={async () => {
            setSaving(true);
            await onSubmit({
              action: "accept",
              module_id: moduleId,
              service_id: serviceId || null,
              run_id: runId || null,
              assigned_qa_id: qaId,
              due_date: due || null,
              note,
            });
            setSaving(false);
          }}
        >
          Accept
        </Button>
      </div>
    </div>
  );
}

/** Decline (with a note), or record how it tested. */
function NoteForm(props: {
  kind: "decline" | "done";
  onSubmit: (action: TQaRequestAction) => Promise<void>;
  onCancel: () => void;
}) {
  const [note, setNote] = useState("");
  const [outcome, setOutcome] = useState<"passed" | "failed" | "blocked">("passed");
  const [saving, setSaving] = useState(false);
  const done = props.kind === "done";
  return (
    <div className="flex flex-col gap-4 p-5">
      <h3 className="text-16 font-semibold text-primary">{done ? "How did it test?" : "Decline"}</h3>
      {done && (
        <div className="flex gap-2">
          {(["passed", "failed", "blocked"] as const).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={outcome === value}
              onClick={() => setOutcome(value)}
              className={cn(
                "flex-1 rounded-md px-3 py-2 text-13 font-semibold capitalize",
                OUTCOME_CLASS[value],
                outcome === value ? "ring-2 ring-accent-strong" : "opacity-60 hover:opacity-100"
              )}
            >
              {value}
            </button>
          ))}
        </div>
      )}
      <textarea
        className={inputClass}
        rows={3}
        placeholder={done ? "What you found (optional)" : "Why (optional)"}
        aria-label="Note"
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={props.onCancel}>
          Cancel
        </Button>
        <Button
          variant={done ? "primary" : "error-fill"}
          loading={saving}
          onClick={async () => {
            setSaving(true);
            await props.onSubmit(done ? { action: "done", outcome, note } : { action: "decline", note });
            setSaving(false);
          }}
        >
          {done ? "Save" : "Decline"}
        </Button>
      </div>
    </div>
  );
}

/**
 * Issue tracker → Intake: work items sent to this tracker to be tested. Its leads accept them into a module with a
 * QA and a due date (or decline them); the QA records how each tested.
 */
export const QaIntake = observer(function QaIntake(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { tracker } = useQaTracker();
  const { data: currentUser } = useUser();
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const [filter, setFilter] = useState<TQaRequestStatus>("pending");
  const [dialog, setDialog] = useState<TDialog>(null);
  const { data: requests, mutate } = useSWR(tracker ? `QA_REQUESTS_${projectId}_${tracker.id}` : null, () =>
    qaService.listRequests(workspaceSlug, projectId)
  );
  const decides = tracker?.access?.intake?.edit !== false;
  const list = (requests ?? []).filter((r) => r.status === filter);
  const count = (status: TQaRequestStatus) => (requests ?? []).filter((r) => r.status === status).length;

  const act = async (request: TQaRequest, action: TQaRequestAction) => {
    try {
      await qaService.updateRequest(workspaceSlug, projectId, request.id, action);
      await mutate();
      setDialog(null);
      qaToastSuccess(
        action.action === "accept"
          ? `${request.issue.key} accepted`
          : action.action === "decline"
            ? `${request.issue.key} declined`
            : action.action === "done"
              ? `${request.issue.key} tested`
              : `${request.issue.key} reopened`
      );
    } catch (error) {
      qaToastError(error);
    }
  };

  const send = async (issueId: string, note: string) => {
    if (!tracker) return;
    try {
      const sent = await qaService.sendToQa(workspaceSlug, projectId, {
        issue_id: issueId,
        tracker_id: tracker.id,
        note,
      });
      await mutate();
      setDialog(null);
      setFilter("pending");
      qaToastSuccess(`${sent.issue.key} sent`);
    } catch (error) {
      qaToastError(error);
    }
  };

  if (!requests)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="40px" />
        <Loader.Item height="200px" />
      </Loader>
    );

  return (
    <div className="flex flex-col gap-4 px-page-x py-5">
      <ModalCore
        isOpen={!!dialog}
        handleClose={() => setDialog(null)}
        position={EModalPosition.CENTER}
        width={EModalWidth.XL}
      >
        {dialog?.kind === "accept" && (
          <AcceptForm
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            onCancel={() => setDialog(null)}
            onSubmit={(action) => act(dialog.request, action)}
          />
        )}
        {dialog?.kind === "new" && (
          <NewRequestForm
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            onCancel={() => setDialog(null)}
            onSubmit={send}
          />
        )}
        {(dialog?.kind === "decline" || dialog?.kind === "done") && (
          <NoteForm
            kind={dialog.kind}
            onCancel={() => setDialog(null)}
            onSubmit={(action) => act(dialog.request, action)}
          />
        )}
      </ModalCore>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex w-fit rounded-md border border-subtle p-0.5" role="tablist" aria-label="Intake">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              role="tab"
              aria-selected={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={cn(
                "flex items-center gap-1.5 rounded px-3 py-1 text-13",
                filter === f.key ? "bg-layer-1 font-medium text-primary" : "text-secondary hover:text-primary"
              )}
            >
              {f.label}
              <span className="text-11 text-tertiary">{count(f.key)}</span>
            </button>
          ))}
        </div>
        <Button variant="primary" size="lg" prependIcon={<Plus />} onClick={() => setDialog({ kind: "new" })}>
          Request
        </Button>
      </div>

      {!list.length ? (
        <QaEmpty title={filter === "pending" ? "Nothing waiting" : "None here"}>
          {filter === "pending" ? (
            <span className="inline-flex items-center gap-1.5">
              <Inbox className="h-4 w-4" /> Nothing sent to {tracker?.name} yet.
            </span>
          ) : null}
        </QaEmpty>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-subtle">
          <table className="w-full min-w-[860px] border-collapse text-13">
            <thead>
              <tr className="bg-layer-1 text-left text-11 font-semibold text-tertiary">
                <th className="px-3 py-2">Work item</th>
                <th className="px-3 py-2">Sent by</th>
                {filter !== "pending" && <th className="px-3 py-2">Module</th>}
                {filter !== "pending" && filter !== "declined" && <th className="px-3 py-2">QA</th>}
                {filter === "accepted" && <th className="px-3 py-2">Due</th>}
                {filter === "done" && <th className="px-3 py-2">Outcome</th>}
                <th className="px-3 py-2 text-right" />
              </tr>
            </thead>
            <tbody>
              {list.map((r) => {
                const mine = r.assigned_qa_id === currentUser?.id;
                return (
                  <tr key={r.id} className="border-t border-subtle align-top">
                    <td className="px-3 py-2">
                      <Link
                        href={`/${workspaceSlug}/browse/${r.issue.key}/`}
                        className="flex items-center gap-2 text-primary hover:underline"
                      >
                        <span className="text-12 text-tertiary">{r.issue.key}</span>
                        <span className="font-medium">{r.issue.name}</span>
                      </Link>
                      {(r.note || r.decision_note || r.outcome_note) && (
                        <p className="mt-0.5 text-12 text-secondary">{r.outcome_note || r.decision_note || r.note}</p>
                      )}
                    </td>
                    <td className="px-3 py-2 text-12 whitespace-nowrap text-secondary">
                      {nameOf(r.requested_by_id)}
                      <span className="block text-tertiary">{renderFormattedDate(r.created_at)}</span>
                    </td>
                    {filter !== "pending" && (
                      <td className="px-3 py-2 text-12 text-secondary">
                        {r.module?.name ?? "—"}
                        {r.service && <span className="block text-tertiary">{r.service.name}</span>}
                        {r.run && <span className="block text-tertiary">{r.run.name}</span>}
                      </td>
                    )}
                    {filter !== "pending" && filter !== "declined" && (
                      <td className="px-3 py-2 text-12 text-secondary">{nameOf(r.assigned_qa_id)}</td>
                    )}
                    {filter === "accepted" && (
                      <td className="px-3 py-2 text-12 text-secondary">
                        {r.due_date ? renderFormattedDate(r.due_date) : "—"}
                      </td>
                    )}
                    {filter === "done" && (
                      <td className="px-3 py-2">
                        <span
                          className={cn(
                            "rounded px-2 py-0.5 text-12 font-semibold capitalize",
                            OUTCOME_CLASS[r.outcome]
                          )}
                        >
                          {r.outcome}
                        </span>
                      </td>
                    )}
                    <td className="px-3 py-2">
                      <div className="flex justify-end gap-1.5">
                        {r.status === "pending" && decides && (
                          <>
                            <Button
                              size="sm"
                              variant="primary"
                              prependIcon={<Check className="h-3.5 w-3.5" />}
                              onClick={() => setDialog({ kind: "accept", request: r })}
                            >
                              Accept
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              prependIcon={<X className="h-3.5 w-3.5" />}
                              onClick={() => setDialog({ kind: "decline", request: r })}
                            >
                              Decline
                            </Button>
                          </>
                        )}
                        {r.status === "accepted" && (mine || decides) && (
                          <Button size="sm" variant="primary" onClick={() => setDialog({ kind: "done", request: r })}>
                            Record outcome
                          </Button>
                        )}
                        {(r.status === "done" || r.status === "declined") && decides && (
                          <Button
                            size="sm"
                            variant="secondary"
                            prependIcon={<RotateCcw className="h-3.5 w-3.5" />}
                            onClick={() => void act(r, { action: "reopen" })}
                          >
                            Reopen
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
});
