import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// types
import type { TIssue } from "@plane/types";
// components
import { IssueReleaseSelect } from "@/components/project-releases/issue-property/release-select";

type Props = {
  issue: TIssue;
  onClose: () => void;
  disabled: boolean;
};

export const SpreadsheetReleaseColumn = observer(function SpreadsheetReleaseColumn(props: Props) {
  const { issue, disabled } = props;
  const { workspaceSlug } = useParams();

  return (
    <div className="flex h-11 items-center border-b-[0.5px] border-subtle px-page-x group-[.selected-issue-row]:bg-accent-primary/5">
      {workspaceSlug && issue.project_id && (
        <IssueReleaseSelect
          workspaceSlug={workspaceSlug.toString()}
          projectId={issue.project_id}
          issueId={issue.id}
          disabled={disabled}
          variant="column"
          className="w-full"
        />
      )}
    </div>
  );
});
