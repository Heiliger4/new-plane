import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { CalendarClock, Pencil, X } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IEstimateScale, TEstimateScaleFormData, TEstimateScaleTemplateKey } from "@plane/types";
import { Input, Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// hooks
import { useEstimateScale } from "@/hooks/use-estimate-scale";
// services
import { estimateScaleService } from "@/services/estimate-scale.service";
// local imports
import { SettingsSection, TableHead, notifyError, notifySuccess } from "./common";

type TSystem = "points" | "categories";
type TLevelDraft = { key: number; name: string; description: string };

const todayIso = () => {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

const pointsLabel = (points: number) => `${points} ${points === 1 ? "pt" : "pts"}`;

/** A level's share of the hardest level, as the backend computes it. */
const percentages = (points: number[]) => {
  const top = Math.max(...points.filter((value) => Number.isFinite(value)), 0);
  return points.map((value) => (top > 0 && Number.isFinite(value) ? Math.round((value / top) * 100) : 0));
};

/** Names, descriptions, system and template of the scale. Only workspace admins edit it. */
function ScaleEditor(props: {
  workspaceSlug: string;
  scale: IEstimateScale;
  onDone: (scale?: IEstimateScale) => void;
}) {
  const { workspaceSlug, scale, onDone } = props;
  const [system, setSystem] = useState<TSystem>(scale.type);
  const [template, setTemplate] = useState<TEstimateScaleTemplateKey>(scale.template);
  const [levels, setLevels] = useState<TLevelDraft[]>(
    scale.levels.map((level) => ({ key: level.key, name: level.name, description: level.description }))
  );
  const [isSubmitting, setIsSubmitting] = useState(false);

  const templates = scale.templates.filter((item) => item.type === system || item.key === "custom");

  const chooseSystem = (value: TSystem) => {
    setSystem(value);
    const first = scale.templates.find((item) => item.type === value);
    if (first?.names) {
      setTemplate(first.key);
      setLevels((current) => current.map((level, index) => ({ ...level, name: first.names?.[index] ?? level.name })));
    } else setTemplate("custom");
  };

  const chooseTemplate = (key: TEstimateScaleTemplateKey) => {
    setTemplate(key);
    const names = scale.templates.find((item) => item.key === key)?.names;
    if (names) setLevels((current) => current.map((level, index) => ({ ...level, name: names[index] ?? level.name })));
  };

  const setLevel = (index: number, field: "name" | "description", value: string) => {
    setLevels((current) => current.map((level, i) => (i === index ? { ...level, [field]: value } : level)));
    // renaming a level of a template makes the scale your own
    if (field === "name") setTemplate("custom");
  };

  const isValid = levels.every((level) => level.name.trim());

  const handleSave = async () => {
    setIsSubmitting(true);
    const data: TEstimateScaleFormData = {
      template,
      type: system,
      levels: levels.map((level) => ({ name: level.name.trim(), description: level.description.trim() })),
    };
    try {
      const updated = await estimateScaleService.updateScale(workspaceSlug, data);
      notifySuccess("Estimate scale saved", "Every project now uses the new scale.");
      onDone(updated);
    } catch (error) {
      notifyError(error, "The estimate scale could not be saved.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <span className="block text-12 font-medium text-secondary">Estimate system</span>
        <div className="flex gap-2">
          {(["points", "categories"] as TSystem[]).map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => chooseSystem(value)}
              className={cn("rounded-md border px-3 py-1.5 text-13", {
                "border-accent-strong bg-accent-subtle text-accent-primary": system === value,
                "border-subtle text-secondary hover:bg-layer-1": system !== value,
              })}
            >
              {value === "points" ? "Points" : "Categories"}
            </button>
          ))}
        </div>
      </div>
      <div className="space-y-1.5">
        <span className="block text-12 font-medium text-secondary">Template</span>
        <div className="grid gap-2 sm:grid-cols-2">
          {templates.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => chooseTemplate(item.key)}
              className={cn("rounded-md border px-3 py-2 text-left", {
                "border-accent-strong bg-accent-subtle": template === item.key,
                "border-subtle hover:bg-layer-1": template !== item.key,
              })}
            >
              <span className="block text-13 font-medium text-primary">{item.title}</span>
              <span className="block text-11 text-tertiary">
                {item.names ? item.names.join(", ") : "Name your own six levels"}
              </span>
            </button>
          ))}
        </div>
      </div>
      <div className="overflow-x-auto rounded-md border border-subtle">
        <table className="w-full min-w-[640px] text-13">
          <TableHead
            columns={[
              { label: "Level", className: "w-14" },
              { label: "Name" },
              { label: "Description" },
              { label: "KPI points", className: "w-24" },
              { label: "KPI %", className: "w-20" },
            ]}
          />
          <tbody className="divide-y divide-subtle">
            {levels.map((level, index) => (
              <tr key={level.key}>
                <td className="px-3 py-2 text-tertiary">{index + 1}</td>
                <td className="px-3 py-2">
                  <Input
                    value={level.name}
                    maxLength={20}
                    inputMode={system === "points" ? "decimal" : undefined}
                    onChange={(event) => setLevel(index, "name", event.target.value)}
                    className="w-full"
                    aria-label={`Level ${index + 1} name`}
                  />
                </td>
                <td className="px-3 py-2">
                  <Input
                    value={level.description}
                    maxLength={255}
                    placeholder="What work fits this level"
                    onChange={(event) => setLevel(index, "description", event.target.value)}
                    className="w-full"
                    aria-label={`Level ${index + 1} description`}
                  />
                </td>
                {/* points and percentages can't be edited here: they are set below, from a date */}
                <td className="px-3 py-2 text-tertiary">{pointsLabel(scale.levels[index]?.kpi_points ?? 0)}</td>
                <td className="px-3 py-2 text-tertiary">{scale.levels[index]?.kpi_percentage ?? 0}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {system === "points" && <p className="text-11 text-tertiary">Points scales need a number as each name.</p>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={() => onDone()}>
          Cancel
        </Button>
        <Button variant="primary" onClick={() => void handleSave()} loading={isSubmitting} disabled={!isValid}>
          Save scale
        </Button>
      </div>
    </div>
  );
}

/** New KPI points for the six levels, applying to work that starts on or after a date. */
function PointsEditor(props: {
  workspaceSlug: string;
  scale: IEstimateScale;
  onDone: (scale?: IEstimateScale) => void;
}) {
  const { workspaceSlug, scale, onDone } = props;
  const [values, setValues] = useState<string[]>(scale.levels.map((level) => String(level.kpi_points)));
  const [effectiveFrom, setEffectiveFrom] = useState(todayIso());
  const [isSubmitting, setIsSubmitting] = useState(false);

  const numbers = values.map((value) => Number(value));
  const preview = percentages(numbers);
  const isIncreasing = numbers.every((value, index) => index === 0 || value > numbers[index - 1]);
  const isValid =
    numbers.every((value) => Number.isFinite(value) && value > 0 && value <= 100) &&
    isIncreasing &&
    effectiveFrom >= todayIso();

  const handleSave = async () => {
    setIsSubmitting(true);
    try {
      const updated = await estimateScaleService.setPoints(workspaceSlug, effectiveFrom, numbers);
      notifySuccess(
        "KPI points saved",
        `They apply to work starting on or after ${renderFormattedDate(effectiveFrom)}.`
      );
      onDone(updated);
    } catch (error) {
      notifyError(error, "The KPI points could not be saved.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded-md border border-subtle">
        <table className="w-full min-w-[480px] text-13">
          <TableHead
            columns={[
              { label: "Level", className: "w-14" },
              { label: "Name" },
              { label: "KPI points", className: "w-32" },
              { label: "KPI %", className: "w-20" },
            ]}
          />
          <tbody className="divide-y divide-subtle">
            {scale.levels.map((level, index) => (
              <tr key={level.key}>
                <td className="px-3 py-2 text-tertiary">{level.key}</td>
                <td className="px-3 py-2 text-primary">{level.name}</td>
                <td className="px-3 py-2">
                  <Input
                    type="number"
                    min={0.1}
                    max={100}
                    step={0.1}
                    value={values[index]}
                    onChange={(event) =>
                      setValues((current) => current.map((value, i) => (i === index ? event.target.value : value)))
                    }
                    className="w-full"
                    aria-label={`${level.name} KPI points`}
                  />
                </td>
                <td className="px-3 py-2 text-tertiary">{preview[index]}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!isIncreasing && (
        <p className="text-11 text-danger-primary">Each level must be worth more points than the one before it.</p>
      )}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <span className="block text-12 font-medium text-secondary">Applies to work starting on or after</span>
          <Input
            type="date"
            min={todayIso()}
            value={effectiveFrom}
            onChange={(event) => setEffectiveFrom(event.target.value)}
            aria-label="Applies from"
          />
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => onDone()}>
            Cancel
          </Button>
          <Button variant="primary" onClick={() => void handleSave()} loading={isSubmitting} disabled={!isValid}>
            Save points
          </Button>
        </div>
      </div>
    </div>
  );
}

/**
 * The workspace estimate scale: six levels every project uses for work item estimates. Each level's KPI points
 * drive the Delivery dimension; work items without an estimate count as level 1.
 */
export const KPIEstimateScaleSettings = observer(function KPIEstimateScaleSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { scale, mutate } = useEstimateScale(workspaceSlug);
  const [mode, setMode] = useState<"view" | "scale" | "points">("view");

  useEffect(() => {
    if (scale && !scale.is_admin) setMode("view");
  }, [scale]);

  const today = todayIso();
  const upcoming = useMemo(
    () => (scale?.points_versions ?? []).filter((version) => version.effective_from > today),
    [scale, today]
  );

  if (!scale)
    return (
      <Loader className="space-y-2">
        <Loader.Item height="200px" />
      </Loader>
    );

  const handleDone = (updated?: IEstimateScale) => {
    if (updated) void mutate(updated, { revalidate: false });
    setMode("view");
  };

  const handleCancelUpcoming = async (effectiveFrom: string) => {
    try {
      const updated = await estimateScaleService.cancelPoints(workspaceSlug, effectiveFrom);
      notifySuccess("Planned points cancelled", `Nothing changes on ${renderFormattedDate(effectiveFrom)}.`);
      await mutate(updated, { revalidate: false });
    } catch (error) {
      notifyError(error, "The planned points could not be cancelled.");
    }
  };

  const templateTitle = scale.templates.find((item) => item.key === scale.template)?.title ?? "Custom";

  return (
    <SettingsSection
      title="Estimate scale"
      description="One six-level scale every project uses to estimate work items. A level's KPI points feed the Delivery score; work items without an estimate count as level 1."
      actions={
        scale.is_admin &&
        mode === "view" && (
          <>
            <Button variant="secondary" size="sm" onClick={() => setMode("points")}>
              <CalendarClock className="h-3.5 w-3.5" /> Change KPI points
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setMode("scale")}>
              <Pencil className="h-3.5 w-3.5" /> Edit scale
            </Button>
          </>
        )
      }
    >
      {mode === "scale" && <ScaleEditor workspaceSlug={workspaceSlug} scale={scale} onDone={handleDone} />}
      {mode === "points" && <PointsEditor workspaceSlug={workspaceSlug} scale={scale} onDone={handleDone} />}
      {mode === "view" && (
        <div className="space-y-3">
          <p className="text-12 text-secondary">
            {scale.type === "points" ? "Points" : "Categories"} · {templateTitle}
          </p>
          <div className="overflow-x-auto rounded-md border border-subtle">
            <table className="w-full min-w-[560px] text-13">
              <TableHead
                columns={[
                  { label: "Level", className: "w-14" },
                  { label: "Name" },
                  { label: "Description" },
                  { label: "KPI points", className: "w-24" },
                  { label: "KPI %", className: "w-20" },
                ]}
              />
              <tbody className="divide-y divide-subtle">
                {scale.levels.map((level) => (
                  <tr key={level.key}>
                    <td className="px-3 py-2 text-tertiary">{level.key}</td>
                    <td className="px-3 py-2 font-medium text-primary">{level.name}</td>
                    <td className="px-3 py-2 text-12 text-secondary">{level.description || "-"}</td>
                    <td className="px-3 py-2 text-secondary">{pointsLabel(level.kpi_points)}</td>
                    <td className="px-3 py-2">
                      <span className="rounded-sm bg-success-subtle px-1.5 py-0.5 text-11 font-medium text-success-primary">
                        {level.kpi_percentage}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {upcoming.map((version) => (
            <div
              key={version.effective_from}
              className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-12"
            >
              <span className="text-secondary">
                From {renderFormattedDate(version.effective_from)}:{" "}
                <span className="text-primary">{version.points.map((value) => pointsLabel(value)).join(" · ")}</span>
              </span>
              {scale.is_admin && (
                <button
                  type="button"
                  className="inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-tertiary hover:bg-layer-2 hover:text-danger-primary"
                  onClick={() => void handleCancelUpcoming(version.effective_from)}
                >
                  <X className="h-3 w-3" /> Cancel
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </SettingsSection>
  );
});
