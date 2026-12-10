import { observer } from "mobx-react";
import { WorkItemsIcon } from "@plane/propel/icons";
import { Breadcrumbs, Header } from "@plane/ui";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { PageHead } from "@/components/core/page-title";
import { WorkItemImport } from "@/components/issues/import/work-item-import";
// hooks
import { useProject } from "@/hooks/store/use-project";
import type { Route } from "./+types/page";

/** Project → Work items → Import from Excel */
function WorkItemImportPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  return (
    <>
      <PageHead title={project?.name ? `${project.name} - Import work items` : undefined} />
      <AppHeader
        header={
          <Header>
            <Header.LeftItem>
              <Breadcrumbs>
                <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug} projectId={projectId} />
                <Breadcrumbs.Item
                  component={
                    <BreadcrumbLink
                      label="Work Items"
                      href={`/${workspaceSlug}/projects/${projectId}/issues/`}
                      icon={<WorkItemsIcon className="h-4 w-4 text-tertiary" />}
                    />
                  }
                />
                <Breadcrumbs.Item component={<BreadcrumbLink label="Import from Excel" isLast />} isLast />
              </Breadcrumbs>
            </Header.LeftItem>
          </Header>
        }
      />
      <ContentWrapper>
        <WorkItemImport workspaceSlug={workspaceSlug} projectId={projectId} />
      </ContentWrapper>
    </>
  );
}

export default observer(WorkItemImportPage);
