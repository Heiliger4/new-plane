import { observer } from "mobx-react";
import { Clock } from "lucide-react";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// components
import { IssueActivityBlockComponent, IssueLink } from "./";

type TIssueDateTimeActivity = {
  activityId: string;
  /** "start time" or "due time" */
  label: string;
  showIssue?: boolean;
  ends: "top" | "bottom" | undefined;
};

/** A change to the hours and minutes of a work item's start or due date. */
export const IssueDateTimeActivity = observer(function IssueDateTimeActivity(props: TIssueDateTimeActivity) {
  const { activityId, label, showIssue = true, ends } = props;
  const {
    activity: { getActivityById },
  } = useIssueDetail();

  const activity = getActivityById(activityId);

  if (!activity) return <></>;
  return (
    <IssueActivityBlockComponent
      icon={<Clock size={14} className="text-secondary" aria-hidden="true" />}
      activityId={activityId}
      ends={ends}
    >
      <>
        {activity.new_value ? `set the ${label} to ` : `removed the ${label} `}
        {activity.new_value && <span className="font-medium text-primary">{activity.new_value}</span>}
        {showIssue && (activity.new_value ? ` for ` : ` from `)}
        {showIssue && <IssueLink activityId={activityId} />}.
      </>
    </IssueActivityBlockComponent>
  );
});
