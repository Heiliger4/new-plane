import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ArrowLeft, ArrowRight, Plus, Trash2 } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { StateGroupIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TWorkflowSettings, TWorkflowStep, TWorkflowTeamLabel } from "@plane/types";
import { Input, Loader, ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { ProjectSettingsFeatureControlItem } from "@/components/settings/project/content/feature-control-item";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
// local imports
import { newStepId, standardSteps, workflowService, workflowSettingsKey } from "./helpers";

const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

type Props = { workspaceSlug: string; projectId: string; canEdit: boolean };

function Chip(props: { on: boolean; disabled?: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      disabled={props.disabled}
      aria-pressed={props.on}
      onClick={props.onClick}
      className={cn(
        "rounded-md border px-2 py-1 text-12 transition-colors",
        props.on
          ? "border-accent-strong bg-accent-subtle font-medium text-accent-primary"
          : "border-subtle text-secondary hover:bg-layer-1",
        props.disabled && "cursor-default opacity-60"
      )}
    >
      {props.children}
    </button>
  );
}

function Field(props: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[150px_minmax(0,1fr)] items-start gap-3">
      <div className="pt-1">
        <div className="text-13 text-secondary">{props.label}</div>
        {props.hint && <div className="text-11 text-tertiary">{props.hint}</div>}
      </div>
      <div className="flex flex-wrap gap-1.5">{props.children}</div>
    </div>
  );
}

export const WorkflowSettingsRoot = observer(function WorkflowSettingsRoot(props: Props) {
  const { workspaceSlug, projectId, canEdit } = props;
  const { getProjectById } = useProject();
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const project = getProjectById(projectId);
  const { data, mutate } = useSWR(workflowSettingsKey(projectId), () =>
    workflowService.settings(workspaceSlug, projectId)
  );
  useSWR(`PROJECT_STATES_${projectId}`, () => fetchProjectStates(workspaceSlug, projectId));
  const states = (getProjectStates(projectId) ?? []).filter((state) => state.group !== ("triage" as string));

  const [steps, setSteps] = useState<TWorkflowStep[]>([]);
  const [labels, setLabels] = useState<TWorkflowTeamLabel[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [labelTeam, setLabelTeam] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = (settings: TWorkflowSettings) => {
    setSteps(settings.steps);
    setLabels(settings.labels);
    setSelected((current) =>
      settings.steps.some((step) => step.id === current) ? current : (settings.steps[0]?.id ?? null)
    );
    setLabelTeam((current) => current ?? settings.teams[0]?.id ?? null);
    setDirty(false);
  };

  useEffect(() => {
    if (data && !dirty) load(data);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const teams = useMemo(() => data?.teams ?? [], [data]);
  const teamName = useMemo(() => new Map(teams.map((team) => [team.id, team.name])), [teams]);
  const step = steps.find((row) => row.id === selected);
  const index = steps.findIndex((row) => row.id === selected);

  const change = (next: TWorkflowStep[]) => {
    setSteps(next);
    setDirty(true);
  };
  const patch = (id: string, values: Partial<TWorkflowStep>) =>
    change(steps.map((row) => (row.id === id ? { ...row, ...values } : row)));
  // a state is in one step only: picking it here takes it from the step that had it
  const toggleState = (id: string, stateId: string) =>
    change(
      steps.map((row) => {
        const current = row.state_ids ?? [];
        if (row.id === id) return { ...row, state_ids: toggle(current, stateId) };
        return current.includes(stateId) ? { ...row, state_ids: current.filter((x) => x !== stateId) } : row;
      })
    );
  const stepOfState = (stateId: string) => steps.find((row) => (row.state_ids ?? []).includes(stateId));

  const addStep = () => {
    const last = steps[steps.length - 1];
    const row: TWorkflowStep = {
      id: newStepId(),
      name: `Step ${steps.length + 1}`,
      team_ids: [],
      state_ids: [],
      after: last ? [last.id] : [],
      send_back_to: [],
      send_back_needs_bug: false,
    };
    change([...steps, row]);
    setSelected(row.id);
  };
  const removeStep = (id: string) => {
    const next = steps
      .filter((row) => row.id !== id)
      // oxlint-disable-next-line no-map-spread -- the steps are React state, so each changed step is a new object
      .map((row) => ({
        ...row,
        after: row.after.filter((x) => x !== id),
        send_back_to: row.send_back_to.filter((x) => x !== id),
      }));
    change(next);
    setSelected(next[0]?.id ?? null);
  };
  const moveStep = (delta: number) => {
    if (index < 0) return;
    const to = index + delta;
    if (to < 0 || to >= steps.length) return;
    const next = [...steps];
    const [row] = next.splice(index, 1);
    next.splice(to, 0, row);
    change(next);
  };

  const labelFor = (teamId: string, stateId: string) =>
    labels.find((row) => row.team_id === teamId && row.state_id === stateId)?.label ?? "";
  const setLabel = (teamId: string, stateId: string, label: string) => {
    const rest = labels.filter((row) => !(row.team_id === teamId && row.state_id === stateId));
    setLabels(label ? [...rest, { team_id: teamId, state_id: stateId, label }] : rest);
    setDirty(true);
  };

  const save = async () => {
    setSaving(true);
    try {
      const settings = await workflowService.saveSettings(workspaceSlug, projectId, {
        steps,
        labels: labels.filter((row) => row.label.trim()),
      });
      await mutate(settings, { revalidate: false });
      load(settings);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Workflow saved" });
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error ?? "Couldn't save the workflow.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message });
    } finally {
      setSaving(false);
    }
  };

  if (!data) {
    return (
      <Loader className="mt-6 space-y-3">
        <Loader.Item height="60px" />
        <Loader.Item height="200px" />
      </Loader>
    );
  }

  return (
    <div className="mt-6 flex flex-col gap-6">
      {canEdit && (
        <ProjectSettingsFeatureControlItem
          title="Use workflows"
          description="Features get one sub-work item per step. A step done starts the next; work can be sent back."
          featureProperty="workflow_view"
          projectId={projectId}
          value={!!project?.workflow_view}
          workspaceSlug={workspaceSlug}
        />
      )}

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h3 className="text-16 font-semibold text-primary">Feature steps</h3>
            <p className="text-13 text-tertiary">
              Every feature that gets its steps has one sub-work item per step and teamspace. Click a step to set it.
            </p>
          </div>
          {canEdit && (
            <div className="flex gap-2">
              {dirty && (
                <Button variant="secondary" size="lg" onClick={() => data && load(data)} disabled={saving}>
                  Discard
                </Button>
              )}
              <Button variant="primary" size="lg" onClick={save} loading={saving} disabled={!dirty}>
                Save
              </Button>
            </div>
          )}
        </div>

        {steps.length === 0 ? (
          <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-subtle p-5">
            <span className="text-13 text-secondary">No steps yet.</span>
            {canEdit && (
              <div className="flex gap-2">
                <Button
                  variant="primary"
                  size="lg"
                  onClick={() => {
                    const next = standardSteps(teams);
                    change(next);
                    setSelected(next[0].id);
                  }}
                >
                  Start from the common steps
                </Button>
                <Button variant="secondary" size="lg" onClick={addStep}>
                  Add a step
                </Button>
              </div>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto pb-1">
            <div className="flex min-w-max items-stretch">
              {steps.map((row, position) => (
                <div key={row.id} className="flex items-center">
                  <button
                    type="button"
                    onClick={() => setSelected(row.id)}
                    aria-pressed={row.id === selected}
                    className={cn(
                      "flex min-h-[92px] w-[150px] flex-col gap-1 rounded-lg border-2 p-3 text-left",
                      row.id === selected ? "border-accent-strong bg-accent-subtle" : "border-subtle bg-surface-1"
                    )}
                  >
                    <span className="text-11 text-tertiary">Step {position + 1}</span>
                    <span className="truncate text-14 font-semibold text-primary">{row.name}</span>
                    <span className="line-clamp-2 text-12 text-secondary">
                      {row.team_ids
                        .map((id) => teamName.get(id))
                        .filter(Boolean)
                        .join(" · ") || "No teamspace"}
                    </span>
                  </button>
                  {position < steps.length - 1 && (
                    <ArrowRight className="mx-1.5 size-4 flex-shrink-0 text-accent-primary" aria-hidden />
                  )}
                </div>
              ))}
              {canEdit && (
                <button
                  type="button"
                  onClick={addStep}
                  className="ml-3 flex w-[110px] items-center justify-center gap-1 rounded-lg border-2 border-dashed border-subtle text-13 text-secondary hover:bg-layer-1"
                >
                  <Plus className="size-3.5" /> Step
                </button>
              )}
            </div>
          </div>
        )}

        {step && (
          <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-surface-1 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={step.name}
                onChange={(event) => patch(step.id, { name: event.target.value })}
                disabled={!canEdit}
                aria-label="Step name"
                className="max-w-xs text-14 font-medium"
              />
              {canEdit && (
                <div className="ml-auto flex gap-1">
                  <Button variant="tertiary" size="lg" onClick={() => moveStep(-1)} disabled={index === 0}>
                    <ArrowLeft className="size-3.5" /> Earlier
                  </Button>
                  <Button
                    variant="tertiary"
                    size="lg"
                    onClick={() => moveStep(1)}
                    disabled={index === steps.length - 1}
                  >
                    Later <ArrowRight className="size-3.5" />
                  </Button>
                  <Button variant="error-outline" size="lg" onClick={() => removeStep(step.id)}>
                    <Trash2 className="size-3.5" /> Remove
                  </Button>
                </div>
              )}
            </div>
            <Field label="Teamspaces" hint="one sub-item each">
              {teams.length === 0 && (
                <span className="text-12 text-tertiary">Turn on Teamspaces and add some to this project.</span>
              )}
              {teams.map((team) => (
                <Chip
                  key={team.id}
                  on={step.team_ids.includes(team.id)}
                  disabled={!canEdit}
                  onClick={() => patch(step.id, { team_ids: toggle(step.team_ids, team.id) })}
                >
                  {team.name}
                </Chip>
              ))}
            </Field>
            <Field label="States">
              {states.map((state) => {
                const owner = stepOfState(state.id);
                return (
                  <Chip
                    key={state.id}
                    on={owner?.id === step.id}
                    disabled={!canEdit}
                    onClick={() => toggleState(step.id, state.id)}
                  >
                    <span
                      className="flex items-center gap-1.5"
                      title={owner && owner.id !== step.id ? owner.name : undefined}
                    >
                      <StateGroupIcon stateGroup={state.group} color={state.color} />
                      {state.name}
                      {owner && owner.id !== step.id && <span className="text-tertiary">· {owner.name}</span>}
                    </span>
                  </Chip>
                );
              })}
            </Field>
            <Field label="Starts when" hint="these are done">
              {steps.filter((row) => row.id !== step.id).length === 0 && (
                <span className="text-12 text-tertiary">—</span>
              )}
              {steps
                .filter((row) => row.id !== step.id)
                .map((row) => (
                  <Chip
                    key={row.id}
                    on={step.after.includes(row.id)}
                    disabled={!canEdit}
                    onClick={() => patch(step.id, { after: toggle(step.after, row.id) })}
                  >
                    {row.name}
                  </Chip>
                ))}
              {step.after.length === 0 && (
                <span className="self-center text-12 text-tertiary">· starts as soon as a feature gets its steps</span>
              )}
            </Field>
            <Field label="When it starts" hint="automatic">
              <span className="pt-1 text-13 text-secondary">
                Its items move to Todo; their assignees (the team leads) are notified.
              </span>
            </Field>
            <Field label="Can send back to">
              {steps
                .filter((row) => row.id !== step.id)
                .map((row) => (
                  <Chip
                    key={row.id}
                    on={step.send_back_to.includes(row.id)}
                    disabled={!canEdit}
                    onClick={() => patch(step.id, { send_back_to: toggle(step.send_back_to, row.id) })}
                  >
                    {row.name}
                  </Chip>
                ))}
            </Field>
            {step.send_back_to.length > 0 && (
              <Field label="Sending back needs">
                <label className="flex items-center gap-2 pt-1 text-13 text-secondary">
                  <ToggleSwitch
                    value={step.send_back_needs_bug}
                    onChange={() => patch(step.id, { send_back_needs_bug: !step.send_back_needs_bug })}
                    disabled={!canEdit}
                    size="sm"
                  />
                  A reason and a bug {step.send_back_needs_bug ? "" : "(now: a reason only)"}
                </label>
              </Field>
            )}
          </div>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <div>
          <h3 className="text-16 font-semibold text-primary">Team labels</h3>
          <p className="text-13 text-tertiary">
            A teamspace's own words for the states. Only the name it sees changes; the state stays the same, so filters
            and reports don't. Leave empty to show the state's name.
          </p>
        </div>
        {teams.length === 0 ? (
          <span className="text-13 text-tertiary">This project has no teamspaces yet.</span>
        ) : (
          <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-surface-1 p-5">
            <div className="flex flex-wrap gap-1.5">
              {teams.map((team) => (
                <Chip key={team.id} on={team.id === labelTeam} onClick={() => setLabelTeam(team.id)}>
                  {team.name}
                </Chip>
              ))}
            </div>
            {labelTeam && (
              <div className="grid max-w-2xl grid-cols-[200px_16px_minmax(0,1fr)] items-center gap-x-3 gap-y-2">
                {states.map((state) => (
                  <div key={state.id} className="contents">
                    <span className="flex items-center gap-2 text-13 text-primary">
                      <StateGroupIcon stateGroup={state.group} color={state.color} />
                      <span className="truncate">{state.name}</span>
                    </span>
                    <ArrowRight className="size-3.5 text-tertiary" aria-hidden />
                    <Input
                      value={labelFor(labelTeam, state.id)}
                      placeholder={state.name}
                      maxLength={80}
                      disabled={!canEdit}
                      aria-label={`${teamName.get(labelTeam)} label for ${state.name}`}
                      onChange={(event) => setLabel(labelTeam, state.id, event.target.value)}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
});
