import { observer } from "mobx-react";
import { ListChecks } from "lucide-react";
import { useParams } from "next/navigation";
// plane imports
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useAppRouter } from "@/hooks/use-app-router";

export const ProjectPlanHeader = observer(function ProjectPlanHeader() {
  const router = useAppRouter();
  const { workspaceSlug, projectId } = useParams();
  const { loader } = useProject();

  if (!workspaceSlug || !projectId) return null;

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs onBack={router.back} isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug.toString()} projectId={projectId.toString()} />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Plan"
                href={`/${workspaceSlug}/projects/${projectId}/plan`}
                icon={<ListChecks className="h-4 w-4 text-tertiary" />}
                isLast
              />
            }
            isLast
          />
        </Breadcrumbs>
      </Header.LeftItem>
    </Header>
  );
});
