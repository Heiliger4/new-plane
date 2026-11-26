import useSWR from "swr";
// plane imports
import { USER_PROFILE_DATA } from "@plane/constants";
import { ContentWrapper, Loader } from "@plane/ui";
// components
import { PageHead } from "@/components/core/page-title";
import { ProfileOverdueByProject } from "@/components/profile/overview/overdue";
// services
import { UserService } from "@/services/user.service";
import type { Route } from "./+types/page";

const userService = new UserService();

/** A person's overdue work items, grouped by the projects they're in (opened from the Overdue card). */
export default function ProfileOverduePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, userId } = params;
  // the same request as the summary, so coming from its card shows this at once
  const { data: userProfile } = useSWR(USER_PROFILE_DATA(workspaceSlug, userId), () =>
    userService.getUserProfileData(workspaceSlug, userId)
  );

  return (
    <>
      <PageHead title="Overdue" />
      <ContentWrapper className="space-y-4">
        <div>
          <h3 className="text-16 font-medium">
            Overdue {userProfile && <span className="text-danger-primary">({userProfile.overdue_issues ?? 0})</span>}
          </h3>
          <p className="text-13 text-tertiary">Open work items past their due date, by project, most overdue first.</p>
        </div>
        {userProfile ? (
          <ProfileOverdueByProject workspaceSlug={workspaceSlug} userProfile={userProfile} />
        ) : (
          <Loader className="space-y-3">
            <Loader.Item height="120px" />
            <Loader.Item height="120px" />
          </Loader>
        )}
      </ContentWrapper>
    </>
  );
}
