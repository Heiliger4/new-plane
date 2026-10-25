import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import {
  ArrowLeft,
  CalendarClock,
  Gauge,
  GitBranch,
  Info,
  Layers,
  Pencil,
  Plus,
  ShieldCheck,
  Trash2,
  Zap,
} from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type {
  IKPICatalog,
  IKPIScheduleRules,
  IKPITemplate,
  IKPITemplateVersion,
  IKPIVersionDimension,
  TKPIVersionUpdate,
} from "@plane/types";
import { Input, TextArea, ToggleSwitch } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { getDataSourceLabel, getDimensionPresentation } from "../registry";
import { SettingsSection, VersionStatusBadge, WeightChips, notifyError, notifySuccess } from "./common";
import { KPIDimensionModal } from "./dimension-modal";
import { KPIStandards } from "./reference-tables";

type Props = {
  workspaceSlug: string;
  template: IKPITemplate;
  version: IKPITemplateVersion;
  catalog: IKPICatalog;
  onBack: () => void;
  onSelectVersion: (versionId: string) => void;
  /** reloads the catalog and shows `versionId` (a new draft when one was branched) */
  onChanged: (versionId?: string) => Promise<void>;
};

type TTab = "dimensions" | "rules" | "standards";

const TABS: { key: TTab; label: string; icon: typeof Gauge }[] = [
  { key: "dimensions", label: "Dimensions & weights", icon: Layers },
  { key: "rules", label: "Schedule rules", icon: CalendarClock },
  { key: "standards", label: "Standards", icon: ShieldCheck },
];

/**
 * Keep the enabled weights at 100%: the edited ones stay as typed and what they freed (or took) is shared equally by
 * the other enabled dimensions, never pushing one below 0. Mirrors `spread_difference` on the server.
 */
function spreadDifference(
  weights: Record<string, string>,
  enabledKeys: string[],
  editedKeys: Set<string>
): Record<string, string> {
  const values = Object.fromEntries(
    enabledKeys.map((key) => [key, Math.max(0, Math.round(Number(weights[key]) || 0))])
  );
  const others = enabledKeys.filter((key) => !editedKeys.has(key));
  let difference = 100 - enabledKeys.reduce((sum, key) => sum + values[key], 0);
  if (difference === 0 || others.length === 0) return weights;
  while (difference !== 0) {
    const able = others.filter((key) => difference > 0 || values[key] > 0);
    if (able.length === 0) return weights;
    const share = Math.floor(Math.abs(difference) / able.length);
    const extra = Math.abs(difference) % able.length;
    const step = difference > 0 ? 1 : -1;
    let moved = 0;
    for (const [index, key] of able.entries()) {
      let amount = share + (index < extra ? 1 : 0);
      if (step < 0) amount = Math.min(amount, values[key]);
      values[key] += step * amount;
      moved += amount;
    }
    difference -= step * moved;
  }
  return { ...weights, ...Object.fromEntries(Object.entries(values).map(([key, value]) => [key, String(value)])) };
}

function DimensionCard(props: {
  dimension: IKPIVersionDimension;
  formulaLabel: string;
  formulaText: string;
  source: string;
  weight: string;
  canEdit: boolean;
  canToggle: boolean;
  onWeightChange: (value: string) => void;
  onWeightCommit: () => void;
  onToggle: () => void;
  onEdit: () => void;
  onRemove: () => void;
}) {
  const { dimension, formulaLabel, formulaText, source, weight, canEdit, canToggle } = props;
  const { icon: Icon, color } = getDimensionPresentation(dimension.formula);

  return (
    <div
      className={cn(
        "relative flex flex-col gap-3 overflow-hidden rounded-lg border border-subtle bg-surface-1 p-4 transition-opacity",
        { "opacity-55": !dimension.enabled }
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-2.5">
          <span
            className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-md"
            style={{ backgroundColor: `${color}1f`, color }}
          >
            <Icon className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-1.5 text-14 font-medium text-primary">
              {dimension.label}
              {!dimension.is_core && (
                <span className="font-normal rounded-full bg-layer-1 px-1.5 text-10 text-tertiary">Custom</span>
              )}
            </p>
            <p className="line-clamp-2 text-12 text-tertiary">{dimension.description}</p>
          </div>
        </div>
        <ToggleSwitch
          value={dimension.enabled}
          onChange={props.onToggle}
          disabled={!canToggle}
          label={`${dimension.enabled ? "Disable" : "Enable"} ${dimension.label}`}
        />
      </div>

      <div className="rounded-md bg-layer-1 px-2.5 py-1.5">
        <p className="text-11 text-tertiary">
          {formulaLabel} · {source}
        </p>
        <p className="font-mono text-11 text-secondary">{formulaText}</p>
      </div>

      <div className="flex items-center justify-between gap-3">
        <span className="text-12 text-tertiary">Benchmark weight</span>
        <span className="flex items-center gap-1">
          <Input
            type="number"
            min={0}
            max={100}
            value={dimension.enabled ? weight : "0"}
            onChange={(event) => props.onWeightChange(event.target.value)}
            onBlur={props.onWeightCommit}
            onKeyDown={(event) => {
              if (event.key === "Enter") props.onWeightCommit();
            }}
            disabled={!canEdit || !dimension.enabled}
            className="w-16 text-right"
            aria-label={`${dimension.label} weight value`}
          />
          <span className="text-13 text-tertiary">%</span>
        </span>
      </div>

      <div className="flex items-center justify-between text-11 text-tertiary">
        <span className="font-mono rounded-sm bg-layer-1 px-1.5 py-0.5 text-secondary">{dimension.short_label}</span>
        {canEdit && (
          <span className="flex items-center gap-1">
            <button
              type="button"
              className="flex items-center gap-1 rounded-sm px-1.5 py-1 hover:bg-layer-1 hover:text-primary"
              onClick={props.onEdit}
            >
              <Pencil className="h-3 w-3" /> Edit
            </button>
            {!dimension.is_core && (
              <button
                type="button"
                className="flex items-center gap-1 rounded-sm px-1.5 py-1 hover:bg-layer-1 hover:text-danger-primary"
                onClick={props.onRemove}
              >
                <Trash2 className="h-3 w-3" /> Remove
              </button>
            )}
          </span>
        )}
      </div>
    </div>
  );
}

export const KPIVersionStudio = observer(function KPIVersionStudio(props: Props) {
  const { workspaceSlug, template, version, catalog, onBack, onSelectVersion, onChanged } = props;
  const isAdmin = catalog.is_admin;
  const [tab, setTab] = useState<TTab>("dimensions");
  const [weights, setWeights] = useState<Record<string, string>>({});
  // weights typed by hand since the last save; the rest absorb the difference
  const [editedWeights, setEditedWeights] = useState<Set<string>>(new Set());
  const [rules, setRules] = useState<IKPIScheduleRules>(version.schedule_rules);
  const [notes, setNotes] = useState(version.notes);
  const [isBusy, setIsBusy] = useState(false);
  const [dimensionModal, setDimensionModal] = useState<{ open: boolean; dimension: IKPIVersionDimension | null }>({
    open: false,
    dimension: null,
  });

  useEffect(() => {
    setWeights(Object.fromEntries(version.dimensions.map((dimension) => [dimension.key, String(dimension.weight)])));
    setEditedWeights(new Set());
    setRules(version.schedule_rules);
    setNotes(version.notes);
  }, [version]);

  const isDraft = version.status === "draft";
  const canEdit = isAdmin && !isBusy;
  const weightsDirty = version.dimensions.some(
    (dimension) => dimension.enabled && weights[dimension.key] !== String(dimension.weight)
  );
  const rulesDirty =
    Number(rules.day_cost_rate) !== Number(version.schedule_rules.day_cost_rate) ||
    rules.bonus_active !== version.schedule_rules.bonus_active ||
    rules.penalty_active !== version.schedule_rules.penalty_active ||
    notes !== version.notes;
  const liveWeights = useMemo(
    () => Object.fromEntries(Object.entries(weights).map(([key, value]) => [key, Number(value) || 0])),
    [weights]
  );
  const total = version.dimensions
    .filter((dimension) => dimension.enabled)
    .reduce((sum, dimension) => sum + (liveWeights[dimension.key] ?? 0), 0);
  const enabledCount = version.dimensions.filter((dimension) => dimension.enabled).length;
  const versionsNewestFirst = template.versions;

  /** Every change goes through here; enforced versions branch into a new draft on the server. */
  const update = async (data: TKPIVersionUpdate, successMessage: string): Promise<boolean> => {
    setIsBusy(true);
    try {
      const result = await kpiFrameworkService.updateVersion(workspaceSlug, template.key, version.id, data);
      const rebalanced = result.rebalanced ? " The weights went over 100%, so they were rebalanced to 100%." : "";
      notifySuccess(
        result.branched ? `Draft ${result.version.version} created` : "Saved",
        (result.branched ? `${version.version} is locked, so the change was saved to a new draft.` : successMessage) +
          rebalanced
      );
      await onChanged(result.version.id);
      return true;
    } catch (error) {
      notifyError(error, "The version could not be saved.");
      return false;
    } finally {
      setIsBusy(false);
    }
  };

  const saveWeights = () =>
    update(
      {
        dimensions: version.dimensions
          .filter((dimension) => dimension.enabled)
          .map((dimension) => ({ key: dimension.key, weight: Math.round(Number(weights[dimension.key]) || 0) })),
      },
      "Dimension weights saved."
    );

  const saveRules = () =>
    update(
      { schedule_rules: { ...rules, day_cost_rate: Number(rules.day_cost_rate) }, notes },
      "Schedule rules saved."
    );

  const handleEnforce = async () => {
    setIsBusy(true);
    try {
      await kpiFrameworkService.enforceVersion(workspaceSlug, template.key, version.id);
      notifySuccess(
        `${version.version} enforced`,
        "Work started from today is scored with this version; the previous one is archived."
      );
      await onChanged(version.id);
    } catch (error) {
      notifyError(error, "The version could not be enforced.");
    } finally {
      setIsBusy(false);
    }
  };

  const handleDiscard = async () => {
    setIsBusy(true);
    try {
      await kpiFrameworkService.discardVersion(workspaceSlug, template.key, version.id);
      notifySuccess("Draft discarded", `${version.version} was removed.`);
      const fallback = template.versions.find((item) => item.id === template.active_version_id);
      await onChanged(fallback?.id);
    } catch (error) {
      notifyError(error, "The draft could not be discarded.");
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* hero */}
      <div className="overflow-hidden rounded-lg border border-subtle bg-gradient-to-br from-accent-subtle/60 via-surface-1 to-surface-1">
        <div className="space-y-4 p-5">
          <button
            type="button"
            onClick={onBack}
            className="flex items-center gap-1 text-12 text-tertiary hover:text-secondary"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> KPI catalog
          </button>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <span className="grid h-12 w-12 flex-shrink-0 place-items-center rounded-lg bg-accent-subtle text-accent-primary">
                <Gauge className="h-6 w-6" />
              </span>
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-20 font-semibold text-primary">{template.name}</h2>
                  <span className="font-mono rounded-md bg-layer-1 px-2 py-0.5 text-13 text-primary">
                    {version.version}
                  </span>
                  <VersionStatusBadge status={version.status} />
                </div>
                <p className="text-13 text-secondary">{template.description}</p>
                <p className="text-12 text-tertiary">
                  {version.enforced_date
                    ? `Enforced from ${renderFormattedDate(version.enforced_date)}`
                    : "Not yet enforced"}{" "}
                  · {template.teamspace_count} teamspace{template.teamspace_count === 1 ? "" : "s"} use this template
                </p>
              </div>
            </div>
            {isAdmin && isDraft && (
              <div className="flex items-center gap-2">
                <Button variant="secondary" onClick={() => void handleDiscard()} disabled={isBusy}>
                  Discard draft
                </Button>
                <Button
                  variant="primary"
                  onClick={() => void handleEnforce()}
                  disabled={isBusy || weightsDirty || rulesDirty || version.total_weight !== 100}
                >
                  <Zap className="h-3.5 w-3.5" /> Enforce this version
                </Button>
              </div>
            )}
          </div>

          {/* version switcher */}
          <div className="flex flex-wrap items-center gap-1.5">
            <GitBranch className="h-3.5 w-3.5 text-tertiary" />
            {versionsNewestFirst.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectVersion(item.id)}
                className={cn(
                  "flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-12 transition-colors",
                  item.id === version.id
                    ? "border-accent-strong bg-accent-subtle text-accent-primary"
                    : "border-subtle text-secondary hover:bg-layer-1"
                )}
              >
                <span
                  className={cn("h-1.5 w-1.5 rounded-full", {
                    "bg-success-primary": item.status === "active",
                    "bg-warning-primary": item.status === "draft",
                    "bg-layer-3": item.status === "historical",
                  })}
                />
                <span className="font-mono">{item.version}</span>
              </button>
            ))}
          </div>

          {/* summary */}
          <div className="flex flex-wrap items-center gap-3 rounded-md border border-subtle bg-surface-1 px-4 py-3">
            <span
              className={cn("rounded-md px-2 py-1 text-12 font-semibold", {
                "bg-success-subtle text-success-primary": total === 100,
                "bg-warning-subtle text-warning-primary": total < 100,
                "bg-danger-subtle text-danger-primary": total > 100,
              })}
            >
              {total}% allocated
            </span>
            <span className="text-12 text-tertiary">
              {enabledCount} of {version.dimensions.length} dimensions enabled · {rules.day_cost_rate} pts per working
              day
            </span>
            <div className="w-full">
              <WeightChips dimensions={version.dimensions} />
            </div>
          </div>
        </div>
      </div>

      {!isDraft && (
        <p className="flex items-center gap-2 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-13 text-secondary">
          <Info className="h-4 w-4 flex-shrink-0" />
          {version.status === "active" ? "Active" : "Historical"} versions are locked so past scores never change.
          Saving any change creates a new draft.
        </p>
      )}

      {/* tabs */}
      <div className="flex flex-wrap gap-1 rounded-lg border border-subtle bg-layer-1/50 p-1">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={cn(
              "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-13 font-medium transition-colors",
              tab === item.key ? "bg-surface-1 text-primary shadow-raised-100" : "text-tertiary hover:text-secondary"
            )}
          >
            <item.icon className="h-3.5 w-3.5" />
            {item.label}
          </button>
        ))}
      </div>

      {tab === "dimensions" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-12 text-tertiary">
              Changing a weight shares the difference equally across the other dimensions, so the total stays at 100%.
              Turning a dimension off redistributes its weight across the others.
            </p>
            {isAdmin && (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!canEdit}
                  onClick={() => setDimensionModal({ open: true, dimension: null })}
                >
                  <Plus className="h-3.5 w-3.5" /> Add dimension
                </Button>
                {weightsDirty && (
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={!canEdit}
                    onClick={() => {
                      setWeights(Object.fromEntries(version.dimensions.map((item) => [item.key, String(item.weight)])));
                      setEditedWeights(new Set());
                    }}
                  >
                    Reset
                  </Button>
                )}
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!canEdit || !weightsDirty}
                  onClick={() => void saveWeights()}
                >
                  Save weights
                </Button>
              </div>
            )}
          </div>
          <div className="grid grid-cols-1 gap-3">
            {version.dimensions.map((dimension) => {
              const formula = catalog.formulas.find((item) => item.key === dimension.formula);
              return (
                <DimensionCard
                  key={dimension.key}
                  dimension={dimension}
                  formulaLabel={formula?.label ?? dimension.formula}
                  formulaText={formula?.formula ?? ""}
                  source={getDataSourceLabel(formula?.source ?? "")}
                  weight={weights[dimension.key] ?? ""}
                  canEdit={canEdit}
                  canToggle={canEdit && !weightsDirty}
                  onWeightChange={(value) => setWeights((prev) => ({ ...prev, [dimension.key]: value }))}
                  onWeightCommit={() => {
                    if (weights[dimension.key] === String(dimension.weight) && !editedWeights.size) return;
                    const edited = new Set(editedWeights).add(dimension.key);
                    // once every dimension was typed by hand, the latest one is the only one held fixed
                    const held = edited.size >= enabledCount ? new Set([dimension.key]) : edited;
                    setEditedWeights(edited);
                    setWeights((prev) =>
                      spreadDifference(
                        prev,
                        version.dimensions.filter((item) => item.enabled).map((item) => item.key),
                        held
                      )
                    );
                  }}
                  onToggle={() =>
                    void update(
                      { dimensions: [{ key: dimension.key, enabled: !dimension.enabled }] },
                      dimension.enabled ? "Dimension disabled; weights redistributed." : "Dimension enabled."
                    )
                  }
                  onEdit={() => setDimensionModal({ open: true, dimension })}
                  onRemove={() => void update({ remove_dimension: dimension.key }, `${dimension.label} removed.`)}
                />
              );
            })}
          </div>
        </div>
      )}

      {tab === "rules" && (
        <SettingsSection
          title="Schedule day cost rules"
          description="Points added for early completion or deducted for overdue delivery, per working day."
          actions={
            isAdmin && (
              <Button variant="primary" size="sm" disabled={!canEdit || !rulesDirty} onClick={() => void saveRules()}>
                Save rules
              </Button>
            )
          }
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="space-y-1 rounded-md border border-subtle p-3">
              <span className="block text-12 font-medium text-secondary">Day cost rate</span>
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  min={0}
                  max={10}
                  step={0.5}
                  value={String(rules.day_cost_rate)}
                  onChange={(event) => setRules((prev) => ({ ...prev, day_cost_rate: Number(event.target.value) }))}
                  disabled={!canEdit}
                  className="w-24"
                />
                <span className="text-12 text-tertiary">points / working day</span>
              </div>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-md border border-subtle p-3">
              <span className="text-13 text-secondary">
                <span className="font-medium text-success-primary">+ Early delivery bonus</span>
                <span className="block text-11 text-tertiary">days early × day cost rate</span>
              </span>
              <ToggleSwitch
                value={rules.bonus_active}
                onChange={() => setRules((prev) => ({ ...prev, bonus_active: !prev.bonus_active }))}
                disabled={!canEdit}
              />
            </div>
            <div className="flex items-center justify-between gap-3 rounded-md border border-subtle p-3">
              <span className="text-13 text-secondary">
                <span className="font-medium text-danger-primary">− Overdue deduction</span>
                <span className="block text-11 text-tertiary">days late × day cost rate</span>
              </span>
              <ToggleSwitch
                value={rules.penalty_active}
                onChange={() => setRules((prev) => ({ ...prev, penalty_active: !prev.penalty_active }))}
                disabled={!canEdit}
              />
            </div>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="rounded-md bg-layer-1 p-3 text-12 text-secondary">
              <p className="mb-1 font-medium text-primary">Weekend exclusion</p>
              Saturdays and Sundays never count towards early or late days.
            </div>
            <div className="rounded-md bg-layer-1 p-3 text-12 text-secondary">
              <p className="mb-1 font-medium text-primary">Cross-weekend tasks</p>A task from Friday to Tuesday counts
              as 3 working days, so a weekend never causes a false late penalty.
            </div>
          </div>
          <div className="mt-4 rounded-md border border-subtle p-3 text-12 text-secondary">
            <p className="mb-1 font-medium text-primary">Worked example</p>A Large task (8 pts) finished 2 working days
            early earns 8 + 2 × {rules.day_cost_rate} ={" "}
            <span className="font-medium text-primary">{8 + 2 * Number(rules.day_cost_rate || 0)} pts</span>, a delivery
            score of {Math.round(((8 + 2 * Number(rules.day_cost_rate || 0)) / 8) * 100)}%.
          </div>
          <div className="mt-4 space-y-1">
            <span className="block text-12 font-medium text-secondary">Version notes</span>
            <TextArea
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              disabled={!canEdit}
              className="min-h-16 w-full text-13"
              placeholder="Why these weights and rules?"
            />
          </div>
        </SettingsSection>
      )}

      {tab === "standards" && <KPIStandards catalog={catalog} />}

      <KPIDimensionModal
        isOpen={dimensionModal.open}
        dimension={dimensionModal.dimension}
        formulas={catalog.formulas}
        isLocked={!isDraft}
        onClose={() => setDimensionModal({ open: false, dimension: null })}
        onSubmit={(data) =>
          update(
            data,
            dimensionModal.dimension ? "Dimension updated." : "Dimension added; balance the weights to 100%."
          )
        }
      />
    </div>
  );
});
