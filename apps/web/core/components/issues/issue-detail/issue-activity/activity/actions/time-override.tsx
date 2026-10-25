import { observer } from "mobx-react";
import { Timer } from "lucide-react";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
// local imports
import { formatDuration } from "@/components/performance/utils";
import { IssueActivityBlockComponent } from "./";

type TIssueTimeOverrideActivity = { activityId: string; ends: "top" | "bottom" | undefined };

const seconds = (value: string | null | undefined) => (value ? Number(value) : 0);

/** A lead replaced the automatic time (which the KPI score uses) with their own, or removed that override. */
export const IssueTimeOverrideActivity = observer(function IssueTimeOverrideActivity(
  props: TIssueTimeOverrideActivity
) {
  const { activityId, ends } = props;
  const {
    activity: { getActivityById },
  } = useIssueDetail();

  const activity = getActivityById(activityId);
  if (!activity) return <></>;

  const isRemoved = activity.verb === "deleted";
  return (
    <IssueActivityBlockComponent
      icon={<Timer className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />}
      activityId={activityId}
      ends={ends}
    >
      {isRemoved ? (
        <>
          removed the time override; the automatic time{" "}
          <span className="font-medium text-primary">{formatDuration(seconds(activity.new_value))}</span> counts again
          for the score.
        </>
      ) : (
        <>
          overrode the time for the score:{" "}
          <span className="font-medium text-primary">{formatDuration(seconds(activity.new_value))}</span> instead of{" "}
          {formatDuration(seconds(activity.old_value))}
          {activity.comment ? <> ({activity.comment})</> : null}.
        </>
      )}
    </IssueActivityBlockComponent>
  );
});
