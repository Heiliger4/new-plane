import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { MoreHorizontal, Pencil, Trash2, UserRound } from "lucide-react";
// plane imports
import { IconButton } from "@plane/propel/icon-button";
import { WorkItemsIcon } from "@plane/propel/icons";
import { Tooltip } from "@plane/propel/tooltip";
import { CustomMenu } from "@plane/ui";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// local imports
import { DeleteProjectTeamspaceModal } from "../delete-teamspace-modal";
import { ProjectTeamspaceLogo } from "../teamspace-logo";
import { ProjectTeamspaceModal } from "../teamspace-modal";

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  isAdmin: boolean;
};

export const ProjectTeamspaceListItem = observer(function ProjectTeamspaceListItem(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, isAdmin } = props;
  // states
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  // store hooks
  const { getTeamspaceById } = useProjectTeamspace();
  const { getUserDetails } = useMember();
  // derived values
  const teamspace = getTeamspaceById(teamspaceId);
  if (!teamspace) return null;
  const leadNames = teamspace.lead_ids.map((id) => getUserDetails(id)?.display_name ?? "Member");
  const progress =
    teamspace.work_item_count > 0
      ? Math.round((teamspace.completed_work_item_count / teamspace.work_item_count) * 100)
      : 0;

  return (
    <>
      <ProjectTeamspaceModal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        data={teamspace}
      />
      <DeleteProjectTeamspaceModal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        teamspace={teamspace}
      />
      <div className="group flex items-center gap-4 border-b border-subtle px-page-x py-4 hover:bg-layer-1">
        <Link
          href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspace.id}`}
          className="flex min-w-0 flex-1 items-center gap-3"
        >
          <ProjectTeamspaceLogo teamspace={teamspace} size={18} className="h-9 w-9" />
          <div className="min-w-0">
            <p className="truncate text-14 font-medium text-primary">{teamspace.name}</p>
            {teamspace.description && <p className="truncate text-12 text-tertiary">{teamspace.description}</p>}
          </div>
        </Link>
        <div className="flex items-center gap-3">
          <Tooltip
            tooltipContent={
              leadNames.length > 0 ? `${leadNames.length > 1 ? "Leads" : "Lead"}: ${leadNames.join(", ")}` : "No lead"
            }
          >
            <span className="relative flex">
              <ButtonAvatars showTooltip={false} userIds={teamspace.lead_ids} />
              {leadNames.length > 0 && (
                <span className="absolute -top-1 -left-1 grid h-3 w-3 place-items-center rounded-full bg-accent-primary text-on-color">
                  <UserRound className="h-2 w-2" />
                </span>
              )}
            </span>
          </Tooltip>
          <Tooltip
            tooltipContent={`${teamspace.member_ids.length} member${teamspace.member_ids.length === 1 ? "" : "s"}`}
          >
            <span className="hidden sm:flex">
              <ButtonAvatars showTooltip={false} userIds={teamspace.member_ids} />
            </span>
          </Tooltip>
          <Tooltip
            tooltipContent={`${teamspace.work_item_count} work item${teamspace.work_item_count === 1 ? "" : "s"} · ${progress}% completed`}
          >
            <span className="flex items-center gap-1 rounded-md border border-subtle px-2 py-0.5 text-12 text-secondary">
              <WorkItemsIcon className="h-3.5 w-3.5" />
              {teamspace.work_item_count}
            </span>
          </Tooltip>
        </div>
        {isAdmin && (
          <CustomMenu
            customButton={<IconButton variant="tertiary" size="lg" icon={MoreHorizontal} />}
            placement="bottom-end"
            closeOnSelect
          >
            <CustomMenu.MenuItem onClick={() => setIsEditOpen(true)} className="flex items-center gap-2">
              <Pencil className="h-3 w-3" />
              Edit
            </CustomMenu.MenuItem>
            <CustomMenu.MenuItem
              onClick={() => setIsDeleteOpen(true)}
              className="flex items-center gap-2 text-danger-primary"
            >
              <Trash2 className="h-3 w-3" />
              Delete
            </CustomMenu.MenuItem>
          </CustomMenu>
        )}
      </div>
    </>
  );
});
