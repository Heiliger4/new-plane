import { observer } from "mobx-react";
import useSWR from "swr";
import { Rocket } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { CustomSearchSelect } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectRelease } from "@/hooks/store/use-project-release";
// local imports
import { getReleaseErrorMessage } from "../helpers";
import { ReleaseStatusBadge } from "../status-badge";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled?: boolean;
  /** sidebar: full names; compact: chip with count for list/board cards; column: spreadsheet cell */
  variant?: "sidebar" | "compact" | "column";
  className?: string;
};

/** Loads the project's releases and work item links once per project; every property shares the SWR cache. */
export const useProjectReleaseData = (workspaceSlug: string, projectId: string, enabled: boolean) => {
  const { fetchReleases, fetchIssueReleaseMap } = useProjectRelease();
  useSWR(enabled ? `PROJECT_RELEASES_${workspaceSlug}_${projectId}` : null, () =>
    fetchReleases(workspaceSlug, projectId)
  );
  useSWR(enabled ? `PROJECT_RELEASE_ISSUE_MAP_${workspaceSlug}_${projectId}` : null, () =>
    fetchIssueReleaseMap(workspaceSlug, projectId)
  );
};

/** The Releases property of a work item. A work item can belong to several releases of its project. */
export const IssueReleaseSelect = observer(function IssueReleaseSelect(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled = false, variant = "sidebar", className } = props;
  const { getProjectById } = useProject();
  const { getProjectReleaseIds, getReleaseById, getIssueReleaseIds, setIssueReleases } = useProjectRelease();
  const isEnabled = !!getProjectById(projectId)?.release_view;
  useProjectReleaseData(workspaceSlug, projectId, isEnabled);

  if (!isEnabled) return null;

  const releaseIds = getProjectReleaseIds(projectId) ?? [];
  const value = getIssueReleaseIds(projectId, issueId).filter((id) => !!getReleaseById(id));
  const selected = value.map((id) => getReleaseById(id)).filter((release) => !!release);

  const options = releaseIds
    .map((id) => getReleaseById(id))
    .filter((release) => !!release)
    // cancelled releases stay selectable only if the work item is already in them
    .filter((release) => release.status !== "cancelled" || value.includes(release.id))
    .map((release) => ({
      value: release.id,
      query: `${release.name} ${release.tag}`,
      content: (
        <div className="flex w-full items-center justify-between gap-2">
          <span className="truncate">
            {release.name}
            {release.tag && <span className="font-mono ml-1 text-11 text-tertiary">{release.tag}</span>}
          </span>
          <ReleaseStatusBadge status={release.status} />
        </div>
      ),
    }));

  const handleChange = async (ids: string[]) => {
    try {
      await setIssueReleases(workspaceSlug, projectId, issueId, ids);
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getReleaseErrorMessage(error) });
    }
  };

  const names = selected.map((release) => release.name).join(", ");
  const button =
    variant === "sidebar" ? (
      <div className="flex min-h-7 w-full flex-wrap items-center gap-1 text-left text-body-xs-regular">
        {selected.length > 0 ? (
          selected.map((release) => (
            <span
              key={release.id}
              className="flex max-w-full items-center gap-1 rounded-md border border-subtle px-1.5 py-0.5 text-11 text-secondary"
            >
              <Rocket className="h-3 w-3 flex-shrink-0" />
              <span className="truncate">{release.name}</span>
            </span>
          ))
        ) : (
          <span className="text-placeholder">None</span>
        )}
      </div>
    ) : (
      <Tooltip tooltipHeading="Releases" tooltipContent={names || "None"} disabled={variant === "column"}>
        <div
          className={cn("flex h-full items-center gap-1 text-11 text-secondary", {
            "rounded-sm border-[0.5px] border-strong px-2": variant === "compact",
            "text-13": variant === "column",
          })}
        >
          <Rocket className="h-3 w-3 flex-shrink-0" />
          {variant === "column" ? (
            <span className={cn("truncate", { "text-placeholder": selected.length === 0 })}>{names || "None"}</span>
          ) : (
            selected.length > 0 && (
              <span className="max-w-32 truncate">
                {selected.length === 1 ? selected[0].name : `${selected.length} releases`}
              </span>
            )
          )}
        </div>
      </Tooltip>
    );

  return (
    <CustomSearchSelect
      value={value}
      onChange={(ids: string[]) => void handleChange(ids)}
      options={options}
      multiple
      disabled={disabled}
      noChevron
      className={cn(variant === "sidebar" && "w-full", className)}
      customButtonClassName={cn(variant !== "compact" && "w-full")}
      customButton={button}
      noResultsMessage="No releases in this project"
    />
  );
});
