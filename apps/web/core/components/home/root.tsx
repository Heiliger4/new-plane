import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { ContentWrapper } from "@plane/ui";
// hooks
import { useHome } from "@/hooks/store/use-home";
import { useUserProfile, useUser } from "@/hooks/store/user";
// plane web imports
import { TourRoot } from "@/components/onboarding/tour/root";
import { EmployeeOfTheMonthMotionWidget } from "@/components/performance/dashboard/employee-of-the-month-widget";
import { HomeAnnouncement } from "@/components/announcement/home-announcement";
// local imports
import { DashboardWidgets } from "./home-dashboard-widgets";
import { UserGreetingsView } from "./user-greetings";
import { HomePeekOverviewsRoot } from "../issues/peek-overview/peek-overviews";

export const WorkspaceHomeView = observer(function WorkspaceHomeView() {
  // store hooks
  const { workspaceSlug } = useParams();
  const { data: currentUser } = useUser();
  const { data: currentUserProfile, updateTourCompleted } = useUserProfile();
  const { fetchWidgets } = useHome();

  useSWR(
    workspaceSlug ? `HOME_DASHBOARD_WIDGETS_${workspaceSlug}` : null,
    workspaceSlug ? () => fetchWidgets(workspaceSlug?.toString()) : null,
    {
      revalidateIfStale: true,
      revalidateOnFocus: false,
      revalidateOnReconnect: true,
    }
  );

  const handleTourCompleted = async () => {
    try {
      await updateTourCompleted();
    } catch (error) {
      console.error("Error updating tour completed", error);
    }
  };

  // TODO: refactor loader implementation
  return (
    <>
      {currentUserProfile && !currentUserProfile.is_tour_completed && (
        <div className="fixed top-0 left-0 z-20 grid h-full w-full place-items-center overflow-y-auto bg-backdrop transition-opacity">
          <TourRoot onComplete={handleTourCompleted} />
        </div>
      )}
      <>
        <HomePeekOverviewsRoot />
        <ContentWrapper className="scrollbar-hide bg-surface-1 px-page-x">
          {/* one wide column: the announcement, the sky greeting, the hall of fame, then the widgets as a bento grid */}
          <div className="mx-auto flex w-full max-w-[1440px] flex-shrink-0 flex-col">
            {/* the workspace announcement comes first, above everything else */}
            {workspaceSlug && <HomeAnnouncement workspaceSlug={workspaceSlug.toString()} />}
            {currentUser && (
              <UserGreetingsView
                user={currentUser}
                workspaceSlug={workspaceSlug ? workspaceSlug.toString() : undefined}
              />
            )}
            {workspaceSlug && <EmployeeOfTheMonthMotionWidget workspaceSlug={workspaceSlug.toString()} />}
            <DashboardWidgets />
          </div>
        </ContentWrapper>
      </>
    </>
  );
});
