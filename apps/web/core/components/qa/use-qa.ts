import { useEffect, useMemo } from "react";
import useSWR from "swr";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import type { TQaTab, TQaTestRun } from "@plane/types";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUserPermissions } from "@/hooks/store/user";
// services
import type { TQaResultFilters } from "@/services/qa.service";
import { qaService } from "@/services/qa.service";
// components
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// local imports
import { useQaTrackerOptional } from "./tracker-context";

const swrOptions = { revalidateOnFocus: false };

export const qaKeys = {
  settings: (projectId: string) => `QA_SETTINGS_${projectId}`,
  runs: (projectId: string, moduleId: string) => `QA_RUNS_${projectId}_${moduleId}`,
  services: (projectId: string, moduleId: string, runId?: string) =>
    `QA_SERVICES_${projectId}_${moduleId}_${runId ?? ""}`,
  summary: (runId: string) => `QA_SUMMARY_${runId}`,
  results: (runId: string, filters: TQaResultFilters) => `QA_RESULTS_${runId}_${JSON.stringify(filters)}`,
  evidence: (runId: string, caseId: string) => `QA_EVIDENCE_${runId}_${caseId}`,
  case: (caseId: string) => `QA_CASE_${caseId}`,
};

export const useQaSettings = (workspaceSlug: string, projectId: string) =>
  useSWR(qaKeys.settings(projectId), () => qaService.getSettings(workspaceSlug, projectId), swrOptions);

/** The test runs of a module (none until a module is known). */
export const useQaRuns = (workspaceSlug: string, projectId: string, moduleId: string | undefined) =>
  useSWR(
    moduleId ? qaKeys.runs(projectId, moduleId) : null,
    () => qaService.listRuns(workspaceSlug, projectId, moduleId!),
    swrOptions
  );

/** The services of a module, with their counts in the run when one is given. */
export const useQaServices = (workspaceSlug: string, projectId: string, moduleId: string | undefined, runId?: string) =>
  useSWR(
    moduleId ? qaKeys.services(projectId, moduleId, runId) : null,
    () => qaService.listServices(workspaceSlug, projectId, moduleId!, runId),
    swrOptions
  );

export const useQaSummary = (workspaceSlug: string, projectId: string, runId: string | undefined) =>
  useSWR(
    runId ? qaKeys.summary(runId) : null,
    () => qaService.getRunSummary(workspaceSlug, projectId, runId!),
    swrOptions
  );

export const useQaResults = (
  workspaceSlug: string,
  projectId: string,
  runId: string | undefined,
  filters: TQaResultFilters,
  enabled = true
) =>
  useSWR(
    runId && enabled ? qaKeys.results(runId, filters) : null,
    () => qaService.listResults(workspaceSlug, projectId, runId!, filters),
    { ...swrOptions, keepPreviousData: true }
  );

/** The run the QA pages show by default: the newest active run, else the newest planned, else the newest. */
export const pickDefaultRun = (runs: TQaTestRun[] | undefined): TQaTestRun | undefined =>
  runs?.find((r) => r.status === "active") ?? runs?.find((r) => r.status === "planned") ?? runs?.[0];

/** Who may do what in QA: members record results and add cases; admins change settings, import and delete. */
/**
 * What the person may do: isAdmin for project admins; canEdit for members, narrowed by the tracker's edit permission
 * on the given tab.
 */
export const useQaPermissions = (workspaceSlug: string, projectId: string, tab?: TQaTab) => {
  const { allowPermissions } = useUserPermissions();
  const tracker = useQaTrackerOptional()?.tracker;
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const isMember = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const tabEdit = tab && tracker?.access ? tracker.access[tab]?.edit !== false : true;
  return { isAdmin, canEdit: isMember && tabEdit };
};

/** The project's members (no guests), loaded if needed, for the QA pickers and names. */
export const useQaMembers = (workspaceSlug: string, projectId: string) => {
  const {
    getUserDetails,
    project: { getProjectMemberIds, fetchProjectMembers },
  } = useMember();
  const memberIds = getProjectMemberIds(projectId, false);
  useEffect(() => {
    if (memberIds === null) void fetchProjectMembers(workspaceSlug, projectId).catch(() => undefined);
  }, [memberIds, workspaceSlug, projectId, fetchProjectMembers]);
  return useMemo(() => {
    const members = (memberIds ?? [])
      .map((id) => getUserDetails(id))
      .filter((u): u is NonNullable<typeof u> => !!u)
      .map((u) => ({ id: u.id, name: u.display_name || u.first_name || u.email || "Member" }));
    // someone no longer in the project still shows by name (from the workspace's people)
    const nameOf = (id: string | null | undefined) => {
      if (!id) return "—";
      const member = members.find((m) => m.id === id);
      if (member) return member.name;
      const person = getUserDetails(id);
      return person ? person.display_name || person.first_name || "Member" : "Former member";
    };
    return { members, nameOf };
  }, [memberIds, getUserDetails]);
};

/**
 * Who may be picked as a QA in the current tracker: the project's members who are in one of the teamspaces the
 * tracker is tied to (Workspace settings, Issue tracker). A tracker tied to no teamspace takes every project member
 * (undefined: the people picker's own default).
 */
export const useQaTrackerMemberIds = (workspaceSlug: string, projectId: string): string[] | undefined => {
  const tracker = useQaTrackerOptional()?.tracker;
  const { teams } = useGlobalTeams(workspaceSlug);
  const {
    project: { getProjectMemberIds, fetchProjectMembers },
  } = useMember();
  const projectMemberIds = getProjectMemberIds(projectId, false);
  useEffect(() => {
    if (projectMemberIds === null) void fetchProjectMembers(workspaceSlug, projectId).catch(() => undefined);
  }, [projectMemberIds, workspaceSlug, projectId, fetchProjectMembers]);
  return useMemo(() => {
    const teamIds = tracker?.team_ids ?? [];
    if (!teamIds.length) return undefined;
    const inTeams = new Set(teams.filter((t) => teamIds.includes(t.id)).flatMap((t) => t.member_ids));
    return (projectMemberIds ?? []).filter((id) => inTeams.has(id));
  }, [tracker?.team_ids, teams, projectMemberIds]);
};
