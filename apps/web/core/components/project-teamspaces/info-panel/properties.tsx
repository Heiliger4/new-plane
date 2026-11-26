import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { ChevronRight, Gauge, UserCheck, UserRound } from "lucide-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { CycleIcon, PageIcon, ProjectIcon, ViewsIcon, WorkItemsIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EUserProjectRoles } from "@plane/types";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { KPITemplateSelect } from "@/components/kpi/template-select";
import { useKPICatalog } from "@/components/kpi/use-kpi-catalog";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { useGlobalTeams } from "../global/use-global-teams";
import { TeamspaceMembersNote } from "../members-note";
import { useTeamspaceProgress } from "../use-teamspace-progress";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

function EntityRow(props: { icon: ReactNode; label: string; value: ReactNode; href?: string }) {
  const { icon, label, value, href } = props;
  const content = (
    <>
      <span className="flex w-28 items-center gap-2 text-secondary">
        {icon}
        {label}
      </span>
      <span className="min-w-0 flex-1 truncate text-primary">{value}</span>
      {href && <ChevronRight className="h-4 w-4 text-tertiary" />}
    </>
  );
  return href ? (
    <Link href={href} className="-mx-2 flex items-center gap-2 rounded-md px-2 py-2 text-13 hover:bg-layer-1">
      {content}
    </Link>
  ) : (
    <div className="flex items-center gap-2 py-2 text-13">{content}</div>
  );
}

export const ProjectTeamspaceProperties = observer(function ProjectTeamspaceProperties(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const { getTeamspaceById, updateTeamspace } = useProjectTeamspace();
  const { getProjectById } = useProject();
  const {
    getUserDetails,
    workspace: { isDirector },
  } = useMember();
  const { allowPermissions } = useUserPermissions();
  const { progress } = useTeamspaceProgress(workspaceSlug, projectId, teamspaceId);
  const { getTemplate } = useKPICatalog(workspaceSlug);
  const teamspace = getTeamspaceById(teamspaceId);
  const { getTeam } = useGlobalTeams(teamspace?.global_team_id ? workspaceSlug : undefined);
  const project = getProjectById(projectId);
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  if (!teamspace) return null;
  const leadNames = teamspace.lead_ids.map((id) => getUserDetails(id)?.display_name).filter(Boolean);
  // the lead is one of the teamspace's members (the project's people in its department)
  const leadOptionIds = teamspace.member_ids.filter((id) => !isDirector(id));
  // set on the global teamspace in Settings, Directors, for every project
  const directorIds = getTeam(teamspace.global_team_id)?.director_ids ?? teamspace.director_ids;
  const baseHref = `/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}`;

  const handleLeadChange = async (leadIds: string[]) => {
    try {
      await updateTeamspace(workspaceSlug, projectId, teamspaceId, { lead_ids: leadIds });
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The lead could not be updated." });
    }
  };

  const handleUpdate = async (data: { kpi_template_key?: string }, message: string) => {
    try {
      await updateTeamspace(workspaceSlug, projectId, teamspaceId, data);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message });
    }
  };

  return (
    <div className="divide-y divide-subtle">
      <section className="pb-4">
        <h4 className="mb-2 text-13 font-medium text-primary">Properties</h4>
        <div className="flex items-center gap-2 py-2 text-13">
          <span className="flex w-28 items-center gap-2 text-secondary">
            <UserRound className="h-4 w-4" /> {teamspace.lead_ids.length > 1 ? "Leads" : "Lead"}
          </span>
          {isAdmin ? (
            <div className="h-7">
              <MemberDropdown
                projectId={projectId}
                memberIds={leadOptionIds}
                value={teamspace.lead_ids}
                onChange={(value) => void handleLeadChange(value)}
                multiple
                buttonVariant="transparent-with-text"
                placeholder="No lead"
                showUserDetails
              />
            </div>
          ) : (
            <span className="flex items-center gap-1.5 text-primary">
              <ButtonAvatars showTooltip={false} userIds={teamspace.lead_ids} />
              {leadNames.length > 0 ? leadNames.join(", ") : "No lead"}
            </span>
          )}
        </div>
        {isAdmin && (
          // explains an empty lead list: nobody from the department is in the project yet
          <TeamspaceMembersNote
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            departmentName={getTeam(teamspace.global_team_id)?.name ?? teamspace.name}
            memberIds={leadOptionIds}
            className="pb-1"
          />
        )}
        <div className="flex items-center gap-2 py-2 text-13">
          <span className="flex w-28 items-center gap-2 text-secondary">
            <UserCheck className="h-4 w-4" /> {directorIds.length > 1 ? "Directors" : "Director"}
          </span>
          {/* assigned in Settings, Directors; read-only here */}
          <span className="flex min-w-0 items-center gap-1.5 text-primary" title="Set in Settings, Directors">
            {directorIds.length > 0 && <ButtonAvatars showTooltip userIds={directorIds} />}
            <span className="truncate">
              {directorIds.length > 0
                ? directorIds.map((directorId) => getUserDetails(directorId)?.display_name ?? "Director").join(", ")
                : "No director"}
            </span>
          </span>
        </div>
        <div className="flex items-center gap-2 py-2 text-13">
          <span className="flex w-28 flex-shrink-0 items-center gap-2 text-secondary">
            <Gauge className="h-4 w-4" /> KPI template
          </span>
          {isAdmin && !teamspace.global_team_id ? (
            <div className="min-w-0 flex-1">
              <KPITemplateSelect
                workspaceSlug={workspaceSlug}
                value={teamspace.kpi_template_key}
                onChange={(key) =>
                  void handleUpdate({ kpi_template_key: key }, "The KPI template could not be updated.")
                }
                buttonClassName="border-none px-0"
              />
            </div>
          ) : (
            <span
              className="truncate text-primary"
              title={teamspace.global_team_id ? "Set on the global teamspace in Settings, Teamspaces" : undefined}
            >
              {getTemplate(teamspace.kpi_template_key)?.name ?? teamspace.kpi_template_key}
            </span>
          )}
        </div>
        {teamspace.description && (
          <p className="pt-2 text-13 whitespace-pre-wrap text-secondary">{teamspace.description}</p>
        )}
      </section>
      <section className="py-4">
        <h4 className="mb-1 text-13 font-medium text-primary">Linked entities</h4>
        <EntityRow icon={<ProjectIcon className="h-4 w-4" />} label="Project" value={project?.name ?? "-"} />
        <EntityRow
          icon={<WorkItemsIcon className="h-4 w-4" />}
          label="Work items"
          value={teamspace.work_item_count}
          href={`${baseHref}/work-items`}
        />
        <EntityRow
          icon={<CycleIcon className="h-4 w-4" />}
          label="Sprints"
          value={progress?.linked.cycles ?? "-"}
          href={`${baseHref}/cycles`}
        />
      </section>
      <section className="pt-4">
        <h4 className="mb-1 text-13 font-medium text-primary">Entities in the teamspace</h4>
        <EntityRow
          icon={<ViewsIcon className="h-4 w-4" />}
          label="Views"
          value={progress?.linked.views ?? "-"}
          href={`${baseHref}/views`}
        />
        <EntityRow
          icon={<PageIcon className="h-4 w-4" />}
          label="Pages"
          value={progress?.linked.pages ?? "-"}
          href={`${baseHref}/pages`}
        />
      </section>
    </div>
  );
});
