import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
import { Bug } from "lucide-react";
// plane imports
import { Button, getButtonStyling } from "@plane/propel/button";
import { Tooltip } from "@plane/propel/tooltip";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { cn, sanitizeHTML } from "@plane/utils";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { QaBugForm } from "./bug-create-page";
import { qaPath } from "./constants";
import { QaModuleProvider, QaModuleSwitcher } from "./module-context";
import { QaTrackerProvider, QaTrackerSwitcher } from "./tracker-context";
import { qaKeys, useQaPermissions } from "./use-qa";

export const workItemDefectsKey = (issueId: string) => `QA_WORK_ITEM_DEFECTS_${issueId}`;
export const workItemDefectCountsKey = (projectId: string) => `QA_WORK_ITEM_DEFECT_COUNTS_${projectId}`;

/** The work item's description as plain text, paragraphs kept on their own lines. */
const plainText = (html: string) => sanitizeHTML(html.replace(/<\/(p|li|h[1-6]|blockquote)>|<br\s*\/?>/gi, "$&\n"));

/** The defects raised from a work item, in every tracker (only in projects with the Issue tracker on). */
const useWorkItemDefects = (workspaceSlug: string, projectId: string, issueId: string) => {
  const { getProjectById } = useProject();
  const enabled = !!getProjectById(projectId)?.qa_view;
  const { data } = useSWR(enabled ? workItemDefectsKey(issueId) : null, () =>
    qaService.listWorkItemDefects(workspaceSlug, projectId, issueId)
  );
  return enabled ? data : undefined;
};

/** Every work item's defect count in the project, in one request shared by every row that shows one. */
const useWorkItemDefectCounts = (workspaceSlug: string, projectId: string | undefined | null) => {
  const { getProjectById } = useProject();
  const enabled = !!projectId && !!getProjectById(projectId)?.qa_view;
  const { data } = useSWR(enabled ? workItemDefectCountsKey(projectId) : null, () =>
    qaService.getWorkItemDefectCounts(workspaceSlug, projectId as string)
  );
  return enabled ? data : undefined;
};

/**
 * On a work item card or row, in red once there are any: a work item's own defects; a parent's, the ones raised on its
 * sub-work items (defects are raised on sub-work items, not on the parent).
 */
export const WorkItemDefectCount = observer(function WorkItemDefectCount(props: {
  workspaceSlug: string;
  projectId: string | undefined | null;
  issueId: string;
  /** how many sub-work items it has: a parent counts its sub-work items' defects */
  subItemCount?: number;
  className?: string;
}) {
  const { workspaceSlug, projectId, issueId, subItemCount = 0, className } = props;
  const counts = useWorkItemDefectCounts(workspaceSlug, projectId)?.[issueId];
  const isParent = subItemCount > 0;
  // a parent: only its sub-work items' (any it was given itself, before that was refused, aren't counted)
  const shown = isParent ? (counts?.total ?? 0) - (counts?.own ?? 0) : (counts?.own ?? 0);
  if (!shown) return null;
  return (
    <Tooltip
      tooltipHeading="Defects"
      tooltipContent={isParent ? `${shown} in sub-work items` : `${shown}`}
      position="top"
    >
      <span
        className={cn(
          "flex flex-shrink-0 items-center gap-1 rounded-sm bg-danger-subtle px-1.5 py-0.5 text-11 font-medium text-danger-primary tabular-nums",
          className
        )}
      >
        <Bug className="size-3" strokeWidth={2} />
        {shown}
      </span>
    </Tooltip>
  );
});

/**
 * "Add to defect", beside Add sub-work item / Add relation / Add link / Attach: shown when the project's Issue tracker
 * settings turn it on for the work item's state. Opens the defect form, started from the work item.
 */
export const AddToDefectButton = observer(function AddToDefectButton(props: {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled?: boolean;
}) {
  const { workspaceSlug, projectId, issueId, disabled } = props;
  const { getProjectById } = useProject();
  const enabled = !!getProjectById(projectId)?.qa_view;
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const issue = getIssueById(issueId);
  const { data: settings } = useSWR(enabled ? qaKeys.settings(projectId) : null, () =>
    qaService.getSettings(workspaceSlug, projectId)
  );
  const { canEdit } = useQaPermissions(workspaceSlug, projectId);
  const { mutate } = useSWRConfig();
  const [open, setOpen] = useState(false);
  const defects = useWorkItemDefects(workspaceSlug, projectId, issueId);
  const count = defects?.length ?? 0;
  // a parent's defects are raised on its sub-work items
  if (!enabled || !issue || (issue.sub_issues_count ?? 0) > 0) return null;
  const states = settings?.defect_from_work_item_state_ids ?? [];
  const canAdd =
    !!settings &&
    canEdit &&
    settings.defect_from_work_item &&
    (!states.length || (!!issue.state_id && states.includes(issue.state_id)));
  // an open form stays open while the work item reloads
  if (!canAdd && !count && !open) return null;

  return (
    <>
      <div className="flex items-stretch">
        {canAdd && (
          <Button
            variant="secondary"
            size="lg"
            disabled={disabled}
            className={cn(
              "border-danger-subtle bg-danger-subtle text-danger-primary hover:bg-danger-subtle-hover",
              count > 0 && "rounded-r-none border-r-0"
            )}
            onClick={() => setOpen(true)}
          >
            <Bug className="h-3.5 w-3.5 flex-shrink-0" strokeWidth={2} />
            <span className="text-body-xs-medium">Add to defect</span>
          </Button>
        )}
        {count > 0 && (
          <Tooltip tooltipContent="Defects" position="bottom">
            <Link
              href={`${qaPath(workspaceSlug, projectId, "defects")}?work_item=${issueId}`}
              className={cn(
                getButtonStyling("secondary", "lg"),
                "gap-1 border-danger-subtle bg-danger-subtle px-2.5 text-danger-primary hover:bg-danger-subtle-hover",
                canAdd && "rounded-l-none"
              )}
            >
              {!canAdd && <Bug className="h-3.5 w-3.5 flex-shrink-0" strokeWidth={2} />}
              <span className="text-body-xs-medium text-danger-primary tabular-nums">{count}</span>
            </Link>
          </Tooltip>
        )}
      </div>
      <ModalCore
        isOpen={open}
        handleClose={() => setOpen(false)}
        position={EModalPosition.TOP}
        width={EModalWidth.XXXL}
      >
        {/* clicks in the dialog are not clicks outside the side peek */}
        <div data-prevent-outside-click>
          {open && (
            <QaTrackerProvider workspaceSlug={workspaceSlug} projectId={projectId}>
              <QaModuleProvider workspaceSlug={workspaceSlug} projectId={projectId}>
                <QaBugForm
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  variant="modal"
                  workItem={{ id: issue.id, name: issue.name, description: plainText(issue.description_html ?? "") }}
                  header={
                    <div className="mt-2 flex flex-wrap items-center gap-x-4">
                      <QaTrackerSwitcher workspaceSlug={workspaceSlug} projectId={projectId} />
                      <QaModuleSwitcher workspaceSlug={workspaceSlug} projectId={projectId} />
                    </div>
                  }
                  onCancel={() => setOpen(false)}
                  onCreated={() => {
                    setOpen(false);
                    void mutate(workItemDefectsKey(issueId));
                    void mutate(workItemDefectCountsKey(projectId));
                  }}
                />
              </QaModuleProvider>
            </QaTrackerProvider>
          )}
        </div>
      </ModalCore>
    </>
  );
});

/** On a work item: the defects raised from it, once there are any. */
export const WorkItemDefectsCard = observer(function WorkItemDefectsCard(props: {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
}) {
  const { workspaceSlug, projectId, issueId } = props;
  const defects = useWorkItemDefects(workspaceSlug, projectId, issueId);
  const [showAll, setShowAll] = useState(false);
  if (!defects?.length) return null;
  const shown = showAll ? defects : defects.slice(0, 3);

  return (
    <div className="rounded-lg border border-subtle p-3">
      <span className="flex items-center gap-1.5 text-13 font-medium text-primary">
        <Bug className="size-3.5 text-danger-primary" />
        Defects
        <span className="font-normal text-12 text-tertiary">{defects.length}</span>
      </span>
      <ul className="mt-2 flex flex-col gap-1.5">
        {shown.map((defect) => (
          <li key={defect.id}>
            <Link
              href={qaPath(workspaceSlug, projectId, `defects/bugs/${defect.id}`)}
              className="flex items-center gap-2 rounded-md px-1.5 py-1 text-12 hover:bg-layer-1"
            >
              <span className="flex-shrink-0 font-medium text-secondary">{defect.key}</span>
              <span className="min-w-0 flex-1 truncate text-primary">{defect.title}</span>
              {defect.cases.length > 0 && (
                <span className="flex-shrink-0 text-11 text-tertiary">
                  {defect.cases.length} case{defect.cases.length === 1 ? "" : "s"}
                </span>
              )}
              {defect.status && (
                <span className="flex flex-shrink-0 items-center gap-1 text-11 text-secondary">
                  <span className="size-2 rounded-full" style={{ backgroundColor: defect.status.color }} />
                  {defect.status.name}
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      {defects.length > 3 && (
        <button
          type="button"
          onClick={() => setShowAll(!showAll)}
          className="mt-1 px-1.5 text-12 text-tertiary hover:text-primary"
        >
          {showAll ? "See less" : `See more (${defects.length - 3})`}
        </button>
      )}
    </div>
  );
});
