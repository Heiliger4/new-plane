import { observer } from "mobx-react";
import { Rocket } from "lucide-react";
import { useParams } from "next/navigation";
// plane imports
import { Button } from "@plane/propel/button";
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { useReleasePermissions } from "@/components/project-releases/helpers";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectRelease } from "@/hooks/store/use-project-release";
import { useAppRouter } from "@/hooks/use-app-router";

export const ProjectReleasesListHeader = observer(function ProjectReleasesListHeader() {
  const router = useAppRouter();
  const { workspaceSlug, projectId } = useParams();
  const { currentProjectDetails, loader } = useProject();
  const { toggleCreateModal } = useProjectRelease();
  const { canEdit } = useReleasePermissions(workspaceSlug?.toString() ?? "", projectId?.toString() ?? "");

  if (!workspaceSlug || !projectId) return null;

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs onBack={router.back} isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug.toString()} projectId={projectId.toString()} />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Releases"
                href={`/${workspaceSlug}/projects/${projectId}/releases`}
                icon={<Rocket className="h-4 w-4 text-tertiary" />}
                isLast
              />
            }
            isLast
          />
        </Breadcrumbs>
      </Header.LeftItem>
      {currentProjectDetails?.release_view && canEdit && (
        <Header.RightItem>
          <Button variant="primary" size="lg" onClick={() => toggleCreateModal(true)}>
            <div className="block sm:hidden">Add</div>
            <div className="hidden sm:block">Add Release</div>
          </Button>
        </Header.RightItem>
      )}
    </Header>
  );
});
