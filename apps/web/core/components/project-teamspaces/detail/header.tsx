import { useState } from "react";
import { observer } from "mobx-react";
import { useParams, usePathname } from "next/navigation";
import { ChevronDown, Gauge, Link2, MoreHorizontal, PanelRight, Pencil, Trash2 } from "lucide-react";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { IconButton } from "@plane/propel/icon-button";
import { CycleIcon, PageIcon, TeamsIcon, ViewsIcon, WorkItemsIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import { EUserProjectRoles } from "@plane/types";
import { Breadcrumbs, CustomMenu, Header } from "@plane/ui";
import { cn, copyUrlToClipboard } from "@plane/utils";
// components
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { DeleteProjectTeamspaceModal } from "../delete-teamspace-modal";
import { ProjectTeamspaceLogo } from "../teamspace-logo";
import { ProjectTeamspaceModal } from "../teamspace-modal";

const OverviewIcon = ({ className }: { className?: string }) => <TeamsIcon className={className} />;

export const TEAMSPACE_TABS = [
  { key: "overview", label: "Overview", path: "", icon: OverviewIcon },
  { key: "work-items", label: "Work items", path: "work-items", icon: WorkItemsIcon },
  { key: "cycles", label: "Sprint Overview", path: "cycles", icon: CycleIcon },
  { key: "views", label: "Views", path: "views", icon: ViewsIcon },
  { key: "pages", label: "Pages", path: "pages", icon: PageIcon },
  { key: "kpi", label: "KPI", path: "kpi", icon: Gauge },
] as const;

export const useActiveTeamspaceTab = () => {
  const pathname = usePathname();
  const { workspaceSlug, projectId, teamspaceId } = useParams();
  const baseHref = `/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}`;
  const activeTab =
    TEAMSPACE_TABS.find((tab) => tab.path && pathname.includes(`${baseHref}/${tab.path}`)) ?? TEAMSPACE_TABS[0];
  return { baseHref, activeTab };
};

export const ProjectTeamspaceDetailHeader = observer(function ProjectTeamspaceDetailHeader() {
  // states
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  // router
  const router = useAppRouter();
  const { workspaceSlug, projectId, teamspaceId } = useParams();
  const { baseHref, activeTab } = useActiveTeamspaceTab();
  // store hooks
  const { loader } = useProject();
  const { getTeamspaceById, isInfoPanelOpen, toggleInfoPanel } = useProjectTeamspace();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const teamspace = teamspaceId ? getTeamspaceById(teamspaceId.toString()) : undefined;
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT);

  if (!workspaceSlug || !projectId || !teamspaceId) return null;

  const handleCopyLink = () =>
    void copyUrlToClipboard(baseHref.slice(1)).then(() =>
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Link copied", message: "Teamspace link copied to clipboard." })
    );

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs onBack={router.back} isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug.toString()} projectId={projectId.toString()} />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Teamspaces"
                href={`/${workspaceSlug}/projects/${projectId}/teamspaces`}
                icon={<TeamsIcon className="h-4 w-4 text-tertiary" />}
              />
            }
          />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label={teamspace?.name ?? "Teamspace"}
                href={baseHref}
                icon={teamspace ? <ProjectTeamspaceLogo teamspace={teamspace} size={12} /> : undefined}
              />
            }
          />
          <Breadcrumbs.Item
            isLast
            component={
              <CustomMenu
                placement="bottom-start"
                closeOnSelect
                customButton={
                  <span className="flex items-center gap-1.5 rounded-md px-1.5 py-1 text-13 font-medium text-primary hover:bg-layer-1">
                    <activeTab.icon className="h-4 w-4 text-tertiary" />
                    {activeTab.label}
                    <ChevronDown className="h-3.5 w-3.5 text-tertiary" />
                  </span>
                }
              >
                {TEAMSPACE_TABS.map((tab) => (
                  <CustomMenu.MenuItem
                    key={tab.key}
                    onClick={() => router.push(tab.path ? `${baseHref}/${tab.path}` : baseHref)}
                    className={cn("flex items-center gap-2", { "text-primary": tab.key === activeTab.key })}
                  >
                    <tab.icon className="h-3.5 w-3.5" />
                    {tab.label}
                  </CustomMenu.MenuItem>
                ))}
              </CustomMenu>
            }
          />
        </Breadcrumbs>
      </Header.LeftItem>
      <Header.RightItem>
        <Tooltip tooltipContent={isInfoPanelOpen ? "Hide details" : "Show details"}>
          <IconButton
            variant="tertiary"
            size="lg"
            icon={PanelRight}
            onClick={() => toggleInfoPanel()}
            className={cn({ "bg-layer-1": isInfoPanelOpen })}
            aria-label="Toggle teamspace details"
          />
        </Tooltip>
        <Tooltip tooltipContent="Copy link">
          <IconButton variant="tertiary" size="lg" icon={Link2} onClick={handleCopyLink} aria-label="Copy link" />
        </Tooltip>
        {isAdmin && teamspace && (
          <>
            <CustomMenu
              customButton={<IconButton variant="tertiary" size="lg" icon={MoreHorizontal} aria-label="More actions" />}
              placement="bottom-end"
              closeOnSelect
            >
              <CustomMenu.MenuItem onClick={() => setIsEditOpen(true)} className="flex items-center gap-2">
                <Pencil className="h-3 w-3" /> Edit teamspace
              </CustomMenu.MenuItem>
              <CustomMenu.MenuItem
                onClick={() => setIsDeleteOpen(true)}
                className="flex items-center gap-2 text-danger-primary"
              >
                <Trash2 className="h-3 w-3" /> Delete teamspace
              </CustomMenu.MenuItem>
            </CustomMenu>
            <ProjectTeamspaceModal
              isOpen={isEditOpen}
              onClose={() => setIsEditOpen(false)}
              workspaceSlug={workspaceSlug.toString()}
              projectId={projectId.toString()}
              data={teamspace}
            />
            <DeleteProjectTeamspaceModal
              isOpen={isDeleteOpen}
              onClose={() => setIsDeleteOpen(false)}
              onDeleted={() => router.push(`/${workspaceSlug}/projects/${projectId}/teamspaces`)}
              workspaceSlug={workspaceSlug.toString()}
              projectId={projectId.toString()}
              teamspace={teamspace}
            />
          </>
        )}
      </Header.RightItem>
    </Header>
  );
});
