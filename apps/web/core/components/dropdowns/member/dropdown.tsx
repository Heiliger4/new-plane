import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import type { LucideIcon } from "lucide-react";
// hooks
import { useMember } from "@/hooks/store/use-member";
// local imports
import { MemberDropdownBase } from "./base";
import type { MemberDropdownProps } from "./types";

type TMemberDropdownProps = {
  icon?: LucideIcon;
  memberIds?: string[];
  onClose?: () => void;
  optionsClassName?: string;
  projectId?: string;
  renderByDefault?: boolean;
  /** an assignee picker: the project's members first, then everyone else in the workspace but guests */
  anyoneInWorkspace?: boolean;
} & MemberDropdownProps;

export const MemberDropdown = observer(function MemberDropdown(props: TMemberDropdownProps) {
  const { memberIds: propsMemberIds, projectId } = props;
  // router params
  const { workspaceSlug } = useParams();
  // store hooks
  const {
    getUserDetails,
    project: { getProjectMemberIds, fetchProjectMembers },
    workspace: { workspaceMemberIds, getWorkspaceMemberDetails },
  } = useMember();

  const projectMemberIds = projectId ? getProjectMemberIds(projectId, false) : null;
  const othersInWorkspace =
    props.anyoneInWorkspace && projectId
      ? (workspaceMemberIds ?? []).filter((id) => {
          const member = getWorkspaceMemberDetails(id);
          return !!member && member.role >= 15 && member.is_active !== false && !projectMemberIds?.includes(id);
        })
      : [];
  const memberIds = propsMemberIds
    ? propsMemberIds
    : projectId
      ? projectMemberIds && [...projectMemberIds, ...othersInWorkspace]
      : workspaceMemberIds;

  const onDropdownOpen = () => {
    if (!memberIds && projectId && workspaceSlug) fetchProjectMembers(workspaceSlug.toString(), projectId);
  };

  return (
    <MemberDropdownBase
      {...props}
      getUserDetails={getUserDetails}
      memberIds={memberIds ?? []}
      onDropdownOpen={onDropdownOpen}
    />
  );
});
