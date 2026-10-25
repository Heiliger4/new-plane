import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Link2, Pencil, Rocket, Trash2 } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Breadcrumbs, CustomMenu, Header } from "@plane/ui";
import { copyUrlToClipboard } from "@plane/utils";
// components
import { CommonProjectBreadcrumbs } from "@/components/breadcrumbs/common";
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectRelease } from "@/hooks/store/use-project-release";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { DeleteProjectReleaseModal } from "../delete-release-modal";
import { useReleasePermissions } from "../helpers";
import { ProjectReleaseModal } from "../release-modal";
import { ReleaseStatusBadge } from "../status-badge";
import { useActiveReleaseTab } from "./tabs";

export const ProjectReleaseDetailHeader = observer(function ProjectReleaseDetailHeader() {
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const router = useAppRouter();
  const { workspaceSlug, projectId, releaseId } = useParams();
  const { baseHref } = useActiveReleaseTab();
  const { loader } = useProject();
  const { getReleaseById } = useProjectRelease();
  const { canEdit, canDelete } = useReleasePermissions(workspaceSlug?.toString() ?? "", projectId?.toString() ?? "");
  const release = releaseId ? getReleaseById(releaseId.toString()) : undefined;

  if (!workspaceSlug || !projectId || !releaseId) return null;
  const releasesHref = `/${workspaceSlug}/projects/${projectId}/releases`;

  const handleCopyLink = () =>
    void copyUrlToClipboard(baseHref.slice(1)).then(() =>
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Link copied", message: "Release link copied to clipboard." })
    );

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs onBack={router.back} isLoading={loader === "init-loader"}>
          <CommonProjectBreadcrumbs workspaceSlug={workspaceSlug.toString()} projectId={projectId.toString()} />
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label="Releases"
                href={releasesHref}
                icon={<Rocket className="h-4 w-4 text-tertiary" />}
              />
            }
          />
          <Breadcrumbs.Item isLast component={<BreadcrumbLink label={release?.name ?? "Release"} isLast />} />
        </Breadcrumbs>
        {release && <ReleaseStatusBadge status={release.status} className="ml-2" />}
      </Header.LeftItem>
      {release && (
        <Header.RightItem>
          <CustomMenu ellipsis placement="bottom-end" closeOnSelect>
            <CustomMenu.MenuItem onClick={handleCopyLink}>
              <span className="flex items-center gap-2">
                <Link2 className="h-3 w-3" /> Copy link
              </span>
            </CustomMenu.MenuItem>
            {canEdit && (
              <CustomMenu.MenuItem onClick={() => setIsEditOpen(true)}>
                <span className="flex items-center gap-2">
                  <Pencil className="h-3 w-3" /> Edit
                </span>
              </CustomMenu.MenuItem>
            )}
            {canDelete && (
              <CustomMenu.MenuItem onClick={() => setIsDeleteOpen(true)}>
                <span className="flex items-center gap-2 text-danger-primary">
                  <Trash2 className="h-3 w-3" /> Delete
                </span>
              </CustomMenu.MenuItem>
            )}
          </CustomMenu>
          <ProjectReleaseModal
            isOpen={isEditOpen}
            onClose={() => setIsEditOpen(false)}
            workspaceSlug={workspaceSlug.toString()}
            projectId={projectId.toString()}
            data={release}
          />
          <DeleteProjectReleaseModal
            isOpen={isDeleteOpen}
            onClose={() => setIsDeleteOpen(false)}
            onDeleted={() => router.push(releasesHref)}
            workspaceSlug={workspaceSlug.toString()}
            projectId={projectId.toString()}
            release={release}
          />
        </Header.RightItem>
      )}
    </Header>
  );
});
