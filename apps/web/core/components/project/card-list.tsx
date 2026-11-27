import { observer } from "mobx-react";
import { CirclePause, CirclePlay } from "lucide-react";
// plane imports
import { EUserPermissionsLevel, EUserPermissions } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/propel/empty-state";
import { ContentWrapper } from "@plane/ui";
// components
import { calculateTotalFilters, cn } from "@plane/utils";
import { ProjectsLoader } from "@/components/ui/loader/projects-loader";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useProjectFilter } from "@/hooks/store/use-project-filter";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { ProjectCard } from "./card";

type TProjectCardListProps = {
  totalProjectIds?: string[];
  filteredProjectIds?: string[];
};

export const ProjectCardList = observer(function ProjectCardList(props: TProjectCardListProps) {
  const { totalProjectIds: totalProjectIdsProps, filteredProjectIds: filteredProjectIdsProps } = props;
  // plane hooks
  const { t } = useTranslation();
  // store hooks
  const { toggleCreateProjectModal } = useCommandPalette();
  const {
    loader,
    fetchStatus,
    workspaceProjectIds: storeWorkspaceProjectIds,
    filteredProjectIds: storeFilteredProjectIds,
    getProjectById,
  } = useProject();
  const { currentWorkspaceDisplayFilters, currentWorkspaceFilters } = useProjectFilter();
  const { allowPermissions } = useUserPermissions();

  // derived values
  const workspaceProjectIds = totalProjectIdsProps ?? storeWorkspaceProjectIds;
  const filteredProjectIds = filteredProjectIdsProps ?? storeFilteredProjectIds;

  // permissions
  // only workspace admins create projects
  const canPerformEmptyStateActions = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  if (!filteredProjectIds || !workspaceProjectIds || loader === "init-loader" || fetchStatus !== "complete")
    return <ProjectsLoader />;

  if (workspaceProjectIds?.length === 0 && !currentWorkspaceDisplayFilters?.archived_projects)
    return (
      <EmptyStateDetailed
        title={t("workspace_projects.empty_state.general.title")}
        description={t("workspace_projects.empty_state.general.description")}
        assetKey="project"
        assetClassName="size-40"
        actions={[
          {
            label: t("workspace_projects.empty_state.general.primary_button.text"),
            onClick: () => {
              toggleCreateProjectModal(true);
            },
            disabled: !canPerformEmptyStateActions,
            variant: "primary",
          },
        ]}
      />
    );

  if (filteredProjectIds.length === 0)
    return (
      <EmptyStateDetailed
        title={
          currentWorkspaceDisplayFilters?.archived_projects &&
          calculateTotalFilters(currentWorkspaceFilters ?? {}) === 0
            ? t("workspace_empty_state.projects_archived.title")
            : t("common_empty_state.search.title")
        }
        description={
          currentWorkspaceDisplayFilters?.archived_projects &&
          calculateTotalFilters(currentWorkspaceFilters ?? {}) === 0
            ? t("workspace_empty_state.projects_archived.description")
            : t("common_empty_state.search.description")
        }
        assetKey={
          currentWorkspaceDisplayFilters?.archived_projects &&
          calculateTotalFilters(currentWorkspaceFilters ?? {}) === 0
            ? "archived-work-item"
            : "search"
        }
        assetClassName="size-40"
      />
    );

  // grouped by status: active first, then on hold (archived projects are one list of their own)
  const groups = currentWorkspaceDisplayFilters?.archived_projects
    ? [{ key: "all", label: "", icon: null, ids: filteredProjectIds }]
    : [
        {
          key: "active",
          label: "Active",
          icon: CirclePlay,
          ids: filteredProjectIds.filter((id) => getProjectById(id)?.status !== "on_hold"),
        },
        {
          key: "on_hold",
          label: "On hold",
          icon: CirclePause,
          ids: filteredProjectIds.filter((id) => getProjectById(id)?.status === "on_hold"),
        },
      ].filter((group) => group.ids.length > 0);

  return (
    <ContentWrapper>
      <div className="flex flex-col gap-8">
        {groups.map((group) => (
          <section key={group.key} className="flex flex-col gap-4">
            {group.icon && groups.length > 1 && (
              <h3 className="flex items-center gap-2 text-13 font-semibold text-secondary">
                <group.icon
                  className={cn("size-4", group.key === "on_hold" ? "text-warning-primary" : "text-success-primary")}
                />
                {group.label}
                <span className="rounded-full bg-layer-2 px-2 py-0.5 text-11 font-medium text-tertiary">
                  {group.ids.length}
                </span>
              </h3>
            )}
            <div className="grid grid-cols-1 gap-8 md:grid-cols-2 lg:grid-cols-3">
              {group.ids.map((projectId) => {
                const projectDetails = getProjectById(projectId);
                if (!projectDetails) return;
                return <ProjectCard key={projectDetails.id} project={projectDetails} />;
              })}
            </div>
          </section>
        ))}
      </div>
    </ContentWrapper>
  );
});
