import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { ProfileChat } from "@/components/profile/chat";
import { ChatSidebar } from "@/components/profile/chat-sidebar";
// hooks
import { useUser } from "@/hooks/store/user";
import type { Route } from "./+types/page";

/** Profile → Chat: a private conversation between you and this person. */
function ProfileChatPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, userId } = params;
  const { data: currentUser } = useUser();
  if (currentUser && currentUser.id === userId) return null;
  return (
    <>
      <PageHead title="Chat" />
      <div className="flex h-[calc(100vh-9.5rem)] w-full gap-4 px-page-x py-4">
        <ChatSidebar workspaceSlug={workspaceSlug} activeUserId={userId} />
        <ProfileChat key={userId} workspaceSlug={workspaceSlug} userId={userId} />
      </div>
    </>
  );
}

export default observer(ProfileChatPage);
