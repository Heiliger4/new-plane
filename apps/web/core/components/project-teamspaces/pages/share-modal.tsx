import { useMemo } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import type { TProjectTeamPageAccessLevel } from "@plane/types";
// components
import { PageShareModalBase } from "@/components/pages/modals/page-share-modal-base";
// hooks
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
// local imports
import { TEAM_PAGE_ACCESS_OPTIONS, getPublicTeamPageUrl } from "./access";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  pageId: string;
};

const teamspaceService = new ProjectTeamspaceService();

/** 5-tier page sharing: private, teamspace, project, specific people and public link. */
export const TeamPageShareModal = observer(function TeamPageShareModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, teamspaceId, pageId } = props;
  const { shareTeamPage } = useProjectTeamspace();

  // the share endpoint is the only one returning the public token
  const { data: shareDetails, mutate } = useSWR(isOpen ? `PROJECT_TEAMSPACE_PAGE_SHARE_${pageId}` : null, () =>
    teamspaceService.getPageShare(workspaceSlug, projectId, teamspaceId, pageId)
  );
  // memoised: the dialog resets its selection whenever this object changes
  const current = useMemo(
    () =>
      shareDetails && {
        access_level: shareDetails.access_level,
        shared_user_ids: shareDetails.shared_user_ids,
        publicUrl: shareDetails.secret_token ? getPublicTeamPageUrl(shareDetails.secret_token) : null,
        canEdit: shareDetails.shared_can_edit ?? true,
      },
    [shareDetails]
  );

  return (
    <PageShareModalBase<TProjectTeamPageAccessLevel>
      isOpen={isOpen}
      onClose={onClose}
      projectId={projectId}
      options={TEAM_PAGE_ACCESS_OPTIONS}
      defaultLevel="teamspace"
      specificUsersLevel="specific_users"
      publicLevel="public"
      privateLevel="private"
      current={current}
      onSave={async (accessLevel, sharedUserIds, canEdit) => {
        const page = await shareTeamPage(workspaceSlug, projectId, teamspaceId, pageId, {
          access_level: accessLevel,
          ...(sharedUserIds ? { shared_user_ids: sharedUserIds } : {}),
          can_edit: canEdit,
        });
        await mutate(page, { revalidate: false });
      }}
    />
  );
});
