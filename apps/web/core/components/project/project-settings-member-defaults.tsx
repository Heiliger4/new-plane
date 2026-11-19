import type { ReactNode } from "react";
import { useEffect } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IProject, IUserLite, IWorkspace } from "@plane/types";
import { Loader, ToggleSwitch } from "@plane/ui";
// constants
import { PROJECT_DETAILS } from "@plane/constants";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { MemberSelect } from "./member-select";

const defaultValues: Partial<IProject> = {
  project_lead: null,
  default_assignee: null,
};

type TDefaultSettingItemProps = {
  title: string;
  description: string;
  children: ReactNode;
};

function DefaultSettingItem({ title, description, children }: TDefaultSettingItemProps) {
  return (
    <div className="flex items-center justify-between gap-x-2">
      <div className="flex flex-col gap-0.5">
        <h4 className="text-13 font-medium">{title}</h4>
        <p className="text-11 text-tertiary">{description}</p>
      </div>
      <div className="w-full max-w-48 sm:max-w-64">{children}</div>
    </div>
  );
}

type TTeamspaceLeadsProps = {
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
};

/** A lead picker per teamspace on the dashboard, like the project lead; the lead is one of the teamspace's people. */
const TeamspaceLeads = observer(function TeamspaceLeads(props: TTeamspaceLeadsProps) {
  const { workspaceSlug, projectId, isAdmin } = props;
  const { getProjectTeamspaceIds, getTeamspaceById, fetchTeamspaces, updateTeamspace } = useProjectTeamspace();
  const {
    workspace: { isDirector },
  } = useMember();
  useSWR(`PROJECT_TEAMSPACES_${workspaceSlug}_${projectId}`, () => fetchTeamspaces(workspaceSlug, projectId));
  const teamspaces = (getProjectTeamspaceIds(projectId) ?? [])
    .map((teamspaceId) => getTeamspaceById(teamspaceId))
    .filter((teamspace) => teamspace?.appear_on_dashboard);

  const handleLeadChange = async (teamspaceId: string, leadId: string) => {
    try {
      await updateTeamspace(workspaceSlug, projectId, teamspaceId, { lead_id: leadId === "none" ? null : leadId });
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The lead could not be updated." });
    }
  };

  return teamspaces.map(
    (teamspace) =>
      teamspace && (
        <DefaultSettingItem
          key={teamspace.id}
          title={`${teamspace.name} Lead`}
          description={`Leads the ${teamspace.name} teamspace.`}
        >
          <MemberSelect
            value={teamspace.lead_id}
            onChange={(val: string) => void handleLeadChange(teamspace.id, val)}
            isDisabled={!isAdmin}
            memberIds={teamspace.member_ids.filter((memberId) => !isDirector(memberId))}
          />
        </DefaultSettingItem>
      )
  );
});

type TProjectSettingsMemberDefaultsProps = {
  workspaceSlug: string;
  projectId: string;
};

export const ProjectSettingsMemberDefaults = observer(function ProjectSettingsMemberDefaults(
  props: TProjectSettingsMemberDefaultsProps
) {
  const { workspaceSlug, projectId } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { allowPermissions } = useUserPermissions();

  const { currentProjectDetails, fetchProjectDetails, updateProject } = useProject();
  // derived values
  const isAdmin = allowPermissions(
    [EUserPermissions.ADMIN],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    currentProjectDetails?.id
  );
  // form info
  const { reset, control } = useForm<IProject>({ defaultValues });
  // fetching user members
  useSWR(
    workspaceSlug && projectId ? PROJECT_DETAILS(workspaceSlug, projectId) : null,
    workspaceSlug && projectId ? () => fetchProjectDetails(workspaceSlug, projectId) : null
  );

  useEffect(() => {
    if (!currentProjectDetails) return;

    reset({
      ...currentProjectDetails,
      default_assignee:
        (currentProjectDetails.default_assignee as IUserLite)?.id ?? currentProjectDetails.default_assignee,
      project_lead: (currentProjectDetails.project_lead as IUserLite)?.id ?? currentProjectDetails.project_lead,
      workspace: (currentProjectDetails.workspace as IWorkspace).id,
    });
  }, [currentProjectDetails, reset]);

  const submitChanges = async (formData: Partial<IProject>) => {
    if (!workspaceSlug || !projectId) return;

    reset({
      ...currentProjectDetails,
      default_assignee:
        (currentProjectDetails?.default_assignee as IUserLite)?.id ?? currentProjectDetails?.default_assignee,
      project_lead: (currentProjectDetails?.project_lead as IUserLite)?.id ?? currentProjectDetails?.project_lead,
      ...formData,
    });

    try {
      await updateProject(workspaceSlug, projectId, {
        default_assignee:
          formData.default_assignee === "none"
            ? null
            : (formData.default_assignee ?? currentProjectDetails?.default_assignee),
        project_lead:
          formData.project_lead === "none" ? null : (formData.project_lead ?? currentProjectDetails?.project_lead),
      });
      setToast({
        title: `${t("success")}!`,
        type: TOAST_TYPE.SUCCESS,
        message: t("project_settings.general.toast.success"),
      });
    } catch (err) {
      console.error(err);
    }
  };

  const toggleGuestViewAllIssues = async (value: boolean) => {
    if (!workspaceSlug || !projectId) return;

    try {
      await updateProject(workspaceSlug, projectId, {
        guest_view_all_features: value,
      });
      setToast({
        title: `${t("success")}!`,
        type: TOAST_TYPE.SUCCESS,
        message: t("project_settings.general.toast.success"),
      });
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="my-6 flex flex-col gap-y-6">
      <DefaultSettingItem title="Project Lead" description="Leads the project.">
        {currentProjectDetails ? (
          <Controller
            control={control}
            name="project_lead"
            render={({ field: { value } }) => (
              <MemberSelect
                value={value}
                onChange={(val: string) => {
                  submitChanges({ project_lead: val });
                }}
                isDisabled={!isAdmin}
              />
            )}
          />
        ) : (
          <Loader className="h-9 w-full">
            <Loader.Item width="100%" height="100%" />
          </Loader>
        )}
      </DefaultSettingItem>
      {currentProjectDetails?.teamspace_view && (
        <TeamspaceLeads workspaceSlug={workspaceSlug} projectId={projectId} isAdmin={isAdmin} />
      )}
      <DefaultSettingItem title="Default Assignee" description="New work items go to them.">
        {currentProjectDetails ? (
          <Controller
            control={control}
            name="default_assignee"
            render={({ field: { value } }) => (
              <MemberSelect
                value={value}
                onChange={(val: string) => {
                  submitChanges({ default_assignee: val });
                }}
                isDisabled={!isAdmin}
              />
            )}
          />
        ) : (
          <Loader className="h-9 w-full">
            <Loader.Item width="100%" height="100%" />
          </Loader>
        )}
      </DefaultSettingItem>
      {currentProjectDetails && (
        <DefaultSettingItem title="Guest access" description="Guests can view all work items.">
          <div className="flex items-center justify-end">
            <ToggleSwitch
              value={!!currentProjectDetails?.guest_view_all_features}
              onChange={() => toggleGuestViewAllIssues(!currentProjectDetails?.guest_view_all_features)}
              disabled={!isAdmin}
              size="sm"
            />
          </div>
        </DefaultSettingItem>
      )}
    </div>
  );
});
