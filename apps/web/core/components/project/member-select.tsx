import React from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { Ban } from "lucide-react";
import { EUserProjectRoles } from "@plane/types";
// plane ui
import { Avatar, AvatarGroup, CustomSearchSelect } from "@plane/ui";
// helpers
import { getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";

type Props = {
  value: any;
  onChange: (val: string) => void;
  isDisabled?: boolean;
  /** limits the choices to these people (they are project members too); leave out to offer every project member */
  memberIds?: string[];
};

export const MemberSelect = observer(function MemberSelect(props: Props) {
  const { value, onChange, isDisabled = false, memberIds } = props;
  // router
  const { projectId } = useParams();
  // store hooks
  const {
    project: { projectMemberIds, getProjectMemberDetails },
  } = useMember();

  const options = (memberIds ? projectMemberIds?.filter((userId) => memberIds.includes(userId)) : projectMemberIds)
    ?.map((userId) => {
      const memberDetails = projectId ? getProjectMemberDetails(userId, projectId.toString()) : null;

      if (!memberDetails?.member) return;
      const isGuest = memberDetails.role === EUserProjectRoles.GUEST;
      if (isGuest) return;

      return {
        value: `${memberDetails?.member.id}`,
        query: `${memberDetails?.member.display_name}`,
        content: (
          <div className="flex items-center gap-2">
            <Avatar name={memberDetails?.member.display_name} src={getFileURL(memberDetails?.member.avatar_url)} />
            {memberDetails?.member.display_name}
          </div>
        ),
      };
    })
    .filter((option) => !!option) as
    | {
        value: string;
        query: string;
        content: React.ReactNode;
      }[]
    | undefined;
  const selectedOption = projectId ? getProjectMemberDetails(value, projectId.toString()) : null;

  return (
    <CustomSearchSelect
      value={value}
      label={
        <div className="flex h-3.5 items-center gap-2">
          {selectedOption && (
            <Avatar name={selectedOption.member?.display_name} src={getFileURL(selectedOption.member?.avatar_url)} />
          )}
          {selectedOption ? (
            selectedOption.member?.display_name
          ) : (
            <div className="flex items-center gap-2">
              <Ban className="h-3.5 w-3.5 rotate-90 text-placeholder" />
              <span className="text-13 text-placeholder">None</span>
            </div>
          )}
        </div>
      }
      buttonClassName="!px-3 !py-2 bg-surface-1"
      options={
        options && [
          ...options,
          {
            value: "none",
            query: "none",
            content: (
              <div className="flex items-center gap-2">
                <Ban className="h-3.5 w-3.5 rotate-90 text-placeholder" />
                <span className="py-0.5 text-13 text-placeholder">None</span>
              </div>
            ),
          },
        ]
      }
      maxHeight="md"
      onChange={onChange}
      disabled={isDisabled}
    />
  );
});

type TMembersSelectProps = {
  value: string[];
  onChange: (value: string[]) => void;
  isDisabled?: boolean;
  /** limits the choices to these people (they are project members too); leave out to offer every project member */
  memberIds?: string[];
};

/** Several project members in one role: tick people in and out; the button shows everyone picked. */
export const MembersSelect = observer(function MembersSelect(props: TMembersSelectProps) {
  const { value, onChange, isDisabled = false, memberIds } = props;
  const { projectId } = useParams();
  const {
    project: { projectMemberIds, getProjectMemberDetails },
  } = useMember();

  const memberOf = (userId: string) => (projectId ? getProjectMemberDetails(userId, projectId.toString()) : null);
  const options = (memberIds ? projectMemberIds?.filter((userId) => memberIds.includes(userId)) : projectMemberIds)
    ?.map((userId) => memberOf(userId))
    .filter((member) => !!member?.member && member.role !== EUserProjectRoles.GUEST)
    .map((member) => ({
      value: `${member!.member.id}`,
      query: `${member!.member.display_name}`,
      content: (
        <div className="flex items-center gap-2">
          <Avatar name={member!.member.display_name} src={getFileURL(member!.member.avatar_url)} />
          {member!.member.display_name}
        </div>
      ),
    }));
  const picked = value.map((userId) => memberOf(userId)?.member).filter((member) => !!member);

  return (
    <CustomSearchSelect
      value={value}
      multiple
      label={
        <div className="flex min-h-3.5 items-center gap-2">
          {picked.length > 0 ? (
            <>
              <AvatarGroup size="md" max={3}>
                {picked.map((member) => (
                  <Avatar key={member.id} name={member.display_name} src={getFileURL(member.avatar_url)} />
                ))}
              </AvatarGroup>
              <span className="truncate">
                {picked.length === 1 ? picked[0].display_name : `${picked.length} people`}
              </span>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <Ban className="h-3.5 w-3.5 rotate-90 text-placeholder" />
              <span className="text-13 text-placeholder">None</span>
            </div>
          )}
        </div>
      }
      buttonClassName="!px-3 !py-2 bg-surface-1"
      options={options}
      maxHeight="md"
      onChange={(next: string[]) => onChange(next)}
      disabled={isDisabled}
    />
  );
});
