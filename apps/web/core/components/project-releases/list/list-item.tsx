import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { CalendarCheck2, CalendarClock, Pencil, Trash2 } from "lucide-react";
import { CustomMenu } from "@plane/ui";
import { renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useProjectRelease } from "@/hooks/store/use-project-release";
// local imports
import { DeleteProjectReleaseModal } from "../delete-release-modal";
import { useReleasePermissions } from "../helpers";
import { ReleaseProgressBar } from "../progress-bar";
import { ProjectReleaseModal } from "../release-modal";
import { ReleaseStatusBadge } from "../status-badge";

type Props = { workspaceSlug: string; projectId: string; releaseId: string };

export const ProjectReleaseListItem = observer(function ProjectReleaseListItem(props: Props) {
  const { workspaceSlug, projectId, releaseId } = props;
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const { getReleaseById } = useProjectRelease();
  const { canEdit, canDelete } = useReleasePermissions(workspaceSlug, projectId);
  const release = getReleaseById(releaseId);
  if (!release) return null;

  return (
    <div className="group flex flex-col gap-3 border-b border-subtle px-page-x py-3 hover:bg-layer-transparent-hover sm:flex-row sm:items-center">
      <ProjectReleaseModal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        data={release}
      />
      <DeleteProjectReleaseModal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        release={release}
      />
      <Link
        href={`/${workspaceSlug}/projects/${projectId}/releases/${release.id}`}
        className="flex min-w-0 flex-1 items-center gap-2"
      >
        <span className="truncate text-14 font-medium text-primary">{release.name}</span>
        {release.tag && (
          <span className="font-mono flex-shrink-0 rounded-md bg-layer-1 px-1.5 py-0.5 text-11 text-secondary">
            {release.tag}
          </span>
        )}
        <ReleaseStatusBadge status={release.status} />
      </Link>
      <div className="flex flex-wrap items-center gap-4 text-12 text-secondary">
        <div className="w-40">
          <ReleaseProgressBar progress={release} />
        </div>
        {release.status === "released" && release.actual_date ? (
          <span className="flex items-center gap-1" title="Released on">
            <CalendarCheck2 className="h-3.5 w-3.5" />
            {renderFormattedDate(release.actual_date)}
          </span>
        ) : release.target_date ? (
          <span className="flex items-center gap-1" title="Target date">
            <CalendarClock className="h-3.5 w-3.5" />
            {renderFormattedDate(release.target_date)}
          </span>
        ) : null}
        {release.lead_id && <ButtonAvatars showTooltip userIds={release.lead_id} />}
        {(canEdit || canDelete) && (
          <CustomMenu ellipsis placement="bottom-end" closeOnSelect>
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
        )}
      </div>
    </div>
  );
});
