import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft, Pencil, Trash2 } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { AlertModalCore, EModalPosition, EModalWidth, Loader, ModalCore } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// services
import { qaService } from "@/services/qa.service";
// hooks
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { QaBugForm } from "./bug-create-page";
import { QaEmpty } from "./common";
import { useQaTrackerOptional } from "./tracker-context";
import { qaToastError } from "./helpers";
import { qaPath } from "./constants";
import { QaOptionBadge } from "./option-badge";
import { QaBugStatusControl, QaStatusHistory, QaStatusPill } from "./bug-status";
import { QaEvidenceList } from "./evidence-list";
import { useQaMembers, useQaPermissions } from "./use-qa";
import { QaTicketView } from "./helpdesk/inbox";

type Props = { workspaceSlug: string; projectId: string; bugId: string };

function Field(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">{props.label}</span>
      <div className="text-13 whitespace-pre-wrap text-primary">{props.children}</div>
    </div>
  );
}

function Detail(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1.5 text-13">
      <span className="text-tertiary">{props.label}</span>
      <span className="text-right text-primary">{props.children}</span>
    </div>
  );
}

/** Project → QA → Defects → one bug, on its own page: its QA details, where it was found, and its work item. */
export const QaBugPage = observer(function QaBugPage(props: Props) {
  const { workspaceSlug, projectId, bugId } = props;
  const { teams } = useGlobalTeams(workspaceSlug);
  const { nameOf } = useQaMembers(workspaceSlug, projectId);
  const { canEdit, isAdmin } = useQaPermissions(workspaceSlug, projectId, "issues");
  const router = useAppRouter();
  const { data: currentUser } = useUser();
  const currentUserId = currentUser?.id;
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const {
    data: bug,
    error,
    mutate,
  } = useSWR(`QA_BUG_${bugId}`, () => qaService.getBug(workspaceSlug, projectId, bugId));
  // a link to an issue of another tracker shows that tracker (its statuses, labels and severities)
  const trackerContext = useQaTrackerOptional();
  useEffect(() => {
    if (bug && trackerContext?.tracker && bug.tracker_id !== trackerContext.tracker.id)
      trackerContext.setTrackerId(bug.tracker_id);
  }, [bug, trackerContext]);

  if (error)
    return (
      <div className="p-page-x py-6">
        <QaEmpty title="Bug not found">
          <Link className="text-accent-primary" href={qaPath(workspaceSlug, projectId, "defects")}>
            Back to Defects
          </Link>
        </QaEmpty>
      </div>
    );
  if (!bug)
    return (
      <Loader className="space-y-3 p-page-x py-5">
        <Loader.Item height="60px" />
        <Loader.Item height="320px" />
      </Loader>
    );

  const canDelete = isAdmin || bug.reported_by_id === currentUserId;
  // a help desk ticket shows as a conversation with its caller
  const helpdesk = !!trackerContext?.tracker?.is_helpdesk && trackerContext.tracker.id === bug.tracker_id;
  const actions = (
    <div className="flex flex-wrap gap-2">
      {canEdit && (
        <Button
          variant="secondary"
          size={helpdesk ? "sm" : undefined}
          prependIcon={<Pencil className="h-3.5 w-3.5" />}
          onClick={() => setEditing(true)}
        >
          Edit
        </Button>
      )}
      {canDelete && (
        <Button
          variant="error-outline"
          size={helpdesk ? "sm" : undefined}
          prependIcon={<Trash2 className="h-3.5 w-3.5" />}
          onClick={() => setDeleting(true)}
        >
          Delete
        </Button>
      )}
    </div>
  );

  return (
    <div
      className={cn(
        "mx-auto flex w-full flex-col gap-5 px-page-x py-5",
        helpdesk ? "max-w-[1400px]" : "max-w-[1100px]"
      )}
    >
      <Link
        href={qaPath(workspaceSlug, projectId, "defects")}
        className="flex w-fit items-center gap-1.5 text-13 text-secondary hover:text-primary"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        {helpdesk ? "Tickets" : "Defects"}
      </Link>

      {!helpdesk && (
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-subtle pb-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-13 text-tertiary">
              <span className="font-medium text-secondary">{bug.key}</span>
              <QaStatusPill status={bug.status} />
              {bug.labels.map((key) => (
                <QaOptionBadge
                  key={key}
                  kind="label"
                  value={key}
                  className="rounded-full border border-subtle px-2 py-0.5 text-12"
                />
              ))}
              {bug.source_issue ? (
                <Link
                  href={`/${workspaceSlug}/browse/${bug.source_issue.key}/`}
                  className="hover:text-primary hover:underline"
                >
                  From {bug.source_issue.key}
                </Link>
              ) : (
                <span>{bug.source === "exploratory" ? "Found outside the test cases" : "From a failed case"}</span>
              )}
            </div>
            <h1 className="text-20 font-semibold text-primary">{bug.title}</h1>
            {bug.reported_by_id && (
              <p className="mt-1 text-13 text-tertiary">
                By <span className="font-medium text-secondary">{nameOf(bug.reported_by_id)}</span> ·{" "}
                {renderFormattedDate(bug.created_at)}
              </p>
            )}
          </div>
          {actions}
        </div>
      )}
      <ModalCore
        isOpen={editing}
        handleClose={() => setEditing(false)}
        position={EModalPosition.TOP}
        width={EModalWidth.XXL}
      >
        {editing && (
          <QaBugForm
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            variant="modal"
            bug={bug}
            onCancel={() => setEditing(false)}
            onSaved={(saved) => {
              setEditing(false);
              void mutate(saved, { revalidate: true });
            }}
          />
        )}
      </ModalCore>
      <AlertModalCore
        isOpen={deleting}
        handleClose={() => !isDeleting && setDeleting(false)}
        handleSubmit={() => {
          setIsDeleting(true);
          qaService
            .deleteBug(workspaceSlug, projectId, bug.id)
            .then(() => {
              router.push(qaPath(workspaceSlug, projectId, "defects"));
              return undefined;
            })
            .catch((e: unknown) => qaToastError(e, "Not deleted"))
            .finally(() => setIsDeleting(false));
        }}
        isSubmitting={isDeleting}
        title={`Delete ${bug.key}?`}
        content={
          helpdesk ? (
            <>The ticket and its conversation are removed.</>
          ) : (
            <>The bug, its evidence and its history are removed. Its failed case can get a new bug.</>
          )
        }
        primaryButtonText={{ loading: "Deleting", default: "Delete" }}
        secondaryButtonText="Cancel"
      />

      {helpdesk ? (
        <div className="flex h-[calc(100vh-210px)] min-h-[480px] overflow-hidden rounded-lg border border-subtle">
          <QaTicketView
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            bugId={bug.id}
            actions={actions}
            onChanged={() => void mutate()}
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="flex min-w-0 flex-col gap-5">
            {bug.description && <Field label="Description">{bug.description}</Field>}
            {bug.steps && <Field label="Steps to reproduce">{bug.steps}</Field>}
            {bug.expected_result && <Field label="Expected result">{bug.expected_result}</Field>}
            {bug.actual_result && <Field label="Actual result">{bug.actual_result}</Field>}
            {!bug.steps && !bug.expected_result && !bug.actual_result && (
              <p className="text-13 text-tertiary">No steps or results were written for this bug.</p>
            )}
          </div>
          <aside className="flex flex-col gap-5">
            <div className="rounded-lg border border-subtle p-3">
              <QaBugStatusControl
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                bugId={bug.id}
                status={bug.status}
                disabled={!canEdit}
                allowedStatusIds={bug.allowed_status_ids}
                canChange={bug.can_change}
                onChanged={(updated) => void mutate(updated, { revalidate: false })}
              />
            </div>
            <div className="rounded-lg bg-layer-1 px-3 py-2">
              <Detail label="Severity">
                <QaOptionBadge kind="severity" value={bug.severity} empty="Not set" />
              </Detail>
              <Detail label="Priority">
                <QaOptionBadge kind="priority" value={bug.priority} empty="Not set" />
              </Detail>
              <Detail label="Team">
                {teams
                  .filter((t) => (bug.team_ids ?? [bug.team_id]).includes(t.id))
                  .map((t) => t.name)
                  .join(", ") || "No team"}
              </Detail>
              <Detail label="Assignees">
                {bug.assignee_ids.length ? bug.assignee_ids.map((id) => nameOf(id)).join(", ") : "No one yet"}
              </Detail>
              {bug.service_name && <Detail label="Service">{bug.service_name}</Detail>}
              {bug.cases.length > 0 && (
                <Detail label="Test cases">
                  <span className="flex flex-col items-end gap-0.5">
                    {bug.cases.map((c) => (
                      <span key={c.id} className="max-w-56 truncate" title={c.title}>
                        {c.key} · {c.title}
                      </span>
                    ))}
                  </span>
                </Detail>
              )}
              {bug.case && (
                <Detail label="Failed case">
                  <Link
                    className="text-accent-primary hover:underline"
                    href={qaPath(workspaceSlug, projectId, `defects/${bug.case.run_id}/${bug.case.case_id}`)}
                  >
                    {bug.case.key} · {bug.case.run_name}
                  </Link>
                </Detail>
              )}
              {bug.found_in_build && <Detail label="Found in build">{bug.found_in_build}</Detail>}
              {bug.environment && <Detail label="Environment">{bug.environment}</Detail>}
              <Detail label="Author">
                {bug.reported_by_id ? nameOf(bug.reported_by_id) : "—"} · {renderFormattedDate(bug.created_at)}
              </Detail>
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">Evidence</span>
              {bug.evidence.length ? (
                <QaEvidenceList evidence={bug.evidence} />
              ) : (
                <p className="text-12 text-tertiary">No evidence.</p>
              )}
            </div>
            <div className="flex flex-col gap-2">
              <span className="text-11 font-semibold tracking-wide text-tertiary uppercase">History</span>
              <QaStatusHistory history={bug.history ?? []} nameOf={nameOf} />
            </div>
          </aside>
        </div>
      )}
    </div>
  );
});
