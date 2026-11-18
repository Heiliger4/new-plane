import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Kanban, List, Plus, X } from "lucide-react";
// plane imports
import { STATE_GROUPS } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { PriorityIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import type { IProjectReleaseIssue, ISearchIssueResponse, TStateGroups } from "@plane/types";
import { Loader } from "@plane/ui";
import { cn, generateWorkItemLink, renderFormattedDate } from "@plane/utils";
// components
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { StateDropdown } from "@/components/dropdowns/state/dropdown";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
// services
import { IssueService } from "@/services/issue";
// local imports
import { getReleaseErrorMessage, useReleasePermissions } from "../helpers";
import { ReleaseProgressBar } from "../progress-bar";

type Props = { workspaceSlug: string; projectId: string; releaseId: string };
type TLayout = "list" | "board";

const issueService = new IssueService();
const BOARD_GROUPS: TStateGroups[] = ["backlog", "unstarted", "started", "on_hold", "completed", "cancelled"];

function ScopeIssueIdentifier(props: { issue: IProjectReleaseIssue }) {
  const { issue } = props;
  return (
    <span className="font-mono flex-shrink-0 text-12 text-tertiary">
      {issue.project__identifier}-{issue.sequence_id}
    </span>
  );
}

export const ProjectReleaseScopeRoot = observer(function ProjectReleaseScopeRoot(props: Props) {
  const { workspaceSlug, projectId, releaseId } = props;
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [layout, setLayout] = useState<TLayout>("list");
  const { getReleaseById, scopeMap, fetchScope, fetchRelease, addScopeIssues, removeScopeIssue } = useProjectRelease();
  const { canEdit } = useReleasePermissions(workspaceSlug, projectId);
  const release = getReleaseById(releaseId);
  const issues = scopeMap[releaseId];

  const { error, mutate } = useSWR(
    `PROJECT_RELEASE_SCOPE_${releaseId}`,
    () => fetchScope(workspaceSlug, projectId, releaseId),
    { refreshInterval: 15000 }
  );

  const handleAdd = async (data: ISearchIssueResponse[]) => {
    try {
      await addScopeIssues(
        workspaceSlug,
        projectId,
        releaseId,
        data.map((issue) => issue.id)
      );
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Success!",
        message: `${data.length} work item${data.length === 1 ? "" : "s"} added to the release.`,
      });
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(err) });
    }
  };

  const handleRemove = async (issue: IProjectReleaseIssue) => {
    try {
      await removeScopeIssue(workspaceSlug, projectId, releaseId, issue.id);
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(err) });
    }
  };

  const handleStateChange = async (issue: IProjectReleaseIssue, stateId: string) => {
    try {
      await issueService.patchIssue(workspaceSlug, projectId, issue.id, { state_id: stateId });
      // progress is derived from the scope's states, so refresh both
      await Promise.all([mutate(), fetchRelease(workspaceSlug, projectId, releaseId)]);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The state could not be changed." });
    }
  };

  if (!release) return null;

  const workItemHref = (issue: IProjectReleaseIssue) =>
    generateWorkItemLink({
      workspaceSlug,
      projectId,
      issueId: issue.id,
      projectIdentifier: issue.project__identifier,
      sequenceId: issue.sequence_id,
    });

  const renderRemove = (issue: IProjectReleaseIssue) =>
    canEdit && (
      <Tooltip tooltipContent="Remove from release">
        <button
          type="button"
          className="grid h-6 w-6 flex-shrink-0 place-items-center rounded text-tertiary hover:bg-layer-1 hover:text-danger-primary"
          onClick={() => void handleRemove(issue)}
          aria-label={`Remove ${issue.project__identifier}-${issue.sequence_id} from release`}
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </Tooltip>
    );

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <ExistingIssuesListModal
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        isOpen={isAddOpen}
        handleClose={() => setIsAddOpen(false)}
        searchParams={{}}
        shouldHideIssue={(issue) => !!issues?.some((scoped) => scoped.id === issue.id)}
        handleOnSubmit={handleAdd}
      />
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-page-x py-3">
        <div className="w-full max-w-xs">
          <ReleaseProgressBar progress={release} />
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-md border border-subtle p-0.5">
            {(["list", "board"] as TLayout[]).map((value) => {
              const Icon = value === "list" ? List : Kanban;
              return (
                <button
                  key={value}
                  type="button"
                  onClick={() => setLayout(value)}
                  className={cn("grid h-6 w-7 place-items-center rounded text-tertiary", {
                    "bg-layer-1 text-primary": layout === value,
                  })}
                  aria-label={value === "list" ? "List layout" : "Board layout"}
                  aria-pressed={layout === value}
                >
                  <Icon className="h-3.5 w-3.5" />
                </button>
              );
            })}
          </div>
          {canEdit && (
            <Button variant="primary" size="sm" onClick={() => setIsAddOpen(true)}>
              <Plus className="h-3.5 w-3.5" /> Add work items
            </Button>
          )}
        </div>
      </div>

      {error && !issues ? (
        <div className="grid flex-1 place-items-center text-13 text-secondary">
          The release scope could not be loaded. Please refresh the page.
        </div>
      ) : !issues ? (
        <Loader className="space-y-2 p-page-x py-4">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : issues.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 p-6 text-center">
          <h3 className="text-14 font-medium text-primary">No work items in this release yet</h3>
          <p className="max-w-md text-13 text-secondary">
            Add work items from this project to track what is shipping in {release.name}.
          </p>
        </div>
      ) : layout === "list" ? (
        <div className="flex-1 overflow-auto">
          <table className="w-full min-w-[720px] text-13">
            <thead className="sticky top-0 bg-surface-1 text-left text-12 text-tertiary">
              <tr className="border-b border-subtle">
                <th className="px-page-x py-2 font-medium">Work item</th>
                <th className="w-44 px-2 py-2 font-medium">State</th>
                <th className="w-24 px-2 py-2 font-medium">Priority</th>
                <th className="w-28 px-2 py-2 font-medium">Assignees</th>
                <th className="w-28 px-2 py-2 font-medium">Due date</th>
                <th className="w-10 px-2 py-2" aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {issues.map((issue) => (
                <tr key={issue.id} className="border-b border-subtle hover:bg-layer-transparent-hover">
                  <td className="px-page-x py-1.5">
                    <Link href={workItemHref(issue)} className="flex min-w-0 items-center gap-2">
                      <ScopeIssueIdentifier issue={issue} />
                      <span className="truncate text-primary">{issue.name}</span>
                    </Link>
                  </td>
                  <td className="px-2 py-1.5">
                    <div className="h-6">
                      <StateDropdown
                        projectId={projectId}
                        value={issue.state_id}
                        onChange={(stateId) => void handleStateChange(issue, stateId)}
                        buttonVariant="transparent-with-text"
                        disabled={!canEdit}
                      />
                    </div>
                  </td>
                  <td className="px-2 py-1.5">
                    <span className="flex items-center gap-1 text-secondary capitalize">
                      <PriorityIcon priority={issue.priority ?? "none"} size={12} withContainer />
                      {issue.priority ?? "none"}
                    </span>
                  </td>
                  <td className="px-2 py-1.5">
                    {issue.assignee_ids.length > 0 ? (
                      <ButtonAvatars showTooltip userIds={issue.assignee_ids} />
                    ) : (
                      <span className="text-tertiary">—</span>
                    )}
                  </td>
                  <td className="px-2 py-1.5 text-secondary">
                    {issue.target_date ? renderFormattedDate(issue.target_date) : "—"}
                  </td>
                  <td className="px-2 py-1.5">{renderRemove(issue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="flex flex-1 gap-3 overflow-x-auto p-page-x py-4">
          {BOARD_GROUPS.map((group) => {
            const groupIssues = issues.filter((issue) => issue.state__group === group);
            return (
              <div key={group} className="flex w-72 flex-shrink-0 flex-col gap-2">
                <div className="flex items-center gap-2 text-13 font-medium text-secondary">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: STATE_GROUPS[group].color }} />
                  {STATE_GROUPS[group].label}
                  <span className="text-tertiary">{groupIssues.length}</span>
                </div>
                <div className="flex flex-col gap-2 overflow-y-auto">
                  {groupIssues.map((issue) => (
                    <div key={issue.id} className="space-y-2 rounded-md border border-subtle bg-surface-1 p-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <Link href={workItemHref(issue)} className="min-w-0 space-y-1">
                          <ScopeIssueIdentifier issue={issue} />
                          <div className="line-clamp-2 text-13 text-primary">{issue.name}</div>
                        </Link>
                        {renderRemove(issue)}
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="h-6">
                          <StateDropdown
                            projectId={projectId}
                            value={issue.state_id}
                            onChange={(stateId) => void handleStateChange(issue, stateId)}
                            buttonVariant="border-with-text"
                            disabled={!canEdit}
                          />
                        </div>
                        <PriorityIcon priority={issue.priority ?? "none"} size={12} withContainer />
                        {issue.assignee_ids.length > 0 && <ButtonAvatars showTooltip userIds={issue.assignee_ids} />}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
});
