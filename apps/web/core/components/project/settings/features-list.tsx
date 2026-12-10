import { useState } from "react";
import { ClipboardCheck, ListChecks, Rocket } from "lucide-react";
import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { setPromiseToast } from "@plane/propel/toast";
import { Tooltip } from "@plane/propel/tooltip";
import type { IProject } from "@plane/types";
import { CycleIcon, IntakeIcon, ModuleIcon, PageIcon, TeamsIcon, ViewsIcon } from "@plane/propel/icons";
import { AlertModalCore } from "@plane/ui";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useQaTrackers } from "@/components/qa/workspace-settings";
import { useProject } from "@/hooks/store/use-project";
// plane web imports
import { UpgradeBadge } from "@/components/workspace/upgrade-badge";
// local imports
import { ProjectFeatureToggle } from "./helper";

type Props = {
  workspaceSlug: string;
  projectId: string;
  isAdmin: boolean;
};

const PROJECT_FEATURES_LIST = {
  cycles: {
    key: "cycles",
    property: "cycle_view",
    title: "Sprint Overview",
    description: "Timebox work as you see fit per project and change frequency from one period to the next.",
    icon: <CycleIcon className="h-5 w-5 flex-shrink-0 rotate-180 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  modules: {
    key: "modules",
    property: "module_view",
    title: "Modules",
    description: "Group work into sub-project-like set-ups with their own leads and assignees.",
    icon: <ModuleIcon width={20} height={20} className="flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  views: {
    key: "views",
    property: "issue_views_view",
    title: "Views",
    description: "Save sorts, filters, and display options for later or share them.",
    icon: <ViewsIcon className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  pages: {
    key: "pages",
    property: "page_view",
    title: "Pages",
    description: "Write anything like you write anything.",
    icon: <PageIcon className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  inbox: {
    key: "intake",
    property: "inbox_view",
    title: "Intake",
    description: "Consider and discuss work items before you add them to your project.",
    icon: <IntakeIcon className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  releases: {
    key: "releases",
    property: "release_view",
    title: "Releases",
    description: "Group work items into versioned releases with progress, a release lead and a changelog.",
    icon: <Rocket className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  plan: {
    key: "plan",
    property: "plan_view",
    title: "Plan",
    description: "Deliverables by phase, progress from their work, and a weekly status update.",
    icon: <ListChecks className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  qa: {
    key: "qa",
    property: "qa_view",
    title: "Issue tracker",
    description: "Track issues, test cases, test runs and reports, with the trackers your workspace sets up.",
    icon: <ClipboardCheck className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
  },
  teamspaces: {
    key: "teamspaces",
    property: "teamspace_view",
    title: "Teamspaces",
    description:
      "Group project members into teams with a lead, and track the work items, sprints, views and pages of each team. Once turned on, this can't be turned off.",
    icon: <TeamsIcon className="h-5 w-5 flex-shrink-0 text-tertiary" />,
    isPro: false,
    isEnabled: true,
    // teamspaces, their pages and views would be orphaned if the feature could be switched off again
    isIrreversible: true,
  },
};

type TFeatureItem = (typeof PROJECT_FEATURES_LIST)[keyof typeof PROJECT_FEATURES_LIST] & {
  isIrreversible?: boolean;
};

export const ProjectFeaturesList = observer(function ProjectFeaturesList(props: Props) {
  const { workspaceSlug, projectId, isAdmin } = props;
  // store hooks
  const { t } = useTranslation();
  // the Issue tracker names this workspace's own trackers (they are set per workspace)
  const { data: trackers } = useQaTrackers(workspaceSlug);
  const trackerNames = (trackers ?? []).map((tracker) => tracker.name);
  const featureDescription = (item: TFeatureItem) => {
    if (item.key === "qa" && trackerNames.length) {
      const names =
        trackerNames.length === 1
          ? trackerNames[0]
          : `${trackerNames.slice(0, -1).join(", ")} and ${trackerNames[trackerNames.length - 1]}`;
      return `Issues, test cases, test runs and reports for ${names}.`;
    }
    return translated(`${item.key}_description`, item.description);
  };
  const { getProjectById, updateProject } = useProject();
  // states
  const [pendingIrreversibleFeature, setPendingIrreversibleFeature] = useState<TFeatureItem | null>(null);
  const [isEnablingIrreversibleFeature, setIsEnablingIrreversibleFeature] = useState(false);
  // derived values
  const currentProjectDetails = getProjectById(projectId);

  const handleToggle = (featureItem: TFeatureItem) => {
    const isEnabled = Boolean(currentProjectDetails?.[featureItem.property as keyof IProject]);
    if (featureItem.isIrreversible) {
      // the backend refuses to switch these off, so only offer turning them on, after a confirmation
      if (!isEnabled) setPendingIrreversibleFeature(featureItem);
      return;
    }
    void handleSubmit(featureItem.key, featureItem.property).catch(() => undefined);
  };

  const confirmIrreversibleFeature = async () => {
    if (!pendingIrreversibleFeature) return;
    setIsEnablingIrreversibleFeature(true);
    try {
      await handleSubmit(pendingIrreversibleFeature.key, pendingIrreversibleFeature.property);
      setPendingIrreversibleFeature(null);
    } catch {
      // the toast already reports the failure; keep the modal open so the user can retry
    } finally {
      setIsEnablingIrreversibleFeature(false);
    }
  };

  const handleSubmit = async (_featureKey: string, featureProperty: string) => {
    if (!workspaceSlug || !projectId || !currentProjectDetails) return;

    // making the request to update the project feature
    const settingsPayload = {
      [featureProperty]: !currentProjectDetails?.[featureProperty as keyof IProject],
    };
    const updateProjectPromise = updateProject(workspaceSlug, projectId, settingsPayload);

    setPromiseToast(updateProjectPromise, {
      loading: "Updating project feature...",
      success: {
        title: "Success!",
        message: () => "Project feature updated successfully.",
      },
      error: {
        title: "Error!",
        message: () => "Something went wrong while updating project feature. Please try again.",
      },
    });
    await updateProjectPromise;
  };

  // a feature with no translation (Issue tracker, Releases) shows its own title and description
  const translated = (key: string, fallback: string) => {
    const text = t(key);
    return text && text !== key ? text : fallback;
  };

  return (
    <>
      <div>
        <SettingsHeading title={t("projects_and_issues")} description={t("projects_and_issues_description")} />
        <div className="mt-6 flex flex-col gap-y-4">
          {Object.entries(PROJECT_FEATURES_LIST as Record<string, TFeatureItem>).map(
            ([featureItemKey, featureItem]) => (
              <div key={featureItemKey}>
                <SettingsBoxedControlItem
                  title={
                    <span className="flex items-center gap-2">
                      {translated(featureItem.key, featureItem.title)}
                      {featureItem.isPro && (
                        <Tooltip tooltipContent="Pro feature" position="top">
                          <UpgradeBadge className="rounded-sm" />
                        </Tooltip>
                      )}
                    </span>
                  }
                  description={featureDescription(featureItem)}
                  control={
                    <ProjectFeatureToggle
                      workspaceSlug={workspaceSlug}
                      projectId={projectId}
                      featureItem={featureItem}
                      value={Boolean(currentProjectDetails?.[featureItem.property as keyof IProject])}
                      handleSubmit={() => handleToggle(featureItem)}
                      disabled={
                        !isAdmin ||
                        (featureItem.isIrreversible &&
                          Boolean(currentProjectDetails?.[featureItem.property as keyof IProject]))
                      }
                    />
                  }
                />
                {/* {currentProjectDetails?.[featureItem.property as keyof IProject] && (
                <div className="pl-14">{featureItem.renderChildren?.(currentProjectDetails, workspaceSlug)}</div>
              )} */}
              </div>
            )
          )}
        </div>
      </div>
      <AlertModalCore
        variant="primary"
        isOpen={!!pendingIrreversibleFeature}
        handleClose={() => !isEnablingIrreversibleFeature && setPendingIrreversibleFeature(null)}
        handleSubmit={() => void confirmIrreversibleFeature()}
        isSubmitting={isEnablingIrreversibleFeature}
        title={`Turn on ${pendingIrreversibleFeature?.title ?? ""}?`}
        content={
          <>
            Once {pendingIrreversibleFeature?.title} are turned on for this project, they can&apos;t be turned off
            again.
          </>
        }
        primaryButtonText={{ loading: "Turning on", default: "Turn on" }}
        secondaryButtonText="Cancel"
      />
    </>
  );
});
