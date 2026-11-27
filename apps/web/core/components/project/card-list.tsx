import { observer } from "mobx-react";
import { useState } from "react";
import { ChevronDown, CirclePause, CirclePlay } from "lucide-react";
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
    ? []
    : [
        {
          key: "active",
          label: "Active",
          hint: "In progress",
          icon: CirclePlay,
          ids: filteredProjectIds.filter((id) => getProjectById(id)?.status !== "on_hold"),
        },
        {
          key: "on_hold",
          label: "On hold",
          hint: "Paused for now",
          icon: CirclePause,
          ids: filteredProjectIds.filter((id) => getProjectById(id)?.status === "on_hold"),
        },
      ].filter((group) => group.ids.length > 0);

  const grid = (ids: string[]) => (
    <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
      {ids.map((projectId) => {
        const projectDetails = getProjectById(projectId);
        if (!projectDetails) return;
        return <ProjectCard key={projectDetails.id} project={projectDetails} />;
      })}
    </div>
  );

  return (
    <ContentWrapper>
      {groups.length === 0 ? (
        grid(filteredProjectIds)
      ) : (
        <div className="flex flex-col gap-6">
          {groups.map((group) => (
            <ProjectStatusGroup key={group.key} group={group}>
              {grid(group.ids)}
            </ProjectStatusGroup>
          ))}
        </div>
      )}
    </ContentWrapper>
  );
});

/** One status group on the Projects page: its own tinted panel with a coloured header; folds away */
function ProjectStatusGroup(props: {
  group: { key: string; label: string; hint: string; icon: typeof CirclePlay; ids: string[] };
  children: React.ReactNode;
}) {
  const { group, children } = props;
  const [open, setOpen] = useState(true);
  const onHold = group.key === "on_hold";
  const Icon = group.icon;
  return (
    <section
      className={cn("overflow-hidden rounded-2xl border", {
        "border-success-subtle bg-success-subtle/25": !onHold,
        "border-warning-subtle bg-warning-subtle/30": onHold,
      })}
    >
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        className={cn("flex w-full items-center gap-3 px-5 py-3.5 text-left", {
          "bg-success-subtle/60": !onHold,
          "bg-warning-subtle/70": onHold,
        })}
      >
        <span
          className={cn("grid size-9 place-items-center rounded-xl text-white shadow-raised-100", {
            "bg-success-primary": !onHold,
            "bg-warning-primary": onHold,
          })}
        >
          <Icon className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2">
            <span className="text-15 font-semibold text-primary">{group.label}</span>
            <span
              className={cn("rounded-full px-2 py-0.5 text-11 font-semibold text-white", {
                "bg-success-primary": !onHold,
                "bg-warning-primary": onHold,
              })}
            >
              {group.ids.length}
            </span>
          </span>
          <span className="block text-12 text-tertiary">{group.hint}</span>
        </span>
        <ChevronDown className={cn("size-4 text-tertiary transition-transform", { "-rotate-90": !open })} />
      </button>
      {open && <div className="p-5">{children}</div>}
    </section>
  );
}
