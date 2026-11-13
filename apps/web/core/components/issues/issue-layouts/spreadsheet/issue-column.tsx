import { useRef } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// types
import type { IIssueDisplayProperties, TIssue } from "@plane/types";
// constants
import { SPREADSHEET_COLUMNS } from "../utils";
// components
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
import { shouldRenderColumn } from "@/helpers/issue-filter.helper";
import { WithDisplayPropertiesHOC } from "../properties/with-display-properties-HOC";

// columns a "move only" teamspace may change; the other editable ones need "create and edit"
const MOVE_COLUMNS = new Set<keyof IIssueDisplayProperties>(["state", "assignee"]);
const EDIT_COLUMNS = new Set<keyof IIssueDisplayProperties>([
  "priority",
  "start_date",
  "due_date",
  "estimate",
  "labels",
]);

type Props = {
  displayProperties: IIssueDisplayProperties;
  issueDetail: TIssue;
  disableUserActions: boolean;
  property: keyof IIssueDisplayProperties;
  updateIssue: ((projectId: string | null, issueId: string, data: Partial<TIssue>) => Promise<void>) | undefined;
  isEstimateEnabled: boolean;
};

export const IssueColumn = observer(function IssueColumn(props: Props) {
  const { displayProperties, issueDetail, disableUserActions, property, updateIssue } = props;
  // router
  const tableCellRef = useRef<HTMLTableCellElement | null>(null);
  const { workspaceSlug } = useParams();
  // what the person's teamspace may not change is shown read-only instead of failing when saved
  const { canCreateWorkItems, canMoveWorkItems } = useFeaturePermissions(workspaceSlug?.toString());
  const isDisabled =
    disableUserActions ||
    (MOVE_COLUMNS.has(property) && !canMoveWorkItems) ||
    (EDIT_COLUMNS.has(property) && !canCreateWorkItems);

  const shouldRenderProperty = shouldRenderColumn(property);

  const Column = SPREADSHEET_COLUMNS[property];

  if (!Column) return null;

  const handleUpdateIssue = async (issue: TIssue, data: Partial<TIssue>) => {
    if (updateIssue) await updateIssue(issue.project_id, issue.id, data);
  };

  return (
    <WithDisplayPropertiesHOC
      displayProperties={displayProperties}
      displayPropertyKey={property}
      shouldRenderProperty={() => shouldRenderProperty}
    >
      <td
        tabIndex={0}
        className="h-11 min-w-36 border-r-[1px] border-subtle text-13 after:absolute after:bottom-[-1px] after:w-full after:border after:border-subtle"
        ref={tableCellRef}
      >
        <Column
          issue={issueDetail}
          onChange={handleUpdateIssue}
          disabled={isDisabled}
          onClose={() => tableCellRef?.current?.focus()}
        />
      </td>
    </WithDisplayPropertiesHOC>
  );
});
