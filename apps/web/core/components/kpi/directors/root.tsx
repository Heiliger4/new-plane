import { useState } from "react";
import { observer } from "mobx-react";
import useSWR, { mutate as globalMutate } from "swr";
import { AlertTriangle, ChevronDown, Info, UserCheck } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IKPIDirectorRow, IKPIGlobalDirectorRow } from "@plane/types";
import { CustomSearchSelect, Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { getErrorMessage } from "@/components/performance/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
import { globalTeamsKey } from "@/components/project-teamspaces/global/use-global-teams";
// local imports
import { TeamspaceKPIRatingPanel } from "../teamspace/rating-panel";
import { ProjectsAndLeads } from "./projects-and-leads";
import { useKPICatalog } from "../use-kpi-catalog";

function DirectedTeamspace(props: { workspaceSlug: string; team: IKPIDirectorRow; defaultOpen: boolean }) {
  const { workspaceSlug, team, defaultOpen } = props;
  const { getUserDetails } = useMember();
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const leadNames = team.lead_ids.map((id) => getUserDetails(id)?.display_name ?? "Member");
  return (
    <div className="overflow-hidden rounded-lg border border-subtle bg-surface-1">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-layer-1"
        aria-expanded={isOpen}
      >
        <span className="space-y-0.5">
          <span className="block text-14 font-medium text-primary">{team.name}</span>
          <span className="block text-12 text-tertiary">
            {team.project_name} · {leadNames.length > 1 ? "Leads" : "Lead"}:{" "}
            {leadNames.length > 0 ? leadNames.join(", ") : "no lead yet"}
          </span>
        </span>
        <ChevronDown className={cn("h-4 w-4 text-tertiary transition-transform", { "rotate-180": isOpen })} />
      </button>
      {isOpen && (
        <div className="border-t border-subtle">
          <TeamspaceKPIRatingPanel
            workspaceSlug={workspaceSlug}
            projectId={team.project_id}
            teamspaceId={team.id}
            compact
            onlyRateable
          />
        </div>
      )}
    </div>
  );
}

/**
 * Settings → Directors: assign a director to each global teamspace, shared by every project that uses it, and
 * rate the leads of the teamspaces you direct.
 */
export const KPIDirectorsSettings = observer(function KPIDirectorsSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { getUserDetails } = useMember();
  const { data: currentUser } = useUser();
  const { getTemplate } = useKPICatalog(workspaceSlug);
  const [savingTeamId, setSavingTeamId] = useState<string | null>(null);
  const { data, mutate } = useSWR(`KPI_DIRECTORS_${workspaceSlug}`, () =>
    kpiFrameworkService.getDirectors(workspaceSlug)
  );

  if (!data)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="40px" />
        <Loader.Item height="240px" />
      </Loader>
    );

  const directed = data.directed_teams.filter((team) => !!currentUser && team.director_ids.includes(currentUser.id));
  const ceoIds = new Set(data.ceo_ids ?? []);

  /** the whole list of a teamspace's directors, saved as it is picked */
  const handleChange = async (team: IKPIGlobalDirectorRow, directorIds: string[]) => {
    setSavingTeamId(team.id);
    const names = directorIds.map((directorId) => getUserDetails(directorId)?.display_name ?? "Someone");
    try {
      await kpiFrameworkService.setDirectors(workspaceSlug, team.id, directorIds);
      await mutate();
      // project teamspaces show the global teamspace's directors
      void globalMutate(globalTeamsKey(workspaceSlug));
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Directors updated",
        message:
          names.length > 0
            ? `${names.join(", ")} ${names.length === 1 ? "rates" : "rate"} the leads of ${team.name} in every project.`
            : `${team.name} has no director now.`,
      });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not saved",
        message: getErrorMessage(error, "The director could not be changed."),
      });
    } finally {
      setSavingTeamId(null);
    }
  };

  return (
    <div className="space-y-8">
      {data.can_assign && (
        <section className="space-y-3">
          <div className="space-y-1">
            <h3 className="text-16 font-semibold text-primary">Assign directors</h3>
            <p className="max-w-3xl text-13 text-secondary">
              A director oversees a teamspace&apos;s leads and rates them every 15 days on the KPI rating dimensions.
              Directors are set for the whole workspace: every project that uses a teamspace shares them. A teamspace
              can have several directors (the first rating of a lead in each cycle is the one that counts) and one
              person can direct several teamspaces. Anyone whose role can rate team leads, such as the Director role,
              can be picked.
            </p>
          </div>
          {data.eligible_director_ids.length === 0 && (
            <p className="flex items-center gap-2 rounded-md bg-layer-1 px-3 py-2 text-13 text-secondary">
              <Info className="h-4 w-4 flex-shrink-0" />
              Nobody can be a director yet. Give someone the Director role on the Members page first.
            </p>
          )}
          <div className="overflow-x-auto rounded-lg border border-subtle bg-surface-1">
            <table className="w-full min-w-[760px] text-13">
              <thead className="bg-layer-1 text-left text-11 tracking-wide whitespace-nowrap text-tertiary uppercase">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Teamspace</th>
                  <th className="px-3 py-2.5 font-medium">Projects and leads</th>
                  <th className="px-3 py-2.5 font-medium">KPI template</th>
                  <th className="w-72 px-3 py-2.5 font-medium">Directors</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {data.teams.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-tertiary">
                      No teamspaces yet. Create one in Settings, Teamspaces first.
                    </td>
                  </tr>
                )}
                {data.teams.map((team) => {
                  // assignments made before the rules (never the C-Suite) are flagged
                  const ceoDirectors = team.director_ids.filter((directorId) => ceoIds.has(directorId));
                  return (
                    <tr key={team.id} className="hover:bg-layer-1/40">
                      <td className="px-4 py-3">
                        <span className="block font-medium text-primary">{team.name}</span>
                        <span className="block text-11 text-tertiary">{team.member_count} members</span>
                      </td>
                      <td className="px-3 py-3 text-secondary">
                        <ProjectsAndLeads projects={team.projects} />
                      </td>
                      <td className="px-3 py-3 text-secondary">
                        {getTemplate(team.kpi_template_key)?.name ?? team.kpi_template_key}
                      </td>
                      <td className="px-3 py-3">
                        <CustomSearchSelect
                          multiple
                          value={team.director_ids}
                          onChange={(next: string[]) => void handleChange(team, next)}
                          disabled={savingTeamId === team.id}
                          buttonClassName="w-full rounded-md border border-subtle px-2 py-1 text-13"
                          label={
                            <span className="flex min-w-0 items-center gap-1.5">
                              {team.director_ids.length > 0 ? (
                                <>
                                  <ButtonAvatars showTooltip userIds={team.director_ids} />
                                  <span className="truncate">
                                    {team.director_ids
                                      .map((directorId) => getUserDetails(directorId)?.display_name ?? "Someone")
                                      .join(", ")}
                                  </span>
                                </>
                              ) : (
                                <span className="text-tertiary">No director</span>
                              )}
                            </span>
                          }
                          options={data.eligible_director_ids.map((userId) => {
                            // the other teamspaces they direct, for information: a person may direct several
                            const alsoDirects = data.teams
                              .filter((other) => other.id !== team.id && other.director_ids.includes(userId))
                              .map((other) => other.name);
                            const name = getUserDetails(userId)?.display_name ?? "Member";
                            return {
                              value: userId,
                              query: name,
                              content: (
                                <span className="flex w-full items-center justify-between gap-2">
                                  <span className="flex min-w-0 items-center gap-1.5">
                                    <ButtonAvatars showTooltip={false} userIds={userId} />
                                    <span className="truncate">{name}</span>
                                  </span>
                                  {alsoDirects.length > 0 && (
                                    <span className="flex-shrink-0 truncate text-11 text-tertiary">
                                      Also directs {alsoDirects.join(", ")}
                                    </span>
                                  )}
                                </span>
                              ),
                            };
                          })}
                        />
                        {ceoDirectors.length > 0 && (
                          <p className="mt-1 flex items-center gap-1 text-11 text-warning-primary">
                            <AlertTriangle className="h-3 w-3 flex-shrink-0" />
                            C-Suite members can&apos;t be directors. Remove{" "}
                            {ceoDirectors.map((directorId) => getUserDetails(directorId)?.display_name).join(", ")}.
                          </p>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="space-y-3">
        <div className="space-y-1">
          <h3 className="flex items-center gap-2 text-16 font-semibold text-primary">
            <UserCheck className="h-4 w-4" /> Rate your team leads
          </h3>
          <p className="max-w-3xl text-13 text-secondary">
            The teamspaces you direct. Rate each lead every 15 days; the ratings feed their KPI score.
          </p>
        </div>
        {directed.length === 0 ? (
          <p className="rounded-md border border-dashed border-subtle px-4 py-6 text-center text-13 text-tertiary">
            You don&apos;t direct any teamspace yet.
          </p>
        ) : (
          <div className="space-y-3">
            {directed.map((team, index) => (
              <DirectedTeamspace key={team.id} workspaceSlug={workspaceSlug} team={team} defaultOpen={index === 0} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
});
