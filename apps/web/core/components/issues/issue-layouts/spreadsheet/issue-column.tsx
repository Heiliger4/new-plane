import { useRef } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// types
import type { IIssueDisplayProperties, TIssue, TWorkItemProperty } from "@plane/types";
// constants
import { SPREADSHEET_COLUMNS } from "../utils";
// components
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
import { useIsProjectAdmin } from "@/components/workspace-roles/use-can-set-work-item-dates";
import { shouldRenderColumn } from "@/helpers/issue-filter.helper";
import { WithDisplayPropertiesHOC } from "../properties/with-display-properties-HOC";
import { showWorkItemUpdateFailure } from "../update-failure";

// columns a "move only" teamspace may change; the other editable ones need "create and edit"
// the columns with their own box on the teamspace's Permissions page
const PROPERTY_COLUMNS: Partial<Record<keyof IIssueDisplayProperties, TWorkItemProperty>> = {
  state: "state",
  assignee: "assignees",
  labels: "labels",
  priority: "priority",
  start_date: "start_date",
  due_date: "target_date",
  estimate: "estimate",
};
// only project admins set these
const PROJECT_ADMIN_COLUMNS = new Set<keyof IIssueDisplayProperties>(["modules", "releases"]);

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
  // what the person's teamspace may not change is shown read-only instead of failing when saved: each property has
  // its own box for their own work items (created by or assigned to them) and others'; project admins set dates, the
  // estimate and the priority whatever their teamspace allows
  const { canChangeWorkItemField } = useFeaturePermissions(workspaceSlug?.toString());
  const isProjectAdmin = useIsProjectAdmin(workspaceSlug?.toString(), issueDetail.project_id);
  const propertyKey = PROPERTY_COLUMNS[property];
  const isDisabled =
    disableUserActions ||
    (!!propertyKey && !canChangeWorkItemField(issueDetail, propertyKey, isProjectAdmin)) ||
    (PROJECT_ADMIN_COLUMNS.has(property) && !isProjectAdmin);

  const shouldRenderProperty = shouldRenderColumn(property);

  const Column = SPREADSHEET_COLUMNS[property];

  if (!Column) return null;

  const handleUpdateIssue = async (issue: TIssue, data: Partial<TIssue>) => {
    // a change the server refuses shows why instead of snapping back
    if (updateIssue)
      await updateIssue(issue.project_id, issue.id, data).catch((error) => showWorkItemUpdateFailure(error));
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
