import { observer } from "mobx-react";
// plane imports
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// components
import { MemberPictureButton } from "@/components/core/profile-picture-viewer";
// hooks
import { useMember } from "@/hooks/store/use-member";

/** A person with their picture (a click enlarges it) and name; `compact` shows the picture only */
export const PersonChip = observer(function PersonChip(props: {
  memberId: string;
  subtitle?: string;
  compact?: boolean;
  size?: number;
}) {
  const { memberId, subtitle, compact = false, size = 24 } = props;
  const { getUserDetails } = useMember();
  const user = getUserDetails(memberId);
  if (!user) return null;
  const name = [user.first_name, user.last_name].filter(Boolean).join(" ") || user.display_name;
  const picture = (
    <MemberPictureButton memberId={memberId} subtitle={subtitle}>
      <Avatar name={user.display_name} src={getFileURL(user.avatar_url)} size={size} />
    </MemberPictureButton>
  );
  if (compact) return <span title={name}>{picture}</span>;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 rounded-full border border-subtle bg-surface-1 py-0.5 pr-2.5 pl-0.5"
      )}
    >
      {picture}
      <span className="text-12 font-medium text-primary">{name}</span>
      {subtitle && <span className="text-11 text-tertiary">{subtitle}</span>}
    </span>
  );
});
