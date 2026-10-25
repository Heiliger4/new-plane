import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { cn } from "@plane/utils";

type Props = {
  workspaceSlug: string;
  projectId: string;
  /** the teamspace's department (global teamspace) */
  departmentName: string | undefined;
  /** the teamspace's members; undefined while loading */
  memberIds: string[] | undefined;
  className?: string;
};

/**
 * Shown when a project teamspace has no members: nobody in the project is in its department yet. Links to the
 * project's members settings. Renders nothing otherwise.
 */
export const TeamspaceMembersNote = observer(function TeamspaceMembersNote(props: Props) {
  const { workspaceSlug, projectId, departmentName, memberIds, className } = props;
  if (!memberIds || memberIds.length > 0 || !departmentName) return null;

  return (
    <p className={cn("text-11 text-tertiary", className)}>
      {`No one in this project is in ${departmentName} yet. Add people from ${departmentName} in `}
      <Link
        href={`/${workspaceSlug}/settings/projects/${projectId}/members`}
        className="text-accent-primary hover:underline"
      >
        Project settings, Members
      </Link>
      .
    </p>
  );
});
