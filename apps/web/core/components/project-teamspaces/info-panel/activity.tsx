import { observer } from "mobx-react";
import useSWR from "swr";
import type { IProjectTeamActivity } from "@plane/types";
import { calculateTimeAgo } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

const teamspaceService = new ProjectTeamspaceService();

const PAGE_ACCESS_LABELS: Record<string, string> = {
  private: "private",
  teamspace: "teamspace members",
  project: "the whole project",
  specific_users: "specific people",
  public: "project members and guests with the link",
};

export const ProjectTeamspaceActivity = observer(function ProjectTeamspaceActivity(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const { getUserDetails } = useMember();
  const { getTeamspaceById } = useProjectTeamspace();
  // refetch when the teamspace itself changes (members, lead, name...)
  const updatedAt = getTeamspaceById(teamspaceId)?.updated_at;
  const { data: activities, isLoading } = useSWR(`PROJECT_TEAMSPACE_ACTIVITY_${teamspaceId}_${updatedAt}`, () =>
    teamspaceService.getActivities(workspaceSlug, projectId, teamspaceId)
  );

  const userName = (userId: string | null) =>
    userId ? (getUserDetails(userId)?.display_name ?? "a member") : "nobody";

  const describe = (activity: IProjectTeamActivity) => {
    switch (activity.field) {
      case "teamspace":
        return `created the teamspace ${activity.new_value ?? ""}`;
      case "members":
        return activity.verb === "added"
          ? `added ${userName(activity.new_identifier)}`
          : `removed ${userName(activity.old_identifier)}`;
      case "lead":
        return activity.new_identifier ? `set the lead to ${userName(activity.new_identifier)}` : "removed the lead";
      case "name":
        return `renamed the teamspace to ${activity.new_value}`;
      case "description":
      case "description_html":
        return "updated the description";
      case "logo":
        return "changed the logo";
      case "comment":
        return activity.verb === "created" ? "commented" : "deleted a comment";
      case "page":
        return activity.verb === "created"
          ? `created the page ${activity.new_value || "Untitled"}`
          : `deleted the page ${activity.old_value || "Untitled"}`;
      case "page_access":
        return `shared a page with ${PAGE_ACCESS_LABELS[activity.new_value ?? ""] ?? activity.new_value}`;
      case "view":
        return activity.verb === "created"
          ? `created the view ${activity.new_value}`
          : `deleted the view ${activity.old_value}`;
      default:
        return `${activity.verb} ${activity.field ?? ""}`;
    }
  };

  if (isLoading) return <p className="text-13 text-tertiary">Loading activity…</p>;
  if (!activities?.length) return <p className="text-13 text-tertiary">No activity yet.</p>;

  return (
    <ul className="space-y-3">
      {activities.map((activity) => (
        <li key={activity.id} className="text-13">
          <span className="font-medium text-primary">{userName(activity.actor)}</span>{" "}
          <span className="text-secondary">{describe(activity)}</span>
          <div className="text-11 text-tertiary">{calculateTimeAgo(activity.created_at)}</div>
        </li>
      ))}
    </ul>
  );
});
