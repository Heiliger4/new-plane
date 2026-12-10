import { observer } from "mobx-react";
// plane imports
import { EUserPermissions } from "@plane/constants";
import { cn } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";

/** Whether this person is a guest of the project (someone from outside the company, invited to it). */
export function useIsProjectGuest(userId: string | undefined, projectId: string | undefined) {
  const {
    project: { getProjectMemberDetails },
  } = useMember();
  if (!userId || !projectId) return { isGuest: false, organization: "" };
  const details = getProjectMemberDetails(userId, projectId);
  const email = details?.member?.email ?? "";
  return {
    isGuest: details?.role === EUserPermissions.GUEST,
    organization: email.includes("@") ? email.split("@")[1] : "",
  };
}

/** "Guest · their organisation", next to the name of an outside person. */
export const GuestBadge = observer(function GuestBadge(props: {
  userId: string | undefined;
  projectId: string | undefined;
  className?: string;
}) {
  const { isGuest, organization } = useIsProjectGuest(props.userId, props.projectId);
  if (!isGuest) return null;
  return (
    <span
      title="From outside the company, invited to this project as a guest"
      className={cn(
        "inline-flex items-center rounded border border-warning-strong bg-warning-subtle px-1.5 py-px text-11 font-medium whitespace-nowrap text-warning-primary",
        props.className
      )}
    >
      Guest{organization ? ` · ${organization}` : ""}
    </span>
  );
});
