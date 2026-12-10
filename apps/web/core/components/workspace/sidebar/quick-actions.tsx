import { useRef, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
// plane imports
import { EUserPermissions, EUserPermissionsLevel, SIDEBAR_TRACKER_ELEMENTS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Import as ImportIcon, SquarePen } from "lucide-react";
import { getButtonStyling } from "@plane/propel/button";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { Tooltip } from "@plane/propel/tooltip";
import type { TIssue } from "@plane/types";
import { CustomMenu } from "@plane/ui";
import { cn } from "@plane/utils";
import { useFeaturePermissions } from "@/components/workspace-roles/use-feature-permissions";
// components
import { CreateUpdateIssueModal } from "@/components/issues/issue-modal/modal";
import { SidebarAddButton } from "@/components/sidebar/add-button";
// hooks
import { useCommandPalette } from "@/hooks/store/use-command-palette";
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import useLocalStorage from "@/hooks/use-local-storage";

export const SidebarQuickActions = observer(function SidebarQuickActions() {
  const { t } = useTranslation();
  // states
  const [isDraftIssueModalOpen, setIsDraftIssueModalOpen] = useState(false);
  const [_isDraftButtonOpen, setIsDraftButtonOpen] = useState(false);
  // refs
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const timeoutRef = useRef<any>();
  // router
  const router = useAppRouter();
  const { workspaceSlug: routerWorkspaceSlug, projectId: routerProjectId } = useParams();
  const workspaceSlug = routerWorkspaceSlug?.toString();
  const currentProjectId = routerProjectId?.toString();
  // store hooks
  const { toggleCreateIssueModal } = useCommandPalette();
  const { joinedProjectIds, getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  // local storage
  const { storedValue, setValue } = useLocalStorage<Record<string, Partial<TIssue>>>("draftedIssue", {});
  // derived values
  const canCreateIssue = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );
  const { canCreateWorkItems, canImportWorkItems } = useFeaturePermissions(workspaceSlug);
  const disabled = joinedProjectIds.length === 0 || !canCreateIssue || !canCreateWorkItems;
  const canImport = joinedProjectIds.length > 0 && canCreateIssue && canImportWorkItems;
  const importPath = (projectId: string) => `/${workspaceSlug}/projects/${projectId}/issues/import`;
  const importClass = cn(
    getButtonStyling("secondary", "xl"),
    "h-full flex-shrink-0 px-2.5",
    !disabled && "rounded-l-none border-l-0"
  );
  const workspaceDraftIssue = workspaceSlug ? (storedValue?.[workspaceSlug] ?? undefined) : undefined;

  const handleMouseEnter = () => {
    // if enter before time out clear the timeout
    if (timeoutRef?.current) {
      clearTimeout(timeoutRef.current);
    }
    setIsDraftButtonOpen(true);
  };

  const handleMouseLeave = () => {
    timeoutRef.current = setTimeout(() => {
      setIsDraftButtonOpen(false);
    }, 300);
  };

  const removeWorkspaceDraftIssue = () => {
    const draftIssues = storedValue ?? {};
    if (workspaceSlug && draftIssues[workspaceSlug]) delete draftIssues[workspaceSlug];
    setValue(draftIssues);
    return Promise.resolve();
  };

  return (
    <>
      <CreateUpdateIssueModal
        isOpen={isDraftIssueModalOpen}
        onClose={() => setIsDraftIssueModalOpen(false)}
        data={workspaceDraftIssue ?? {}}
        onSubmit={() => removeWorkspaceDraftIssue()}
        fetchIssueDetails={false}
        isDraft
      />
      {/* people who can't create work items don't see the button at all */}
      {(!disabled || canImport) && (
        <div className="flex items-stretch">
          {!disabled && (
            <SidebarAddButton
              label={
                <>
                  <SquarePen className="size-4" />
                  <span className="max-w-[145px] truncate text-13 font-medium">{t("sidebar.new_work_item")}</span>
                </>
              }
              className={cn(canImport && "rounded-r-none")}
              onClick={() => toggleCreateIssueModal(true)}
              disabled={disabled}
              onMouseEnter={handleMouseEnter}
              onMouseLeave={handleMouseLeave}
              data-ph-element={SIDEBAR_TRACKER_ELEMENTS.CREATE_WORK_ITEM_BUTTON}
            />
          )}
          {canImport &&
            (currentProjectId ? (
              <Tooltip tooltipContent="Import" position="right">
                <button
                  type="button"
                  aria-label="Import"
                  className={importClass}
                  onClick={() => router.push(importPath(currentProjectId))}
                >
                  <ImportIcon className="size-4" />
                </button>
              </Tooltip>
            ) : (
              <CustomMenu
                customButton={
                  <span className={importClass} aria-label="Import">
                    <ImportIcon className="size-4" />
                  </span>
                }
                customButtonClassName="h-full"
                className="h-full"
                placement="bottom-end"
                maxHeight="lg"
                closeOnSelect
              >
                <span className="block px-2 py-1 text-11 font-medium text-tertiary">Import</span>
                {joinedProjectIds.map((projectId) => {
                  const project = getProjectById(projectId);
                  if (!project) return null;
                  return (
                    <CustomMenu.MenuItem
                      key={projectId}
                      className="flex items-center gap-2"
                      onClick={() => router.push(importPath(projectId))}
                    >
                      <span className="grid size-4 flex-shrink-0 place-items-center">
                        <Logo logo={project.logo_props} size={14} />
                      </span>
                      <span className="truncate">{project.name}</span>
                    </CustomMenu.MenuItem>
                  );
                })}
              </CustomMenu>
            ))}
        </div>
      )}
    </>
  );
});
