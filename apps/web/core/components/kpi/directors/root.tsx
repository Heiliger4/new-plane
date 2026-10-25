import { useState } from "react";
import { observer } from "mobx-react";
import useSWR, { mutate as globalMutate } from "swr";
import { AlertTriangle, ChevronDown, Info, UserCheck } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IKPIDirectorRow, IKPIGlobalDirectorRow } from "@plane/types";
import { CustomSelect, Loader } from "@plane/ui";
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

const NONE = "";

function DirectedTeamspace(props: { workspaceSlug: string; team: IKPIDirectorRow; defaultOpen: boolean }) {
  const { workspaceSlug, team, defaultOpen } = props;
  const { getUserDetails } = useMember();
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const lead = team.lead_id ? getUserDetails(team.lead_id) : undefined;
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
            {team.project_name} · Lead: {lead?.display_name ?? "no lead yet"}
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

  const directed = data.directed_teams.filter((team) => team.director_id === currentUser?.id);
  const ceoIds = new Set(data.ceo_ids ?? []);

  const handleChange = async (team: IKPIGlobalDirectorRow, directorId: string) => {
    setSavingTeamId(team.id);
    try {
      await kpiFrameworkService.setDirector(workspaceSlug, team.id, directorId || null);
      await mutate();
      // project teamspaces show the global teamspace's director
      void globalMutate(globalTeamsKey(workspaceSlug));
      setToast({
        type: TOAST_TYPE.SUCCESS,
        title: "Director updated",
        message: directorId
          ? `${getUserDetails(directorId)?.display_name ?? "The director"} now rates the leads of ${team.name} in every project.`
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
              Directors are set for the whole workspace: every project that uses a teamspace shares its director. Anyone
              whose role can rate team leads, such as the Director role, can be picked.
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
                  <th className="w-64 px-3 py-2.5 font-medium">Director</th>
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
                  const director = team.director_id ? getUserDetails(team.director_id) : undefined;
                  // assignments made before the rules (one teamspace per director, never the C-Suite) are flagged
                  const alsoDirects = team.director_id
                    ? data.teams.filter((other) => other.id !== team.id && other.director_id === team.director_id)
                    : [];
                  const isCeo = Boolean(team.director_id && ceoIds.has(team.director_id));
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
                        <CustomSelect
                          value={team.director_id ?? NONE}
                          label={
                            <span className="flex items-center gap-1.5 truncate">
                              {director ? (
                                <>
                                  <ButtonAvatars showTooltip={false} userIds={team.director_id} />
                                  {director.display_name}
                                </>
                              ) : (
                                <span className="text-tertiary">No director</span>
                              )}
                            </span>
                          }
                          onChange={(value: string) => void handleChange(team, value)}
                          disabled={savingTeamId === team.id}
                          buttonClassName="w-full rounded-md border border-subtle px-2 py-1 text-13"
                          input
                        >
                          <CustomSelect.Option value={NONE}>
                            <span className="text-tertiary">No director</span>
                          </CustomSelect.Option>
                          {data.eligible_director_ids.map((userId) => {
                            // a person directs one teamspace: someone directing another is shown, but can't be picked
                            const directs =
                              userId === team.director_id
                                ? undefined
                                : data.teams.find((other) => other.id !== team.id && other.director_id === userId);
                            const person = (
                              <span className="flex items-center gap-1.5">
                                <ButtonAvatars showTooltip={false} userIds={userId} />
                                {getUserDetails(userId)?.display_name ?? "Member"}
                              </span>
                            );
                            return directs ? (
                              <div
                                key={userId}
                                className="flex cursor-not-allowed items-center justify-between gap-2 rounded-sm px-1 py-1.5 text-placeholder"
                                title={`Remove them from ${directs.name} first`}
                              >
                                {person}
                                <span className="flex-shrink-0 text-11">Directs {directs.name}</span>
                              </div>
                            ) : (
                              <CustomSelect.Option key={userId} value={userId}>
                                {person}
                              </CustomSelect.Option>
                            );
                          })}
                        </CustomSelect>
                        {(isCeo || alsoDirects.length > 0) && (
                          <p className="mt-1 flex items-center gap-1 text-11 text-warning-primary">
                            <AlertTriangle className="h-3 w-3 flex-shrink-0" />
                            {isCeo
                              ? "C-Suite members can't be directors. Pick someone else."
                              : `Also directs ${alsoDirects.map((other) => other.name).join(", ")}. Keep one.`}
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
