import { useMemo } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EPageAccess } from "@plane/constants";
import type { TProjectPageShareLevel } from "@plane/types";
// components
import { PageShareModalBase } from "@/components/pages/modals/page-share-modal-base";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { ProjectPageService } from "@/services/page";
// store
import type { TPageInstance } from "@/store/pages/base-page";
// local imports
import { PROJECT_PAGE_SHARE_OPTIONS, getPublicProjectPageUrl } from "./access";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  page: TPageInstance;
};

const projectPageService = new ProjectPageService();

/** Private, specific people, project or public link sharing for a project page. */
export const ProjectPageShareModal = observer(function ProjectPageShareModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, page } = props;
  // "Specific people" may also be the project's guests (they only read it)
  const {
    project: { getProjectMemberIds },
  } = useMember();
  const shareableIds = getProjectMemberIds(projectId, true);
  const pageId = page.id ?? "";

  const { data: shareDetails, mutate } = useSWR(isOpen && pageId ? `PROJECT_PAGE_SHARE_${pageId}` : null, () =>
    projectPageService.fetchShare(workspaceSlug, projectId, pageId)
  );
  // memoised: the dialog resets its selection whenever this object changes
  const current = useMemo(
    () =>
      shareDetails && {
        access_level: shareDetails.access_level,
        shared_user_ids: shareDetails.shared_user_ids,
        publicUrl: shareDetails.secret_token ? getPublicProjectPageUrl(shareDetails.secret_token) : null,
        canEdit: shareDetails.can_edit ?? true,
      },
    [shareDetails]
  );

  return (
    <PageShareModalBase<TProjectPageShareLevel>
      isOpen={isOpen}
      onClose={onClose}
      projectId={projectId}
      memberIds={shareableIds ?? undefined}
      options={PROJECT_PAGE_SHARE_OPTIONS}
      defaultLevel={page.access === EPageAccess.PRIVATE ? "private" : "project"}
      specificUsersLevel="specific_users"
      publicLevel="public"
      privateLevel="private"
      current={current}
      onSave={async (accessLevel, sharedUserIds, canEdit) => {
        const details = await projectPageService.updateShare(workspaceSlug, projectId, pageId, {
          access_level: accessLevel,
          ...(sharedUserIds ? { shared_user_ids: sharedUserIds } : {}),
          can_edit: canEdit,
        });
        // keep the public/private badge in the pages list in step with the new tier
        page.mutateProperties({ access: details.access, shared_can_edit: details.can_edit }, false);
        await mutate(details, { revalidate: false });
      }}
    />
  );
});
