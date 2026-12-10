import { observer } from "mobx-react";
// i18n
import { useTranslation } from "@plane/i18n";
// ui
import {
  CycleIcon,
  StatePropertyIcon,
  ModuleIcon,
  MembersPropertyIcon,
  PriorityPropertyIcon,
  StartDatePropertyIcon,
  DueDatePropertyIcon,
  LabelPropertyIcon,
  UserCirclePropertyIcon,
  EstimatePropertyIcon,
  ParentPropertyIcon,
} from "@plane/propel/icons";
import { cn, getDate, renderFormattedPayloadDate, shouldHighlightIssueDueDate } from "@plane/utils";
// components
import { DateDropdown } from "@/components/dropdowns/date";
import { TimeInput } from "@/components/dropdowns/time-input";
import { EstimateDropdown } from "@/components/dropdowns/estimate";
import { useDoneBlockedBySubIssues } from "@/components/issues/use-done-blocked-by-sub-issues";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";
import { useStateMemberIds } from "@/components/project-states/use-state-member-ids";
import { PriorityDropdown } from "@/components/dropdowns/priority";
import { useSetsSentBackDates, useWorkItemStateLock } from "@/components/deadlines/work-item-deadline";
import { StateDropdown } from "@/components/dropdowns/state/dropdown";
// hooks
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
import type { TWorkItemProperty } from "@plane/types";
import { useIsProjectAdmin } from "@/components/workspace-roles/use-can-set-work-item-dates";
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
// components
import { IssueParentSelectRoot } from "@/components/issues/parent-select-root";
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { WorkItemGuestShare } from "@/components/guests/work-item-guest-share";
import { WorkItemQaCard } from "@/components/qa/work-item-qa";
import { IssueReleaseSelect } from "@/components/project-releases/issue-property/release-select";
import { Rocket, UserCheck } from "lucide-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useUserPermissions } from "@/hooks/store/user";
import { IssueTimeTrackingCard } from "@/components/performance/issue-detail/issue-time-tracking-card";
import { IssueCycleSelect } from "./cycle-select";
import { IssueLabel } from "./label";
import { IssueModuleSelect } from "./module-select";
import type { TIssueOperations } from "./root";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  isEditable: boolean;
};

export const IssueDetailsSidebar = observer(function IssueDetailsSidebar(props: Props) {
  const { t } = useTranslation();
  const { workspaceSlug, projectId, issueId, issueOperations, isEditable } = props;
  // store hooks
  const { getProjectById } = useProject();
  const { areEstimateEnabledByProjectId } = useProjectEstimates();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  // what the person's teamspace allows: "move only" changes the state and the assignees, "view only" nothing;
  // what they may not change is shown read-only instead of failing when saved
  // (their own work items, created by or assigned to them, and others' follow different boxes of the grid)
  const { canChangeWorkItemField } = useFeaturePermissions(workspaceSlug);
  // only project admins set modules and releases
  const isProjectAdmin = useIsProjectAdmin(workspaceSlug, projectId);
  // members and admins share work items with guests; guests don't see who else it's shared with
  const { allowPermissions } = useUserPermissions();
  const canSeeGuests = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.PROJECT,
    workspaceSlug,
    projectId
  );
  const cannotAdminEdit = !isEditable || !isProjectAdmin;
  // each property follows its own box on the teamspace's Permissions page (their own work items or others');
  // project admins set dates, the estimate and the priority whatever their teamspace allows
  // late and its delay not decided yet: the state is locked (below director)
  const stateLocked = useWorkItemStateLock(workspaceSlug, projectId, issueId);
  // sent back: its team lead sets the dates whatever their teamspace allows
  const setsDates = useSetsSentBackDates(workspaceSlug, projectId, issueId);
  const canChange = (property: TWorkItemProperty) =>
    !!isEditable &&
    ((setsDates && (property === "start_date" || property === "target_date")) ||
      canChangeWorkItemField(getIssueById(issueId), property, isProjectAdmin));
  const { getStateById } = useProjectState();
  // not Done while its sub-work items are open
  const doneBlocked = useDoneBlockedBySubIssues(getIssueById(issueId));
  // new assignees come from the people of the state's teamspaces
  const assignableIds = useStateMemberIds(
    getIssueById(issueId)?.project_id ?? undefined,
    getIssueById(issueId)?.state_id,
    getIssueById(issueId)?.assignee_ids ?? []
  );
  const issue = getIssueById(issueId);
  if (!issue) return <></>;

  const createdByDetails = getUserDetails(issue.created_by);

  // derived values
  const projectDetails = getProjectById(issue.project_id);
  const stateDetails = getStateById(issue.state_id);

  const minDate = issue.start_date ? getDate(issue.start_date) : null;
  minDate?.setDate(minDate.getDate());

  const maxDate = issue.target_date ? getDate(issue.target_date) : null;
  maxDate?.setDate(maxDate.getDate());

  return (
    <>
      <div className="flex h-full w-full flex-col items-center divide-y-2 divide-subtle-1 overflow-hidden">
        <div className="h-full w-full overflow-y-auto px-6">
          <h5 className="mt-5 text-body-xs-medium">{t("common.properties")}</h5>
          <div className={`mt-4 mb-2 space-y-2.5 truncate ${!isEditable ? "opacity-60" : ""}`}>
            <SidebarPropertyListItem icon={StatePropertyIcon} label={t("common.state")}>
              <StateDropdown
                value={issue?.state_id}
                onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { state_id: val })}
                projectId={projectId?.toString() ?? ""}
                disabled={!canChange("state") || stateLocked}
                blockedStateGroups={doneBlocked}
                buttonVariant="transparent-with-text"
                className="group w-full grow"
                buttonContainerClassName="w-full text-left h-7.5"
                buttonClassName="text-body-xs-regular"
                dropdownArrow
                dropdownArrowClassName="h-3.5 w-3.5 hidden group-hover:inline"
              />
            </SidebarPropertyListItem>

            <SidebarPropertyListItem icon={MembersPropertyIcon} label={t("common.assignees")}>
              <MemberDropdown
                anyoneInWorkspace
                value={issue?.assignee_ids ?? undefined}
                onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { assignee_ids: val })}
                memberIds={assignableIds}
                disabled={!canChange("assignees")}
                projectId={projectId?.toString() ?? ""}
                placeholder={t("issue.add.assignee")}
                multiple
                buttonVariant={issue?.assignee_ids?.length > 1 ? "transparent-without-text" : "transparent-with-text"}
                className="group w-full grow"
                buttonContainerClassName="w-full text-left h-7.5"
                buttonClassName={`text-body-xs-regular justify-between ${issue?.assignee_ids?.length > 0 ? "" : "text-placeholder"}`}
                hideIcon={issue.assignee_ids?.length === 0}
                dropdownArrow
                dropdownArrowClassName="h-3.5 w-3.5 hidden group-hover:inline"
              />
            </SidebarPropertyListItem>

            <SidebarPropertyListItem icon={PriorityPropertyIcon} label={t("common.priority")}>
              <PriorityDropdown
                value={issue?.priority}
                onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { priority: val })}
                disabled={!canChange("priority")}
                buttonVariant="transparent-with-text"
                className="h-7.5 w-full grow rounded-sm"
                buttonContainerClassName="size-full text-left"
                buttonClassName="size-full px-2 py-0.5 whitespace-nowrap [&_svg]:size-3.5"
              />
            </SidebarPropertyListItem>

            {createdByDetails && (
              <SidebarPropertyListItem icon={UserCirclePropertyIcon} label={t("common.created_by")}>
                <div className="flex gap-2 px-2">
                  <ButtonAvatars showTooltip userIds={createdByDetails.id} />
                  <span className="grow truncate text-body-xs-regular leading-5">{createdByDetails?.display_name}</span>
                </div>
              </SidebarPropertyListItem>
            )}

            <SidebarPropertyListItem
              icon={StartDatePropertyIcon}
              label={t("common.order_by.start_date")}
              childrenClassName="min-w-0"
            >
              <div className="flex w-full items-center gap-2">
                <DateDropdown
                  placeholder={t("issue.add.start_date")}
                  value={issue.start_date}
                  onChange={(val) =>
                    issueOperations.update(workspaceSlug, projectId, issueId, {
                      start_date: val ? renderFormattedPayloadDate(val) : null,
                      ...(val ? {} : { start_time: null }),
                    })
                  }
                  maxDate={maxDate ?? undefined}
                  disabled={!canChange("start_date")}
                  buttonVariant="transparent-with-text"
                  className="group w-full min-w-0 grow"
                  buttonContainerClassName="w-full text-left h-7.5"
                  buttonClassName={`text-body-xs-regular ${issue?.start_date ? "" : "text-placeholder"}`}
                  hideIcon
                  clearIconClassName="h-3 w-3 hidden group-hover:inline"
                />
                {issue.start_date && (
                  <TimeInput
                    label="Start time"
                    value={issue.start_time}
                    onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { start_time: val })}
                    disabled={!canChange("start_date")}
                  />
                )}
              </div>
            </SidebarPropertyListItem>

            <SidebarPropertyListItem
              icon={DueDatePropertyIcon}
              label={t("common.order_by.due_date")}
              childrenClassName="min-w-0"
            >
              <div className="flex w-full items-center gap-2">
                <DateDropdown
                  placeholder={t("issue.add.due_date")}
                  value={issue.target_date}
                  onChange={(val) =>
                    issueOperations.update(workspaceSlug, projectId, issueId, {
                      target_date: val ? renderFormattedPayloadDate(val) : null,
                      ...(val ? {} : { target_time: null }),
                    })
                  }
                  minDate={minDate ?? undefined}
                  disabled={!canChange("target_date")}
                  buttonVariant="transparent-with-text"
                  className="group w-full min-w-0 grow"
                  buttonContainerClassName="w-full text-left h-7.5"
                  buttonClassName={cn("text-body-xs-regular", {
                    "text-placeholder": !issue.target_date,
                    "text-danger-primary": shouldHighlightIssueDueDate(issue.target_date, stateDetails?.group),
                  })}
                  hideIcon
                  clearIconClassName="h-3 w-3 hidden group-hover:inline text-primary"
                />
                {issue.target_date && (
                  <TimeInput
                    label="Due time"
                    value={issue.target_time}
                    onChange={(val) => issueOperations.update(workspaceSlug, projectId, issueId, { target_time: val })}
                    disabled={!canChange("target_date")}
                  />
                )}
              </div>
            </SidebarPropertyListItem>

            {projectId && areEstimateEnabledByProjectId(projectId) && (
              <SidebarPropertyListItem icon={EstimatePropertyIcon} label={t("common.estimate")}>
                <EstimateDropdown
                  value={issue?.estimate_point ?? undefined}
                  onChange={(val: string | undefined) =>
                    issueOperations.update(workspaceSlug, projectId, issueId, { estimate_point: val })
                  }
                  projectId={projectId}
                  stateGroup={stateDetails?.group}
                  disabled={!canChange("estimate")}
                  buttonVariant="transparent-with-text"
                  className="group w-full grow"
                  buttonContainerClassName="w-full text-left h-7.5"
                  buttonClassName={`text-body-xs-regular ${issue?.estimate_point !== null ? "" : "text-placeholder"}`}
                  placeholder={t("common.none")}
                  hideIcon
                  dropdownArrow
                  dropdownArrowClassName="h-3.5 w-3.5 hidden group-hover:inline"
                />
              </SidebarPropertyListItem>
            )}

            {projectDetails?.module_view && (
              <SidebarPropertyListItem icon={ModuleIcon} label={t("common.modules")}>
                <IssueModuleSelect
                  className="w-full grow"
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  issueId={issueId}
                  issueOperations={issueOperations}
                  disabled={cannotAdminEdit}
                />
              </SidebarPropertyListItem>
            )}

            {projectDetails?.release_view && canSeeGuests && (
              <SidebarPropertyListItem icon={Rocket} label={t("sidebar.releases")}>
                <IssueReleaseSelect
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  issueId={issueId}
                  disabled={cannotAdminEdit}
                />
              </SidebarPropertyListItem>
            )}

            {projectDetails?.cycle_view && (
              <SidebarPropertyListItem icon={CycleIcon} label={t("common.cycle")} appendElement={null}>
                <IssueCycleSelect
                  className="h-7.5 w-full grow"
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  issueId={issueId}
                  issueOperations={issueOperations}
                  disabled={!isEditable}
                />
              </SidebarPropertyListItem>
            )}

            <SidebarPropertyListItem icon={ParentPropertyIcon} label={t("common.parent")}>
              <IssueParentSelectRoot
                className="h-7.5 w-full grow"
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                issueOperations={issueOperations}
                disabled={!canChange("parent")}
              />
            </SidebarPropertyListItem>

            <SidebarPropertyListItem icon={LabelPropertyIcon} label={t("common.labels")}>
              <IssueLabel
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                disabled={!canChange("labels")}
              />
            </SidebarPropertyListItem>

            {/* people from outside the company see only the work items they created or that are shared with them */}
            {canSeeGuests && (
              <SidebarPropertyListItem icon={UserCheck} label="Guests">
                <WorkItemGuestShare
                  workspaceSlug={workspaceSlug}
                  projectId={projectId}
                  issueId={issueId}
                  disabled={!isEditable}
                />
              </SidebarPropertyListItem>
            )}
          </div>
          <IssueTimeTrackingCard
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            issueId={issueId}
            stateId={issue.state_id}
          />
          {/* send it to QA (or another tracker) to be tested, and where it stands */}
          <WorkItemQaCard
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            issueId={issueId}
            disabled={!isEditable}
          />
        </div>
      </div>
    </>
  );
});
