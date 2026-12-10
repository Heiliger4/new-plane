import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowRight } from "lucide-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { StateGroupIcon } from "@plane/propel/icons";
import type { TQaSettings } from "@plane/types";
import { ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass, qaToastError } from "./helpers";
import { QaMultiSelect } from "./select";
import { useQaSettings } from "./use-qa";

type Props = { workspaceSlug: string; projectId: string };

function Row(props: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-2 border-b border-subtle py-4 last:border-b-0 sm:flex-row sm:items-start sm:gap-6">
      <div className="sm:w-64 sm:flex-shrink-0">
        <div className="text-13 font-medium text-primary">{props.title}</div>
        {props.description && <div className="mt-0.5 text-12 text-tertiary">{props.description}</div>}
      </div>
      <div className="min-w-0 flex-1">{props.children}</div>
    </div>
  );
}

/**
 * Project settings → Issue tracker (project admins): the workspace trackers this project uses, and its case ID
 * prefix. Each tracker's rules and lists are set in Workspace settings → Issue tracker.
 */
export const QaSettingsForm = observer(function QaSettingsForm(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { allowPermissions } = useUserPermissions();
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const { data: settings, mutate } = useQaSettings(workspaceSlug, projectId);
  const { data: trackers, mutate: mutateTrackers } = useSWR(`QA_PROJECT_TRACKERS_${projectId}`, () =>
    qaService.listProjectTrackers(workspaceSlug, projectId)
  );
  const { getProjectStates, fetchProjectStates } = useProjectState();
  useSWR(`PROJECT_STATES_${projectId}`, () => fetchProjectStates(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });
  const states = getProjectStates(projectId) ?? [];
  const [prefix, setPrefix] = useState("");
  useEffect(() => setPrefix(settings?.case_id_prefix ?? ""), [settings?.case_id_prefix]);

  const savePrefix = async () => {
    if (!settings || prefix === settings.case_id_prefix) return;
    try {
      await mutate(await qaService.updateSettings(workspaceSlug, projectId, { case_id_prefix: prefix }), {
        revalidate: false,
      });
    } catch (error) {
      setPrefix(settings.case_id_prefix);
      qaToastError(error);
    }
  };

  const saveDefectButton = async (
    changes: Pick<Partial<TQaSettings>, "defect_from_work_item" | "defect_from_work_item_state_ids">
  ) => {
    if (!settings) return;
    try {
      await mutate(qaService.updateSettings(workspaceSlug, projectId, changes), {
        optimisticData: { ...settings, ...changes },
        rollbackOnError: true,
        revalidate: false,
      });
    } catch (error) {
      qaToastError(error);
    }
  };

  const toggleTracker = async (trackerId: string, on: boolean) => {
    if (!trackers) return;
    // trackers tied to teamspaces follow them; only the others are set here
    const ids = trackers.filter((t) => !t.by_teamspace && (t.id === trackerId ? on : t.enabled)).map((t) => t.id);
    try {
      await mutateTrackers(await qaService.setProjectTrackers(workspaceSlug, projectId, ids), { revalidate: false });
      // a project's first tracker brings its settings
      void mutate();
    } catch (error) {
      qaToastError(error);
    }
  };

  // a project with no tracker yet has no tracker settings: only the trackers show
  if (!trackers) return <div className="py-6 text-13 text-tertiary">Loading…</div>;
  const enabledCount = trackers.filter((t) => t.enabled).length;

  return (
    <section className="rounded-lg border border-subtle px-5">
      <Row title="Trackers" description="Which kinds of issues this project tracks.">
        <div className="flex flex-col gap-2.5">
          {trackers.map((t) => (
            <div key={t.id} className="flex items-center gap-2 text-13 text-primary">
              <ToggleSwitch
                value={!!t.enabled}
                // a project keeps at least one tracker; one tied to teamspaces follows them
                disabled={t.by_teamspace || (t.enabled && enabledCount === 1)}
                onChange={(on) => void toggleTracker(t.id, on)}
                label={t.name}
              />
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: t.color }} />
              <span>{t.name}</span>
              {t.has_test_cases && <span className="text-12 text-tertiary">· test cases</span>}
              {t.by_teamspace && (
                <span className="text-12 text-tertiary" title="On where its teamspace is enabled">
                  · by teamspace
                </span>
              )}
            </div>
          ))}
          {isWorkspaceAdmin && (
            <Link
              href={`/${workspaceSlug}/settings/qa`}
              className="mt-1 flex w-fit items-center gap-1 text-12 text-accent-primary hover:underline"
            >
              Edit trackers and their rules
              <ArrowRight className="h-3 w-3" />
            </Link>
          )}
        </div>
      </Row>
      {settings && (
        <>
          <Row title="Add defect from work items">
            <div className="flex flex-col gap-3">
              <ToggleSwitch
                value={settings.defect_from_work_item}
                onChange={(on) => void saveDefectButton({ defect_from_work_item: on })}
                label="Add defect from work items"
              />
              {settings.defect_from_work_item && (
                <div className="flex flex-col gap-1.5">
                  <span className="text-12 text-secondary">States</span>
                  <QaMultiSelect
                    className="max-w-md"
                    ariaLabel="States"
                    value={settings.defect_from_work_item_state_ids}
                    onChange={(ids) => void saveDefectButton({ defect_from_work_item_state_ids: ids })}
                    placeholder="Every state"
                    options={states.map((state) => ({
                      value: state.id,
                      label: state.name,
                      icon: <StateGroupIcon stateGroup={state.group} color={state.color} className="size-3.5" />,
                    }))}
                  />
                </div>
              )}
            </div>
          </Row>
          <Row title="Case ID prefix" description="Shown before each case number, like TC-7.">
            <input
              className={cn(inputClass, "w-32")}
              value={prefix}
              maxLength={12}
              aria-label="Case ID prefix"
              onChange={(e) => setPrefix(e.target.value)}
              onBlur={() => void savePrefix()}
            />
          </Row>
        </>
      )}
    </section>
  );
});
