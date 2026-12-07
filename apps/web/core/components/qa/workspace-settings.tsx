import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import Link from "next/link";
import { ChevronRight, GripVertical, Pencil, Plus, Star, Trash2, Users } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type {
  TQaDefectStatus,
  TQaDefectStatusFormData,
  TQaIssuePriority,
  TQaOption,
  TQaOptionFormData,
  TQaOptionKind,
  TQaTab,
  TQaTracker,
  TQaTrackerFormData,
  TQaResultValue,
  TQaResultValueFormData,
  TQaWorkspaceSettings,
} from "@plane/types";
import { EModalPosition, EModalWidth, ModalCore, ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { ProjectTeamspacePicker } from "@/components/project-teamspaces/global/project-teamspace-picker";
import { useGlobalTeams } from "@/components/project-teamspaces/global/use-global-teams";
// services
import { qaService } from "@/services/qa.service";
// local imports
import { inputClass, labelClass, qaErrorMessage, qaToastError, qaToastSuccess } from "./helpers";
import {
  QA_COUNTS_AS,
  QA_COUNTS_AS_LABEL,
  QA_STATUS_KIND_LABEL,
  QA_STATUS_KINDS,
  QA_TONES,
  QA_TONE_CLASS,
  resultClass,
  useQaDefectStatuses,
  useQaOptions,
  useQaResultValues,
  useQaWorkspaceSettings,
} from "./result-values";
import { QaSelect } from "./select";

type Props = { workspaceSlug: string };
/** a section edits one tracker's settings */
type SectionProps = Props & { tracker: string };

export const QA_BUG_FIELDS: { key: string; label: string }[] = [
  { key: "steps", label: "Steps to reproduce" },
  { key: "expected", label: "Expected result" },
  { key: "actual", label: "Actual result" },
  { key: "evidence", label: "Evidence (Jam or image)" },
  { key: "found_in_build", label: "Found in build" },
  { key: "environment", label: "Environment" },
  { key: "assignee", label: "Assignee" },
  { key: "labels", label: "Labels" },
  { key: "priority", label: "Priority" },
];

const STATUS_COLORS = ["#3A7BD5", "#D98E04", "#7B61FF", "#B42318", "#2E8B57", "#8A8F98", "#0E7C86", "#C2410C"];

const SECTIONS = [
  { id: "qa-results", label: "Result values" },
  { id: "qa-statuses", label: "Defect statuses" },
  { id: "qa-workflow", label: "Status permissions" },
  { id: "qa-severity", label: "Severities" },
  { id: "qa-priority", label: "Priorities" },
  { id: "qa-label", label: "Labels" },
  { id: "qa-bugs", label: "Bug fields" },
  { id: "qa-evidence", label: "Evidence" },
];

// ---------- building blocks ----------

function Section(props: {
  id: string;
  title: string;
  description?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section id={props.id} className={cn("scroll-mt-6 rounded-lg border border-subtle", props.className)}>
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle px-5 py-3">
        <div className="min-w-0">
          <h3 className="text-15 font-semibold text-primary">{props.title}</h3>
          {props.description && <p className="text-12 text-tertiary">{props.description}</p>}
        </div>
        {props.action}
      </header>
      <div className="px-5">{props.children}</div>
    </section>
  );
}

function Row(props: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-2 border-b border-subtle py-3 last:border-b-0 sm:flex-row sm:items-start sm:gap-6">
      <div className="sm:w-48 sm:flex-shrink-0 sm:pt-1">
        <div className="text-13 font-medium text-primary">{props.title}</div>
        {props.description && <div className="mt-0.5 text-12 text-tertiary">{props.description}</div>}
      </div>
      <div className="min-w-0 flex-1">{props.children}</div>
    </div>
  );
}

function IconButton(props: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  danger?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={props.label}
      aria-label={props.label}
      disabled={props.disabled}
      onClick={props.onClick}
      className={cn(
        "grid h-7 w-7 place-items-center rounded text-tertiary transition-colors disabled:cursor-not-allowed disabled:opacity-30",
        props.danger ? "hover:bg-danger-subtle hover:text-danger-primary" : "hover:bg-layer-2 hover:text-primary"
      )}
    >
      {props.children}
    </button>
  );
}

/**
 * Drag to reorder a list: rows take item(index) (drop target) and a DragHandle (six dots) that starts the drag. The
 * handle also moves its row with the arrow keys.
 */
export function useSortable(onMove: (from: number, to: number) => void) {
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const end = () => {
    setDragging(null);
    setOver(null);
  };
  const item = (index: number) => ({
    onDragOver: (event: React.DragEvent) => {
      if (dragging === null) return;
      event.preventDefault();
      if (over !== index) setOver(index);
    },
    onDrop: (event: React.DragEvent) => {
      event.preventDefault();
      if (dragging !== null && dragging !== index) onMove(dragging, index);
      end();
    },
    className: cn(
      "transition-colors",
      dragging === index && "opacity-40",
      over === index && dragging !== null && dragging !== index && "bg-accent-primary/5"
    ),
  });
  const handle = (index: number, count: number) => ({
    draggable: true,
    onDragStart: (event: React.DragEvent<HTMLElement>) => {
      setDragging(index);
      event.dataTransfer.effectAllowed = "move";
      const row = event.currentTarget.closest("li");
      if (row) event.dataTransfer.setDragImage(row, 12, 12);
    },
    onDragEnd: end,
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === "ArrowUp" && index > 0) {
        event.preventDefault();
        onMove(index, index - 1);
      } else if (event.key === "ArrowDown" && index < count - 1) {
        event.preventDefault();
        onMove(index, index + 1);
      }
    },
  });
  return { item, handle };
}

export function DragHandle(props: ReturnType<ReturnType<typeof useSortable>["handle"]>) {
  return (
    <button
      type="button"
      {...props}
      className="grid h-7 w-5 flex-shrink-0 cursor-grab place-items-center rounded text-placeholder hover:bg-layer-1 hover:text-secondary active:cursor-grabbing"
      aria-label="Drag to reorder (or use the arrow keys)"
      title="Drag to reorder"
    >
      <GripVertical className="h-4 w-4" />
    </button>
  );
}

function FormModal(props: {
  isOpen: boolean;
  title: string;
  submitLabel: string;
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: () => void;
  children: React.ReactNode;
}) {
  return (
    <ModalCore
      isOpen={props.isOpen}
      handleClose={() => !props.isSubmitting && props.onClose()}
      position={EModalPosition.TOP}
      width={EModalWidth.XL}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          props.onSubmit();
        }}
      >
        <div className="flex flex-col gap-4 p-5">
          <h3 className="text-18 font-semibold text-primary">{props.title}</h3>
          {props.children}
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="secondary" type="button" onClick={props.onClose} disabled={props.isSubmitting}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={props.isSubmitting}>
            {props.submitLabel}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
}

function FieldError(props: { message?: string }) {
  return props.message ? <p className="mt-1 text-12 text-danger-primary">{props.message}</p> : null;
}

/** Delete a list item; when anything uses it, the user picks what takes its place. */
function DeleteModal(props: {
  isOpen: boolean;
  name: string;
  usage: number;
  usageText: string;
  options: { value: string; label: string }[];
  onClose: () => void;
  onDelete: (replaceWith?: string) => Promise<void>;
}) {
  const [replaceWith, setReplaceWith] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setReplaceWith(""), [props.isOpen]);
  const needsReplacement = props.usage > 0;
  return (
    <ModalCore
      isOpen={props.isOpen}
      handleClose={() => !busy && props.onClose()}
      position={EModalPosition.CENTER}
      width={EModalWidth.LG}
    >
      <div className="flex flex-col gap-3 p-5">
        <h3 className="text-16 font-semibold text-primary">Delete {props.name}?</h3>
        {needsReplacement ? (
          <>
            <p className="text-13 text-secondary">{props.usageText}</p>
            <QaSelect
              value={replaceWith}
              onChange={setReplaceWith}
              placeholder="Choose what takes its place"
              ariaLabel="Replace with"
              options={props.options}
            />
          </>
        ) : (
          <p className="text-13 text-secondary">Nothing uses it yet. This cannot be undone.</p>
        )}
      </div>
      <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
        <Button variant="secondary" onClick={props.onClose} disabled={busy}>
          Cancel
        </Button>
        <Button
          variant="error-fill"
          loading={busy}
          disabled={needsReplacement && !replaceWith}
          onClick={() => {
            setBusy(true);
            void props.onDelete(needsReplacement ? replaceWith : undefined).finally(() => setBusy(false));
          }}
        >
          Delete
        </Button>
      </div>
    </ModalCore>
  );
}

const move = <T,>(items: T[], from: number, to: number) => {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
};

// ---------- result values ----------

const EMPTY_RESULT: TQaResultValueFormData = {
  label: "",
  description: "",
  counts_as: "failed",
  tone: "red",
  shortcut: "",
};

function ResultValues(props: SectionProps) {
  const { workspaceSlug, tracker } = props;
  const { values, mutate } = useQaResultValues(workspaceSlug, tracker);
  const [editing, setEditing] = useState<TQaResultValue | "new">();
  const [form, setForm] = useState<TQaResultValueFormData>(EMPTY_RESULT);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<TQaResultValue>();
  const current = editing && editing !== "new" ? editing : undefined;

  const open = (value: TQaResultValue | "new") => {
    setErrors({});
    setForm(
      value === "new"
        ? EMPTY_RESULT
        : {
            label: value.label,
            description: value.description,
            counts_as: value.counts_as,
            tone: value.tone,
            shortcut: value.shortcut,
          }
    );
    setEditing(value);
  };

  const save = async () => {
    setSaving(true);
    try {
      const next = current
        ? await qaService.updateResultValue(workspaceSlug, current.id, form)
        : await qaService.createResultValue(workspaceSlug, tracker, form);
      await mutate(next, { revalidate: false });
      setEditing(undefined);
      qaToastSuccess(current ? "Result value saved" : "Result value added");
    } catch (error) {
      const data = (error ?? {}) as Record<string, string[] | string>;
      const fieldErrors: Record<string, string> = {};
      for (const key of ["label", "counts_as", "shortcut", "description"])
        if (Array.isArray(data[key])) fieldErrors[key] = (data[key] as string[])[0];
      setErrors(fieldErrors);
      if (!Object.keys(fieldErrors).length) qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  const reorder = async (from: number, to: number) => {
    const next = move(values, from, to);
    await mutate(next, { revalidate: false });
    try {
      await mutate(
        await qaService.orderResultValues(
          workspaceSlug,
          tracker,
          next.map((v) => v.id)
        ),
        { revalidate: false }
      );
    } catch (error) {
      await mutate();
      qaToastError(error);
    }
  };
  const sortable = useSortable((from, to) => void reorder(from, to));

  return (
    <Section
      id="qa-results"
      title="Result values"
      description="What a QA records on a case."
      action={
        <Button variant="secondary" prependIcon={<Plus className="h-3.5 w-3.5" />} onClick={() => open("new")}>
          Add result value
        </Button>
      }
    >
      <ul className="divide-y divide-subtle">
        {values.map((value, index) => (
          <li
            key={value.id}
            onDragOver={sortable.item(index).onDragOver}
            onDrop={sortable.item(index).onDrop}
            className={cn("flex items-center gap-3 py-2", sortable.item(index).className)}
          >
            <DragHandle {...sortable.handle(index, values.length)} />
            <span
              className={cn(
                "w-[120px] flex-shrink-0 truncate rounded px-2 py-1 text-12 font-semibold",
                resultClass(value)
              )}
            >
              {value.label}
            </span>
            <span
              className="min-w-0 flex-1 truncate text-13 text-secondary"
              title={`${value.usage.toLocaleString()} results`}
            >
              {value.description}
            </span>
            <span
              className="hidden rounded bg-layer-1 px-2 py-0.5 text-11 font-semibold text-secondary sm:inline"
              title="Counts as"
            >
              {QA_COUNTS_AS_LABEL[value.counts_as]}
            </span>
            <kbd
              className="hidden w-7 rounded border border-subtle text-center text-11 text-secondary uppercase md:inline-block"
              title="Shortcut on the test case page"
            >
              {value.shortcut || "–"}
            </kbd>
            <span className="flex">
              <IconButton label={`Edit ${value.label}`} onClick={() => open(value)}>
                <Pencil className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton
                label={value.protected ? `${value.label} is built in and cannot be deleted` : `Delete ${value.label}`}
                disabled={value.protected}
                danger
                onClick={() => setDeleting(value)}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </IconButton>
            </span>
          </li>
        ))}
      </ul>

      <FormModal
        isOpen={!!editing}
        title={current ? `Edit ${current.label}` : "Add a result value"}
        submitLabel={current ? "Save" : "Add"}
        isSubmitting={saving}
        onClose={() => setEditing(undefined)}
        onSubmit={() => void save()}
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_120px]">
          <div>
            <label className={labelClass} htmlFor="qa-rv-label">
              Name
            </label>
            <input
              id="qa-rv-label"
              className={inputClass}
              value={form.label}
              maxLength={64}
              placeholder="Blocked/E"
              onChange={(e) => setForm({ ...form, label: e.target.value })}
            />
            <FieldError message={errors.label} />
          </div>
          <div>
            <label className={labelClass} htmlFor="qa-rv-shortcut">
              Shortcut key
            </label>
            <input
              id="qa-rv-shortcut"
              className={cn(inputClass, "uppercase")}
              value={form.shortcut}
              maxLength={1}
              placeholder="E"
              onChange={(e) => setForm({ ...form, shortcut: e.target.value.toLowerCase() })}
            />
            <FieldError message={errors.shortcut} />
          </div>
        </div>
        <div>
          <label className={labelClass} htmlFor="qa-rv-description">
            What it means
          </label>
          <input
            id="qa-rv-description"
            className={inputClass}
            value={form.description}
            maxLength={255}
            placeholder="The test environment is down"
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <div>
          <span className={labelClass}>Counts as</span>
          <QaSelect
            value={form.counts_as}
            disabled={current?.protected}
            ariaLabel="Counts as"
            onChange={(v) => setForm({ ...form, counts_as: v as TQaResultValueFormData["counts_as"] })}
            options={QA_COUNTS_AS.map((c) => ({ value: c.value, label: c.label, hint: c.description }))}
          />
          {current?.protected && (
            <p className="mt-1 text-12 text-tertiary">Built in: test runs rely on what it counts as.</p>
          )}
          <FieldError message={errors.counts_as} />
        </div>
        <div>
          <span className={labelClass}>Colour</span>
          <div className="flex flex-wrap gap-2">
            {QA_TONES.map((tone) => (
              <button
                key={tone.value}
                type="button"
                aria-pressed={form.tone === tone.value}
                onClick={() => setForm({ ...form, tone: tone.value })}
                className={cn(
                  "rounded px-2.5 py-1 text-12 font-semibold",
                  QA_TONE_CLASS[tone.value],
                  form.tone === tone.value ? "ring-2 ring-accent-strong" : "opacity-80 hover:opacity-100"
                )}
              >
                {tone.label}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-2 rounded-md bg-layer-1 px-3 py-2 text-12 text-secondary">
          Preview
          <span className={cn("rounded px-2 py-0.5 font-semibold", resultClass(form))}>{form.label || "Name"}</span>
        </div>
      </FormModal>

      <DeleteModal
        isOpen={!!deleting}
        name={deleting?.label ?? ""}
        usage={deleting?.usage ?? 0}
        usageText={`${(deleting?.usage ?? 0).toLocaleString()} results in this workspace's test runs, closed runs included, use ${deleting?.label}. Choose the value they change to.`}
        options={values.filter((v) => v.id !== deleting?.id).map((v) => ({ value: v.key, label: v.label }))}
        onClose={() => setDeleting(undefined)}
        onDelete={async (replaceWith) => {
          if (!deleting) return;
          try {
            await mutate(await qaService.deleteResultValue(workspaceSlug, deleting.id, replaceWith), {
              revalidate: false,
            });
            setDeleting(undefined);
            qaToastSuccess(`${deleting.label} deleted`);
          } catch (error) {
            qaToastError(error, "Not deleted");
          }
        }}
      />
    </Section>
  );
}

// ---------- defect statuses ----------

const EMPTY_STATUS: TQaDefectStatusFormData = {
  name: "",
  description: "",
  kind: "open",
  color: STATUS_COLORS[0],
  is_default: false,
  set_team_ids: [],
};

/**
 * The defect workflow, as a matrix: for each status, whether it belongs to one teamspace, who may move an issue to
 * it (it only shows in their "Move to" list) and who may change an issue while it is there. Empty: everyone.
 */
function StatusWorkflow(props: SectionProps) {
  const { workspaceSlug, tracker } = props;
  const { data: statuses = [], mutate } = useQaDefectStatuses(workspaceSlug, tracker);
  const save = async (statusId: string, data: Partial<TQaDefectStatusFormData>) => {
    try {
      await mutate(await qaService.updateDefectStatus(workspaceSlug, statusId, data), { revalidate: false });
    } catch (error) {
      qaToastError(error);
    }
  };

  return (
    <Section
      id="qa-workflow"
      title="Status permissions"
      description="The teamspaces each status is for (they move issues to it), and who can change an issue while it is there. Empty means everyone; admins always can."
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] table-fixed border-collapse text-13">
          <thead>
            <tr className="text-left text-11 font-semibold text-tertiary">
              <th className="py-2 pr-3">Status</th>
              <th className="px-3 py-2" title="Who moves issues to it; only they see it in Move to">
                Teamspaces
              </th>
              <th className="px-3 py-2">Can change while in it</th>
            </tr>
          </thead>
          <tbody>
            {statuses.map((item) => {
              return (
                <tr key={item.id} className="border-t border-subtle">
                  <td className="py-2 pr-3">
                    <span className="flex items-center gap-2 font-medium text-primary">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: item.color }} />
                      {item.name}
                    </span>
                  </td>
                  <td className="px-3 py-2">
                    <ProjectTeamspacePicker
                      workspaceSlug={workspaceSlug}
                      value={item.set_team_ids}
                      onChange={(ids) => void save(item.id, { set_team_ids: ids })}
                      placeholder="Everyone"
                    />
                  </td>
                  <td className="px-3 py-2">
                    <ProjectTeamspacePicker
                      workspaceSlug={workspaceSlug}
                      value={item.edit_team_ids}
                      onChange={(ids) => void save(item.id, { edit_team_ids: ids })}
                      placeholder="Everyone"
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Section>
  );
}

function DefectStatuses(props: SectionProps) {
  const { workspaceSlug, tracker } = props;
  const { data: statuses = [], mutate } = useQaDefectStatuses(workspaceSlug, tracker);
  const [editing, setEditing] = useState<TQaDefectStatus | "new">();
  const [form, setForm] = useState<TQaDefectStatusFormData>(EMPTY_STATUS);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<TQaDefectStatus>();
  const current = editing && editing !== "new" ? editing : undefined;

  const open = (item: TQaDefectStatus | "new") => {
    setErrors({});
    setForm(
      item === "new"
        ? EMPTY_STATUS
        : {
            name: item.name,
            description: item.description,
            kind: item.kind,
            color: item.color,
            is_default: item.is_default,
            set_team_ids: item.set_team_ids,
          }
    );
    setEditing(item);
  };

  const save = async () => {
    setSaving(true);
    try {
      const data = current?.is_default ? { ...form, is_default: true } : form;
      const next = current
        ? await qaService.updateDefectStatus(workspaceSlug, current.id, data)
        : await qaService.createDefectStatus(workspaceSlug, tracker, data);
      await mutate(next, { revalidate: false });
      setEditing(undefined);
      qaToastSuccess(current ? "Status saved" : "Status added");
    } catch (error) {
      const data = (error ?? {}) as Record<string, string[] | string>;
      const fieldErrors: Record<string, string> = {};
      for (const key of ["name", "color", "kind"])
        if (Array.isArray(data[key])) fieldErrors[key] = (data[key] as string[])[0];
      setErrors(fieldErrors);
      if (!Object.keys(fieldErrors).length) qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  const makeDefault = async (item: TQaDefectStatus) => {
    try {
      await mutate(await qaService.updateDefectStatus(workspaceSlug, item.id, { is_default: true }), {
        revalidate: false,
      });
    } catch (error) {
      qaToastError(error);
    }
  };

  const reorder = async (from: number, to: number) => {
    const next = move(statuses, from, to);
    await mutate(next, { revalidate: false });
    try {
      await mutate(
        await qaService.orderDefectStatuses(
          workspaceSlug,
          tracker,
          next.map((s) => s.id)
        ),
        { revalidate: false }
      );
    } catch (error) {
      await mutate();
      qaToastError(error);
    }
  };
  const sortable = useSortable((from, to) => void reorder(from, to));

  return (
    <Section
      id="qa-statuses"
      title="Defect statuses"
      description="The steps a defect goes through."
      action={
        <Button variant="secondary" prependIcon={<Plus className="h-3.5 w-3.5" />} onClick={() => open("new")}>
          Add status
        </Button>
      }
    >
      <ul className="divide-y divide-subtle">
        {statuses.map((item, index) => (
          <li
            key={item.id}
            onDragOver={sortable.item(index).onDragOver}
            onDrop={sortable.item(index).onDrop}
            className={cn("flex items-center gap-3 py-2", sortable.item(index).className)}
          >
            <DragHandle {...sortable.handle(index, statuses.length)} />
            <span className="flex w-[160px] flex-shrink-0 items-center gap-2">
              <span className="h-2.5 w-2.5 flex-shrink-0 rounded-full" style={{ backgroundColor: item.color }} />
              <span className="truncate text-13 font-medium text-primary">{item.name}</span>
            </span>
            <span
              className="min-w-0 flex-1 truncate text-13 text-secondary"
              title={`${item.usage.toLocaleString()} defects`}
            >
              {item.description}
            </span>
            {item.is_default ? (
              <span className="rounded bg-accent-subtle px-2 py-0.5 text-11 font-semibold text-accent-primary">
                Default
              </span>
            ) : (
              <IconButton label={`Make ${item.name} the default`} onClick={() => void makeDefault(item)}>
                <Star className="h-3.5 w-3.5" />
              </IconButton>
            )}
            <span className="hidden rounded bg-layer-1 px-2 py-0.5 text-11 font-semibold text-secondary sm:inline">
              {QA_STATUS_KIND_LABEL[item.kind]}
            </span>
            <span className="flex">
              <IconButton label={`Edit ${item.name}`} onClick={() => open(item)}>
                <Pencil className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton
                label={statuses.length === 1 ? "Keep at least one status" : `Delete ${item.name}`}
                disabled={statuses.length === 1}
                danger
                onClick={() => setDeleting(item)}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </IconButton>
            </span>
          </li>
        ))}
      </ul>

      <FormModal
        isOpen={!!editing}
        title={current ? `Edit ${current.name}` : "Add a defect status"}
        submitLabel={current ? "Save" : "Add"}
        isSubmitting={saving}
        onClose={() => setEditing(undefined)}
        onSubmit={() => void save()}
      >
        <div>
          <label className={labelClass} htmlFor="qa-ds-name">
            Name
          </label>
          <input
            id="qa-ds-name"
            className={inputClass}
            value={form.name}
            maxLength={64}
            placeholder="Fixed"
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <FieldError message={errors.name} />
        </div>
        <div>
          <label className={labelClass} htmlFor="qa-ds-description">
            What it means
          </label>
          <input
            id="qa-ds-description"
            className={inputClass}
            value={form.description}
            maxLength={255}
            placeholder="Resolved by the developer, not yet ready for test"
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <div>
          <span className={labelClass}>Behaves as</span>
          <QaSelect
            value={form.kind}
            ariaLabel="Behaves as"
            onChange={(v) => setForm({ ...form, kind: v as TQaDefectStatusFormData["kind"] })}
            options={QA_STATUS_KINDS.map((k) => ({ value: k.value, label: k.label, hint: k.description }))}
          />
        </div>
        <div>
          <span className={labelClass}>Teamspaces</span>
          <ProjectTeamspacePicker
            workspaceSlug={workspaceSlug}
            value={form.set_team_ids ?? []}
            onChange={(ids) => setForm({ ...form, set_team_ids: ids })}
            placeholder="Every teamspace"
          />
          <p className="mt-1 text-11 text-tertiary">Only they move issues to it and see it in Move to.</p>
        </div>
        <div>
          <span className={labelClass}>Colour</span>
          <div className="flex flex-wrap items-center gap-2">
            {STATUS_COLORS.map((color) => (
              <button
                key={color}
                type="button"
                aria-label={color}
                aria-pressed={form.color.toUpperCase() === color}
                onClick={() => setForm({ ...form, color })}
                className={cn(
                  "h-6 w-6 rounded-full",
                  form.color.toUpperCase() === color && "ring-2 ring-accent-strong ring-offset-2"
                )}
                style={{ backgroundColor: color }}
              />
            ))}
            <input
              className={cn(inputClass, "font-mono w-28")}
              value={form.color}
              maxLength={7}
              aria-label="Colour code"
              onChange={(e) => setForm({ ...form, color: e.target.value })}
            />
          </div>
          <FieldError message={errors.color} />
        </div>
        <div className="flex items-center gap-2 text-13 text-primary">
          <ToggleSwitch
            value={form.is_default || !!current?.is_default}
            disabled={!!current?.is_default}
            onChange={(v) => setForm({ ...form, is_default: v })}
            label="New defects start here"
          />
          <span>New defects start here</span>
        </div>
      </FormModal>

      <DeleteModal
        isOpen={!!deleting}
        name={deleting?.name ?? ""}
        usage={deleting?.usage ?? 0}
        usageText={`${(deleting?.usage ?? 0).toLocaleString()} defects are ${deleting?.name}. Choose the status they move to.`}
        options={statuses.filter((s) => s.id !== deleting?.id).map((s) => ({ value: s.id, label: s.name }))}
        onClose={() => setDeleting(undefined)}
        onDelete={async (replaceWith) => {
          if (!deleting) return;
          try {
            await mutate(await qaService.deleteDefectStatus(workspaceSlug, deleting.id, replaceWith), {
              revalidate: false,
            });
            setDeleting(undefined);
            qaToastSuccess(`${deleting.name} deleted`);
          } catch (error) {
            qaToastError(error, qaErrorMessage(error, "Not deleted"));
          }
        }}
      />
    </Section>
  );
}

// ---------- severities, priorities, labels ----------

const OPTION_TEXT: Record<TQaOptionKind, { title: string; one: string; description: string; placeholder: string }> = {
  severity: {
    title: "Severities",
    one: "severity",
    description: "A case's category and a bug's severity.",
    placeholder: "Blocker",
  },
  priority: { title: "Priorities", one: "priority", description: "How soon a bug needs a fix.", placeholder: "P1" },
  label: { title: "Labels", one: "label", description: "Tags a QA puts on a bug.", placeholder: "Regression" },
};

const ISSUE_PRIORITIES: { value: TQaIssuePriority; label: string }[] = [
  { value: "urgent", label: "Urgent" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
  { value: "none", label: "None" },
];

const EMPTY_OPTION: TQaOptionFormData = {
  name: "",
  color: STATUS_COLORS[0],
  needs_evidence: false,
  issue_priority: "medium",
};

function OptionList(props: SectionProps & { kind: TQaOptionKind }) {
  const { workspaceSlug, tracker, kind } = props;
  const text = OPTION_TEXT[kind];
  const { options, mutate } = useQaOptions(kind, workspaceSlug, tracker);
  const [editing, setEditing] = useState<TQaOption | "new">();
  const [form, setForm] = useState<TQaOptionFormData>(EMPTY_OPTION);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<TQaOption>();
  const current = editing && editing !== "new" ? editing : undefined;

  const open = (item: TQaOption | "new") => {
    setErrors({});
    setForm(
      item === "new"
        ? EMPTY_OPTION
        : {
            name: item.name,
            color: item.color,
            needs_evidence: item.needs_evidence,
            issue_priority: item.issue_priority,
          }
    );
    setEditing(item);
  };

  const save = async () => {
    setSaving(true);
    try {
      const next = current
        ? await qaService.updateOption(workspaceSlug, current.id, form)
        : await qaService.createOption(workspaceSlug, tracker, kind, form);
      await mutate(next, { revalidate: false });
      setEditing(undefined);
    } catch (error) {
      const data = (error ?? {}) as Record<string, string[] | string>;
      const fieldErrors: Record<string, string> = {};
      for (const key of ["name", "color"]) if (Array.isArray(data[key])) fieldErrors[key] = (data[key] as string[])[0];
      setErrors(fieldErrors);
      if (!Object.keys(fieldErrors).length) qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  const reorder = async (from: number, to: number) => {
    const next = move(options, from, to);
    await mutate(next, { revalidate: false });
    try {
      await mutate(
        await qaService.orderOptions(
          workspaceSlug,
          tracker,
          kind,
          next.map((o) => o.id)
        ),
        { revalidate: false }
      );
    } catch (error) {
      await mutate();
      qaToastError(error);
    }
  };
  const sortable = useSortable((from, to) => void reorder(from, to));

  return (
    <Section
      id={`qa-${kind}`}
      title={text.title}
      description={text.description}
      action={
        <Button variant="secondary" prependIcon={<Plus className="h-3.5 w-3.5" />} onClick={() => open("new")}>
          Add {text.one}
        </Button>
      }
    >
      <ul className="divide-y divide-subtle">
        {options.map((item, index) => (
          <li
            key={item.id}
            onDragOver={sortable.item(index).onDragOver}
            onDrop={sortable.item(index).onDrop}
            className={cn("flex items-center gap-3 py-2", sortable.item(index).className)}
          >
            <DragHandle {...sortable.handle(index, options.length)} />
            <span
              className="flex min-w-0 flex-1 items-center gap-2"
              title={item.usage ? `Used ${item.usage} times` : undefined}
            >
              <span className="h-2.5 w-2.5 flex-shrink-0 rounded-full" style={{ backgroundColor: item.color }} />
              <span className="truncate text-13 font-medium text-primary">{item.name}</span>
            </span>
            {kind === "severity" && item.needs_evidence && (
              <span className="rounded bg-layer-1 px-2 py-0.5 text-11 font-semibold text-secondary">
                Needs evidence
              </span>
            )}
            {kind === "priority" && (
              <span
                className="rounded bg-layer-1 px-2 py-0.5 text-11 font-semibold text-secondary"
                title="Work item priority"
              >
                {ISSUE_PRIORITIES.find((p) => p.value === item.issue_priority)?.label}
              </span>
            )}
            <span className="flex">
              <IconButton label={`Edit ${item.name}`} onClick={() => open(item)}>
                <Pencil className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton label={`Delete ${item.name}`} danger onClick={() => setDeleting(item)}>
                <Trash2 className="h-3.5 w-3.5" />
              </IconButton>
            </span>
          </li>
        ))}
      </ul>

      <FormModal
        isOpen={!!editing}
        title={current ? `Edit ${current.name}` : `Add a ${text.one}`}
        submitLabel={current ? "Save" : "Add"}
        isSubmitting={saving}
        onClose={() => setEditing(undefined)}
        onSubmit={() => void save()}
      >
        <div>
          <label className={labelClass} htmlFor={`qa-opt-${kind}-name`}>
            Name
          </label>
          <input
            id={`qa-opt-${kind}-name`}
            className={inputClass}
            value={form.name}
            maxLength={64}
            placeholder={text.placeholder}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <FieldError message={errors.name} />
        </div>
        <div>
          <span className={labelClass}>Colour</span>
          <ColorPicker value={form.color} onChange={(color) => setForm({ ...form, color })} />
          <FieldError message={errors.color} />
        </div>
        {kind === "severity" && (
          <div className="flex items-center gap-2 text-13 text-primary">
            <ToggleSwitch
              value={form.needs_evidence}
              onChange={(v) => setForm({ ...form, needs_evidence: v })}
              label="Needs evidence"
            />
            <span>Needs evidence (when evidence is required by severity)</span>
          </div>
        )}
        {kind === "priority" && (
          <div>
            <span className={labelClass}>Work item priority</span>
            <QaSelect
              value={form.issue_priority}
              ariaLabel="Work item priority"
              onChange={(v) => setForm({ ...form, issue_priority: v as TQaIssuePriority })}
              options={ISSUE_PRIORITIES}
            />
          </div>
        )}
        <div className="flex items-center gap-2 rounded-md bg-layer-1 px-3 py-2 text-12 text-secondary">
          Preview
          <span className="inline-flex items-center gap-1.5 text-13 text-primary">
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: form.color }} />
            {form.name || "Name"}
          </span>
        </div>
      </FormModal>

      <DeleteModal
        isOpen={!!deleting}
        name={deleting?.name ?? ""}
        usage={deleting?.usage ?? 0}
        usageText={`${(deleting?.usage ?? 0).toLocaleString()} cases or bugs use ${deleting?.name}. Choose what takes its place.`}
        options={options.filter((o) => o.id !== deleting?.id).map((o) => ({ value: o.key, label: o.name }))}
        onClose={() => setDeleting(undefined)}
        onDelete={async (replaceWith) => {
          if (!deleting) return;
          try {
            await mutate(await qaService.deleteOption(workspaceSlug, deleting.id, replaceWith), { revalidate: false });
            setDeleting(undefined);
          } catch (error) {
            qaToastError(error, "Not deleted");
          }
        }}
      />
    </Section>
  );
}

function ColorPicker(props: { value: string; onChange: (value: string) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {STATUS_COLORS.map((color) => (
        <button
          key={color}
          type="button"
          aria-label={color}
          aria-pressed={props.value.toUpperCase() === color}
          onClick={() => props.onChange(color)}
          className={cn(
            "h-6 w-6 rounded-full",
            props.value.toUpperCase() === color && "ring-2 ring-accent-strong ring-offset-2"
          )}
          style={{ backgroundColor: color }}
        />
      ))}
      <input
        type="color"
        value={/^#[0-9A-Fa-f]{6}$/.test(props.value) ? props.value : "#8A8F98"}
        aria-label="Any colour"
        title="Any colour"
        onChange={(e) => props.onChange(e.target.value.toUpperCase())}
        className="h-7 w-9 cursor-pointer rounded border border-subtle bg-surface-1"
      />
      <input
        className={cn(inputClass, "font-mono w-28")}
        value={props.value}
        maxLength={7}
        aria-label="Colour code"
        onChange={(e) => props.onChange(e.target.value)}
      />
    </div>
  );
}

// ---------- rules ----------

function EnvironmentList(props: { value: string[]; onChange: (value: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const name = draft.trim();
    if (!name) return;
    if (props.value.some((v) => v.toLowerCase() === name.toLowerCase())) {
      qaToastError({ error: `${name} is already in the list.` });
      return;
    }
    props.onChange([...props.value, name]);
    setDraft("");
  };
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        {props.value.map((name) => (
          <span
            key={name}
            className="flex items-center gap-1 rounded-full border border-subtle bg-layer-1 py-0.5 pr-1 pl-2.5 text-12 text-primary"
          >
            {name}
            <button
              type="button"
              aria-label={`Remove ${name}`}
              title={`Remove ${name}`}
              onClick={() => props.onChange(props.value.filter((v) => v !== name))}
              className="grid h-5 w-5 place-items-center rounded-full text-tertiary hover:bg-danger-subtle hover:text-danger-primary"
            >
              ×
            </button>
          </span>
        ))}
        {!props.value.length && <span className="text-12 text-tertiary">None: free text.</span>}
      </div>
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          add();
        }}
      >
        <input
          className={cn(inputClass, "w-48")}
          value={draft}
          maxLength={64}
          placeholder="Add environment"
          aria-label="New environment"
          onChange={(e) => setDraft(e.target.value)}
        />
        <Button variant="secondary" size="sm" type="submit" disabled={!draft.trim()}>
          Add
        </Button>
      </form>
    </div>
  );
}

function Rules(props: SectionProps) {
  const { workspaceSlug, tracker } = props;
  const { data: settings, mutate } = useQaWorkspaceSettings(workspaceSlug, tracker);

  const save = async (data: Partial<TQaWorkspaceSettings>) => {
    if (!settings) return;
    const previous = settings;
    await mutate({ ...settings, ...data }, { revalidate: false });
    try {
      await mutate(await qaService.updateWorkspaceSettings(workspaceSlug, tracker, data), { revalidate: false });
    } catch (error) {
      await mutate(previous, { revalidate: false });
      qaToastError(error);
    }
  };

  if (!settings) return <div className="py-6 text-13 text-tertiary">Loading QA settings…</div>;
  const required = new Set(settings.required_bug_fields);

  return (
    <>
      <Section id="qa-bugs" title="Bug fields" className="xl:col-span-2">
        <Row title="Time tracking">
          <div className="flex items-center gap-3">
            <ToggleSwitch
              value={settings.bug_time_tracking}
              onChange={(value) => void save({ bug_time_tracking: value })}
              size="md"
            />
          </div>
        </Row>
        <Row title="Environments">
          <EnvironmentList value={settings.environments} onChange={(environments) => void save({ environments })} />
        </Row>
        <Row title="Platforms" description="A run is made for each platform chosen">
          <EnvironmentList value={settings.platforms ?? []} onChange={(platforms) => void save({ platforms })} />
        </Row>
        <Row title="Required fields">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {QA_BUG_FIELDS.map((field) => {
              const locked = field.key === "priority";
              return (
                <label key={field.key} className="flex items-center gap-2 text-13 text-primary">
                  <ToggleSwitch
                    value={locked || required.has(field.key)}
                    disabled={locked}
                    onChange={(value) =>
                      void save({
                        required_bug_fields: value
                          ? [...required, field.key]
                          : [...required].filter((k) => k !== field.key),
                      })
                    }
                  />
                  {field.label}
                </label>
              );
            })}
          </div>
        </Row>
      </Section>

      <Section id="qa-evidence" title="Evidence">
        <Row title="Jam recordings">
          <ToggleSwitch
            value={settings.evidence_jam_enabled}
            onChange={(value) => void save({ evidence_jam_enabled: value })}
            size="md"
          />
        </Row>
        <Row title="Images">
          <div className="flex flex-wrap items-center gap-4 text-13">
            <ToggleSwitch
              value={settings.evidence_images_enabled}
              onChange={(value) => void save({ evidence_images_enabled: value })}
              size="md"
            />
            <label className="flex items-center gap-2 text-secondary">
              Up to
              <input
                type="number"
                min={1}
                max={25}
                className={cn(inputClass, "w-16 py-1")}
                defaultValue={settings.evidence_image_max_mb}
                onBlur={(e) => void save({ evidence_image_max_mb: Number(e.target.value) || 10 })}
              />
              MB each,
              <input
                type="number"
                min={1}
                max={20}
                className={cn(inputClass, "w-16 py-1")}
                defaultValue={settings.evidence_images_per_case}
                onBlur={(e) => void save({ evidence_images_per_case: Number(e.target.value) || 10 })}
              />
              per case
            </label>
          </div>
        </Row>
        <Row title="Require evidence">
          <QaSelect
            variant="inline"
            ariaLabel="Require evidence on bugs"
            value={settings.evidence_required}
            onChange={(value) => void save({ evidence_required: value as TQaWorkspaceSettings["evidence_required"] })}
            options={[
              { value: "never", label: "Never" },
              { value: "critical_major", label: "By severity (Needs evidence)" },
              { value: "every", label: "Every bug" },
            ]}
          />
        </Row>
        <Row title="Copy evidence to the bug">
          <ToggleSwitch
            value={settings.evidence_carry_to_bug}
            onChange={(value) => void save({ evidence_carry_to_bug: value })}
            size="md"
          />
        </Row>
      </Section>
    </>
  );
}

// ---------- trackers ----------

const EMPTY_TRACKER: TQaTrackerFormData = {
  name: "",
  prefix: "",
  description: "",
  color: STATUS_COLORS[0],
  has_test_cases: false,
  team_ids: [],
  is_helpdesk: false,
  sla: {},
};

const SLA_PRIORITIES = ["urgent", "high", "medium", "low"];

/** Minutes to the first reply and to solving, per priority (an empty time means none). */
function SlaTable(props: {
  sla: NonNullable<TQaTrackerFormData["sla"]>;
  onChange: (sla: NonNullable<TQaTrackerFormData["sla"]>) => void;
}) {
  const { sla, onChange } = props;
  const keys = [...SLA_PRIORITIES, ...Object.keys(sla).filter((k) => !SLA_PRIORITIES.includes(k))];
  const setTime = (key: string, name: "first_response" | "resolve", raw: string) => {
    const minutes = raw === "" ? undefined : Math.max(1, Math.round(Number(raw)));
    onChange({ ...sla, [key]: { ...sla[key], [name]: minutes } });
  };
  return (
    <table className="w-full text-13">
      <thead>
        <tr className="text-left text-11 text-tertiary">
          <th className="pb-1 font-medium">SLA</th>
          <th className="pb-1 font-medium">First reply (min)</th>
          <th className="pb-1 font-medium">Solve (min)</th>
        </tr>
      </thead>
      <tbody>
        {keys.map((key) => (
          <tr key={key}>
            <td className="py-1 pr-2 text-secondary capitalize">{key}</td>
            {(["first_response", "resolve"] as const).map((name) => (
              <td key={name} className="py-1 pr-2">
                <input
                  type="number"
                  min={1}
                  className={cn(inputClass, "h-7")}
                  aria-label={`${key} ${name === "first_response" ? "first reply" : "solve"}`}
                  value={sla[key]?.[name] ?? ""}
                  onChange={(e) => setTime(key, name, e.target.value)}
                />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** A tracker's own fields: name, prefix, what it tracks, colour, teamspaces and whether it has test cases. */
function TrackerFields(props: {
  workspaceSlug: string;
  form: TQaTrackerFormData;
  setForm: (form: TQaTrackerFormData) => void;
  errors: Record<string, string>;
}) {
  const { workspaceSlug, form, setForm, errors } = props;
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_120px]">
        <div>
          <label className={labelClass} htmlFor="qa-tracker-name">
            Name
          </label>
          <input
            id="qa-tracker-name"
            className={inputClass}
            value={form.name}
            maxLength={64}
            placeholder="Customer feedback"
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <FieldError message={errors.name} />
        </div>
        <div>
          <label className={labelClass} htmlFor="qa-tracker-prefix">
            Issue prefix
          </label>
          <input
            id="qa-tracker-prefix"
            className={cn(inputClass, "font-mono uppercase")}
            value={form.prefix}
            maxLength={8}
            placeholder="CF"
            onChange={(e) => setForm({ ...form, prefix: e.target.value.toUpperCase() })}
          />
          <FieldError message={errors.prefix} />
        </div>
      </div>
      <div>
        <label className={labelClass} htmlFor="qa-tracker-description">
          What it tracks
        </label>
        <input
          id="qa-tracker-description"
          className={inputClass}
          value={form.description}
          maxLength={255}
          placeholder="Issues customers report through support"
          onChange={(e) => setForm({ ...form, description: e.target.value })}
        />
      </div>
      <div>
        <span className={labelClass}>Colour</span>
        <ColorPicker value={form.color} onChange={(color) => setForm({ ...form, color })} />
        <FieldError message={errors.color} />
      </div>
      <div>
        <span className={labelClass}>Teamspaces</span>
        <ProjectTeamspacePicker
          placeholder="None"
          workspaceSlug={workspaceSlug}
          value={form.team_ids}
          onChange={(team_ids) => setForm({ ...form, team_ids })}
        />
        <p className="mt-1 text-11 text-tertiary">On in every project where one is enabled.</p>
      </div>
      <div className="flex items-center gap-2 text-13 text-primary">
        <ToggleSwitch
          value={form.has_test_cases}
          onChange={(v) => setForm({ ...form, has_test_cases: v })}
          label="Has test cases and test runs"
        />
        <span>Has test cases and test runs</span>
      </div>
      <div className="flex items-center gap-2 text-13 text-primary">
        <ToggleSwitch
          value={!!form.is_helpdesk}
          onChange={(v) => setForm({ ...form, is_helpdesk: v })}
          label="Help desk"
        />
        <span>Help desk</span>
      </div>
      {form.is_helpdesk && <SlaTable sla={form.sla ?? {}} onChange={(sla) => setForm({ ...form, sla })} />}
      <FieldError message={errors.sla} />
    </>
  );
}

const trackerErrors = (error: unknown) => {
  const data = (error ?? {}) as Record<string, string[] | string>;
  const fieldErrors: Record<string, string> = {};
  for (const key of ["name", "prefix", "color", "team_ids", "sla"])
    if (Array.isArray(data[key])) fieldErrors[key] = (data[key] as string[])[0];
  return fieldErrors;
};

const formOf = (item: TQaTracker): TQaTrackerFormData => ({
  name: item.name,
  prefix: item.prefix,
  description: item.description,
  color: item.color,
  has_test_cases: item.has_test_cases,
  team_ids: item.team_ids ?? [],
  is_helpdesk: !!item.is_helpdesk,
  sla: item.sla ?? {},
});

export const useQaTrackers = (workspaceSlug: string) =>
  useSWR(`QA_TRACKERS_${workspaceSlug}`, () => qaService.listTrackers(workspaceSlug), { revalidateOnFocus: false });

const trackerPath = (workspaceSlug: string, trackerId: string) => `/${workspaceSlug}/settings/qa/${trackerId}`;

/**
 * Workspace settings → Issue tracker (admins): the workspace's trackers. Each opens its own page with its settings
 * and lists.
 */
export const QaWorkspaceSettingsForm = observer(function QaWorkspaceSettingsForm(props: Props) {
  const { workspaceSlug } = props;
  const { data: trackers, mutate: mutateTrackers } = useQaTrackers(workspaceSlug);
  const mutate = (data?: TQaTracker[]) => mutateTrackers(data, { revalidate: false });
  const list = trackers ?? [];
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState<TQaTrackerFormData>(EMPTY_TRACKER);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState<TQaTracker>();
  const { getTeam } = useGlobalTeams(workspaceSlug);
  const teamNames = (ids: string[]) =>
    ids
      .map((id) => getTeam(id)?.name)
      .filter(Boolean)
      .join(", ");

  const add = async () => {
    setSaving(true);
    try {
      await mutate(await qaService.createTracker(workspaceSlug, form));
      setAdding(false);
    } catch (error) {
      const fieldErrors = trackerErrors(error);
      setErrors(fieldErrors);
      if (!Object.keys(fieldErrors).length) qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  const reorder = async (from: number, to: number) => {
    const next = move(list, from, to);
    try {
      await mutate(
        await qaService.orderTrackers(
          workspaceSlug,
          next.map((t) => t.id)
        )
      );
    } catch (error) {
      qaToastError(error);
    }
  };
  const sortable = useSortable((from, to) => void reorder(from, to));

  return (
    <Section
      id="qa-trackers"
      title="Trackers"
      action={
        <Button
          variant="secondary"
          prependIcon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => {
            setErrors({});
            setForm(EMPTY_TRACKER);
            setAdding(true);
          }}
        >
          Add tracker
        </Button>
      }
    >
      {!trackers && <p className="py-4 text-13 text-tertiary">Loading…</p>}
      <ul className="divide-y divide-subtle">
        {list.map((item, index) => (
          <li
            key={item.id}
            onDragOver={sortable.item(index).onDragOver}
            onDrop={sortable.item(index).onDrop}
            className={cn("group flex items-center gap-3 py-2", sortable.item(index).className)}
          >
            <DragHandle {...sortable.handle(index, list.length)} />
            <Link
              href={trackerPath(workspaceSlug, item.id)}
              className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-1 py-1.5 hover:bg-layer-transparent-hover"
            >
              <span className="h-2.5 w-2.5 flex-shrink-0 rounded-full" style={{ backgroundColor: item.color }} />
              <span className="min-w-0 flex-1 truncate text-13 font-medium text-primary">{item.name}</span>
              {(item.team_ids ?? []).length > 0 && (
                <span className="flex max-w-[40%] items-center gap-1 truncate rounded bg-layer-1 px-2 py-0.5 text-11 text-secondary">
                  <Users className="h-3 w-3 flex-shrink-0" />
                  <span className="truncate">{teamNames(item.team_ids)}</span>
                </span>
              )}
              {item.has_test_cases && (
                <span className="rounded bg-layer-1 px-2 py-0.5 text-11 font-semibold text-secondary">Test cases</span>
              )}
              <span className="font-mono rounded bg-layer-1 px-2 py-0.5 text-11 text-secondary">{item.prefix}-1</span>
              <span className="w-16 text-right text-12 text-tertiary">{item.issue_count ?? 0} issues</span>
              <ChevronRight className="h-4 w-4 text-tertiary" />
            </Link>
            <IconButton
              label={list.length === 1 ? "Keep at least one tracker" : `Delete ${item.name}`}
              disabled={list.length === 1}
              danger
              onClick={() => setDeleting(item)}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </IconButton>
          </li>
        ))}
      </ul>

      <FormModal
        isOpen={adding}
        title="Add a tracker"
        submitLabel="Add"
        isSubmitting={saving}
        onClose={() => setAdding(false)}
        onSubmit={() => void add()}
      >
        <TrackerFields workspaceSlug={workspaceSlug} form={form} setForm={setForm} errors={errors} />
      </FormModal>

      <ModalCore
        isOpen={!!deleting}
        handleClose={() => setDeleting(undefined)}
        position={EModalPosition.CENTER}
        width={EModalWidth.LG}
      >
        <div className="flex flex-col gap-3 p-5">
          <h3 className="text-16 font-semibold text-primary">Delete {deleting?.name}?</h3>
          <p className="text-13 text-secondary">
            {deleting?.issue_count || deleting?.service_count
              ? "It still holds issues or test cases. Delete them first."
              : "Its settings and lists are removed. This cannot be undone."}
          </p>
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
          <Button variant="secondary" onClick={() => setDeleting(undefined)}>
            Cancel
          </Button>
          <Button
            variant="error-fill"
            disabled={!!(deleting?.issue_count || deleting?.service_count)}
            onClick={async () => {
              if (!deleting) return;
              try {
                await mutate(await qaService.deleteTracker(workspaceSlug, deleting.id));
                setDeleting(undefined);
              } catch (error) {
                qaToastError(error, "Not deleted");
              }
            }}
          >
            Delete
          </Button>
        </div>
      </ModalCore>
    </Section>
  );
});

/** A tracker's own fields, edited in place at the top of its page. */
function TrackerGeneral(props: Props & { tracker: TQaTracker; mutate: (data?: TQaTracker[]) => Promise<unknown> }) {
  const { workspaceSlug, tracker, mutate } = props;
  const [form, setForm] = useState<TQaTrackerFormData>(formOf(tracker));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  useEffect(() => setForm(formOf(tracker)), [tracker]);
  const changed = JSON.stringify(form) !== JSON.stringify(formOf(tracker));

  const save = async () => {
    setSaving(true);
    try {
      await mutate(await qaService.updateTracker(workspaceSlug, tracker.id, form));
      setErrors({});
      qaToastSuccess("Saved");
    } catch (error) {
      const fieldErrors = trackerErrors(error);
      setErrors(fieldErrors);
      if (!Object.keys(fieldErrors).length) qaToastError(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Section
      id="qa-general"
      title="General"
      action={
        <div className="flex gap-2">
          {changed && (
            <Button variant="secondary" onClick={() => setForm(formOf(tracker))}>
              Cancel
            </Button>
          )}
          <Button variant="primary" disabled={!changed} loading={saving} onClick={() => void save()}>
            Save
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4 py-4">
        <TrackerFields workspaceSlug={workspaceSlug} form={form} setForm={setForm} errors={errors} />
      </div>
    </Section>
  );
}

const PERMISSION_TABS: { key: TQaTab; label: string; testCases?: boolean }[] = [
  { key: "overview", label: "Overview", testCases: true },
  { key: "cases", label: "Test cases", testCases: true },
  { key: "runs", label: "Test runs", testCases: true },
  { key: "issues", label: "Issues" },
  { key: "report", label: "Report" },
  { key: "intake", label: "Intake" },
];

/** Per tab, the teamspaces that may view it and those that may edit it. None chosen: every project member. */
function TrackerPermissions(props: Props & { tracker: TQaTracker; mutate: (data?: TQaTracker[]) => Promise<unknown> }) {
  const { workspaceSlug, tracker, mutate } = props;
  const tabs = PERMISSION_TABS.filter((t) => !t.testCases || tracker.has_test_cases);
  const rules = tracker.permissions ?? {};

  const save = async (tab: TQaTab, right: "view" | "edit", ids: string[]) => {
    const current = rules[tab] ?? { view: [], edit: [] };
    const next = { ...rules, [tab]: { ...current, [right]: ids } };
    try {
      await mutate(await qaService.updateTracker(workspaceSlug, tracker.id, { permissions: next }));
    } catch (error) {
      qaToastError(error);
    }
  };

  return (
    <Section id="qa-permissions" title="Permissions" description="Empty means every project member. Admins always can.">
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)] items-center gap-x-4 border-b border-subtle py-2 text-12 font-medium text-tertiary">
        <span>Tab</span>
        <span>Can view</span>
        <span>Can edit</span>
      </div>
      <ul className="divide-y divide-subtle">
        {tabs.map((tab) => (
          <li
            key={tab.key}
            className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)] items-center gap-x-4 py-2.5"
          >
            <span className="text-13 font-medium text-primary">{tab.label}</span>
            <ProjectTeamspacePicker
              workspaceSlug={workspaceSlug}
              value={rules[tab.key]?.view ?? []}
              onChange={(ids) => void save(tab.key, "view", ids)}
              placeholder="Everyone"
            />
            <ProjectTeamspacePicker
              workspaceSlug={workspaceSlug}
              value={rules[tab.key]?.edit ?? []}
              onChange={(ids) => void save(tab.key, "edit", ids)}
              placeholder="Everyone who can view"
            />
          </li>
        ))}
      </ul>
    </Section>
  );
}

/**
 * Workspace settings → Issue tracker → one tracker: its own fields, then its result values (when it has test
 * cases), statuses, severities, priorities, labels, bug fields and evidence rules.
 */
export const QaTrackerSettings = observer(function QaTrackerSettings(props: Props & { trackerId: string }) {
  const { workspaceSlug, trackerId } = props;
  const { data: trackers, mutate } = useQaTrackers(workspaceSlug);
  const tracker = trackers?.find((t) => t.id === trackerId);
  if (!trackers) return <p className="text-13 text-tertiary">Loading…</p>;
  if (!tracker)
    return (
      <p className="text-13 text-tertiary">
        This tracker is gone.{" "}
        <Link href={`/${workspaceSlug}/settings/qa`} className="text-accent-primary hover:underline">
          Back to trackers
        </Link>
      </p>
    );
  const sections = [
    { id: "qa-general", label: "General" },
    { id: "qa-permissions", label: "Permissions" },
    ...SECTIONS.filter((x) => x.id !== "qa-results" || tracker.has_test_cases),
  ];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[160px_minmax(0,1fr)]">
      <nav className="hidden lg:block" aria-label="On this page">
        <ul className="sticky top-4 flex flex-col gap-0.5 text-13">
          {sections.map((section) => (
            <li key={section.id}>
              <a
                href={`#${section.id}`}
                className="block rounded px-2 py-1.5 text-secondary hover:bg-layer-transparent-hover hover:text-primary"
              >
                {section.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <div key={tracker.id} className="grid min-w-0 grid-flow-dense grid-cols-1 items-start gap-6 xl:grid-cols-2">
        <TrackerGeneral
          workspaceSlug={workspaceSlug}
          tracker={tracker}
          mutate={(data) => mutate(data, { revalidate: false })}
        />
        <TrackerPermissions
          workspaceSlug={workspaceSlug}
          tracker={tracker}
          mutate={(data) => mutate(data, { revalidate: false })}
        />
        {tracker.has_test_cases && (
          <div className="xl:col-span-2">
            <ResultValues workspaceSlug={workspaceSlug} tracker={tracker.id} />
          </div>
        )}
        <div className="xl:col-span-2">
          <DefectStatuses workspaceSlug={workspaceSlug} tracker={tracker.id} />
        </div>
        <div className="xl:col-span-2">
          <StatusWorkflow workspaceSlug={workspaceSlug} tracker={tracker.id} />
        </div>
        <OptionList workspaceSlug={workspaceSlug} tracker={tracker.id} kind="severity" />
        <OptionList workspaceSlug={workspaceSlug} tracker={tracker.id} kind="priority" />
        <OptionList workspaceSlug={workspaceSlug} tracker={tracker.id} kind="label" />
        <Rules workspaceSlug={workspaceSlug} tracker={tracker.id} />
      </div>
    </div>
  );
});
