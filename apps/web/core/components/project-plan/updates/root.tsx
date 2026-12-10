import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { ArrowLeft, Printer, Square } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { TPlanHealth, TPlanStatusUpdate, TPlanUpdateRow } from "@plane/types";
import { Loader, TextArea } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
// local imports
import {
  HEALTH_KEYS,
  HEALTH_META,
  HealthChip,
  STATUS_META,
  StatusChip,
  getPlanErrorMessage,
  planService,
  shortDate,
  useMemberName,
} from "../helpers";
import { buildStatusReport, printStatusReport, waitingNote } from "./print-report";

type Props = { workspaceSlug: string; projectId: string };

const isoWeek = (value: string) => {
  const date = new Date(`${value}T00:00:00Z`);
  const day = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil(((date.getTime() - yearStart.getTime()) / 86_400_000 + 1) / 7);
};

function Delta(props: { value: number; unit?: string; goodWhenUp?: boolean }) {
  const { value, unit = "", goodWhenUp = true } = props;
  if (!value) return null;
  const good = value > 0 === goodWhenUp;
  return (
    <span className={cn("text-11", good ? "text-success-primary" : "text-danger-primary")}>
      {value > 0 ? "+" : "−"}
      {Math.abs(value)}
      {unit}
    </span>
  );
}

function Tile(props: { label: string; value: string | number; children?: React.ReactNode }) {
  return (
    <div className="rounded-md border border-subtle px-4 py-3">
      <div className="text-12 text-tertiary">{props.label}</div>
      <div className="flex items-baseline gap-2">
        <span className="text-20 font-semibold text-primary">{props.value}</span>
        {props.children}
      </div>
    </div>
  );
}

function ChangeList(props: { title: string; items: string[] }) {
  if (!props.items.length) return null;
  return (
    <div>
      <div className="text-12 font-medium text-secondary">
        {props.title} ({props.items.length})
      </div>
      <ul className="mt-1 space-y-0.5 text-12 text-tertiary">
        {props.items.map((item) => (
          <li key={item}>· {item}</li>
        ))}
      </ul>
    </div>
  );
}

/** A swoosh-style check: a short stroke, then a long one that tapers to a point. */
function SwooshCheck(props: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" role="img" aria-label="Done" className={props.className}>
      <path
        fill="currentColor"
        d="M1.8 13.2c.9-1.2 2.4-.9 3.6.2l3.6 3.3C13.6 11.4 18 6.9 23.2 3.6c.3-.2.6.2.4.4-4.6 4.4-8.9 9.6-12.6 15.2-.8 1.2-2.3 1.4-3.3.5l-5.4-5c-.7-.6-.9-1-.5-1.5z"
      />
    </svg>
  );
}

type TLive = TPlanStatusUpdate["live"];

function PhaseRows(props: { name: string; rows: TPlanUpdateRow[]; live: TLive; href: (id: string) => string }) {
  const { live } = props;
  // done now: in the snapshot, or finished since it was published
  // each row shows where the deliverable stands now; the published value is noted when it has moved since
  const now = (row: TPlanUpdateRow) => live[row.deliverable_id] ?? { status: row.status, progress: row.progress };
  const isDone = (row: TPlanUpdateRow) => now(row).status === "completed";
  const moved = (row: TPlanUpdateRow) => now(row).status !== row.status || now(row).progress !== row.progress;
  const done = props.rows.filter(isDone).length;
  const allDone = done === props.rows.length;
  const [open, setOpen] = useState(!allDone);
  const [showDone, setShowDone] = useState(false);
  const visible = showDone ? props.rows : props.rows.filter((row) => !isDone(row) || moved(row));
  const hidden = props.rows.length - visible.length;
  return (
    <div className="rounded-md border border-subtle">
      <button
        type="button"
        className="flex w-full items-center justify-between px-3 py-2 text-left text-13"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
      >
        <span className="font-medium text-primary">{props.name}</span>
        <span className="text-12 text-tertiary">
          {done} of {props.rows.length} ✓{!open && " · show"}
        </span>
      </button>
      {open && (
        <table className="w-full border-t border-subtle text-12">
          <tbody>
            {visible.map((row) => (
              <tr key={row.deliverable_id} className="border-b border-subtle last:border-b-0">
                <td className="w-10 py-2 pr-1 pl-3 align-middle">
                  {isDone(row) ? (
                    <SwooshCheck className="h-[22px] w-[22px] text-success-primary" />
                  ) : (
                    <Square aria-label="Not done" className="h-[20px] w-[20px] text-tertiary" strokeWidth={1.75} />
                  )}
                </td>
                <td className="py-1.5 text-primary">
                  <Link href={props.href(row.deliverable_id)} className="hover:underline">
                    {row.deliverable}
                  </Link>
                  {moved(row) && (
                    <span className="ml-2 text-11 text-tertiary">
                      was {STATUS_META[row.status].label.toLowerCase()} · {row.progress}%
                    </span>
                  )}
                </td>
                <td className="w-24 py-1.5">
                  <StatusChip status={now(row).status} />
                </td>
                <td className="w-10 py-1.5 text-right text-secondary tabular-nums">{now(row).progress}</td>
                <td className={cn("w-28 px-3 py-1.5 text-secondary", { "text-danger-primary": row.overdue_days > 0 })}>
                  {row.due_date ? shortDate(row.due_date) : "No date"}
                  {row.overdue_days > 0 && " · late"}
                </td>
                <td className="w-56 py-1.5 pr-3 text-tertiary">
                  <span className="line-clamp-1">
                    {row.pending_reason ? waitingNote(row.pending_reason) : row.latest_remark}
                  </span>
                </td>
              </tr>
            ))}
            {hidden > 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-1.5">
                  <button
                    type="button"
                    className="text-12 text-tertiary hover:text-primary"
                    onClick={() => setShowDone(true)}
                  >
                    + {hidden} completed rows
                  </button>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </div>
  );
}

export const PlanUpdatesRoot = observer(function PlanUpdatesRoot(props: Props) {
  const { workspaceSlug, projectId } = props;
  const memberName = useMemberName();
  const { getProjectById } = useProject();
  const project = getProjectById(projectId);
  const [selected, setSelected] = useState<string | null>(null);
  const [risks, setRisks] = useState("");
  const [publishing, setPublishing] = useState(false);

  const { data: list, mutate: mutateList } = useSWR(`PLAN_UPDATES_${projectId}`, () =>
    planService.listUpdates(workspaceSlug, projectId)
  );
  const {
    data: update,
    mutate,
    error,
  } = useSWR<TPlanStatusUpdate>(
    `PLAN_UPDATE_${projectId}_${selected ?? "current"}`,
    () =>
      selected
        ? planService.getUpdate(workspaceSlug, projectId, selected)
        : planService.currentUpdate(workspaceSlug, projectId),
    // a draft follows the work as it moves; a published update never changes
    { refreshInterval: selected ? 0 : 30000 }
  );

  useEffect(() => setRisks(update?.risks ?? ""), [update?.id, update?.risks]);

  const phases = useMemo(() => {
    const groups: { name: string; order: number; rows: TPlanUpdateRow[] }[] = [];
    for (const row of update?.data.rows ?? []) {
      let group = groups.find((item) => item.name === row.phase_name);
      if (!group) groups.push((group = { name: row.phase_name, order: row.phase_order, rows: [] }));
      group.rows.push(row);
    }
    // a new local array: sorting it in place is fine (toSorted is past the TypeScript target)
    // oxlint-disable-next-line unicorn/no-array-sort
    return groups.sort((a, b) => a.order - b.order);
  }, [update]);

  if (error) return <div className="p-page-x py-6 text-13 text-danger-primary">{getPlanErrorMessage(error)}</div>;
  if (!update)
    return (
      <Loader className="space-y-3 px-page-x py-6">
        <Loader.Item height="80px" />
        <Loader.Item height="300px" />
      </Loader>
    );

  const { summary, previous, changes } = update.data;
  const isDraft = update.status === "draft";
  const canEdit = update.can_edit;
  const health = (update.health || update.suggested_health) as TPlanHealth;

  const save = async (body: { health?: TPlanHealth; risks?: string }) => {
    try {
      await mutate(await planService.updateDraft(workspaceSlug, projectId, update.id, body), false);
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(err) });
    }
  };

  const publish = async () => {
    setPublishing(true);
    try {
      await mutate(await planService.publishUpdate(workspaceSlug, projectId, update.id, { health, risks }), false);
      await mutateList();
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Published", message: "The status update is published." });
    } catch (err) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: getPlanErrorMessage(err) });
    }
    setPublishing(false);
  };

  return (
    <div className="flex h-full flex-col overflow-y-auto print:overflow-visible">
      <div className="flex flex-col gap-6 px-page-x py-5 lg:flex-row">
        <div className="min-w-0 flex-grow space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <Link
                href={`/${workspaceSlug}/projects/${projectId}/plan`}
                className="flex items-center gap-1 text-12 text-tertiary hover:text-primary print:hidden"
              >
                <ArrowLeft className="h-3 w-3" /> Plan
              </Link>
              <h2 className="text-18 font-semibold text-primary">Status update · Week {isoWeek(update.week_start)}</h2>
              <div className="text-12 text-tertiary">{project?.name}</div>
            </div>
            <div className="flex items-center gap-2 print:hidden">
              <Button
                variant="secondary"
                size="sm"
                prependIcon={<Printer />}
                onClick={() =>
                  printStatusReport(
                    buildStatusReport(update, {
                      projectName: project?.name ?? "",
                      week: isoWeek(update.week_start),
                      publishedBy: memberName(update.published_by),
                    })
                  )
                }
              >
                Export PDF
              </Button>
              {isDraft && canEdit && (
                <Button variant="primary" size="sm" loading={publishing} onClick={() => void publish()}>
                  Publish
                </Button>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isDraft && canEdit ? (
              <div className="flex items-center gap-1" role="radiogroup" aria-label="Health">
                {HEALTH_KEYS.map((key) => (
                  <button
                    key={key}
                    type="button"
                    role="radio"
                    aria-checked={health === key}
                    onClick={() => void save({ health: key })}
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-12",
                      health === key
                        ? cn(HEALTH_META[key].chip, "border-transparent font-medium")
                        : "border-subtle text-tertiary"
                    )}
                  >
                    {HEALTH_META[key].label}
                  </button>
                ))}
              </div>
            ) : (
              <HealthChip health={health} />
            )}
            {update.health && update.health !== update.suggested_health && (
              <span className="text-12 text-tertiary">
                Suggested: {HEALTH_META[update.suggested_health].label}
                {summary.overdue > 0 && ` (${summary.overdue} overdue)`}
              </span>
            )}
            <span className="text-12 text-tertiary">
              {isDraft
                ? "Draft · saved as is on Friday evening"
                : `Published ${shortDate(update.published_at)}${
                    update.auto_published
                      ? " · saved as drafted"
                      : update.published_by
                        ? ` by ${memberName(update.published_by)}`
                        : ""
                  } · totals as published, rows as of now`}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Tile label="Overall" value={`${summary.progress}%`}>
              {previous && <Delta value={summary.progress - previous.progress} unit=" pts" />}
            </Tile>
            <Tile label="Completed" value={`${summary.completed} of ${summary.deliverables}`}>
              {previous && <Delta value={summary.completed - previous.completed} />}
            </Tile>
            <Tile label="Overdue" value={summary.overdue}>
              {previous && <Delta value={summary.overdue - previous.overdue} goodWhenUp={false} />}
            </Tile>
          </div>

          {previous && (
            <div className="space-y-2 rounded-md border border-subtle px-4 py-3">
              <div className="text-12 font-medium text-primary">Since {shortDate(previous.week_start)}</div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <ChangeList title="Completed" items={changes.completed} />
                <ChangeList title="Slipped" items={changes.slipped} />
                <ChangeList title="New" items={changes.added} />
                <ChangeList title="Waiting outside" items={changes.pending} />
              </div>
              {!changes.completed.length && !changes.slipped.length && !changes.added.length && (
                <div className="text-12 text-tertiary">Nothing moved.</div>
              )}
            </div>
          )}

          <div className="space-y-2">
            {phases.map((phase) => (
              <PhaseRows
                key={phase.name}
                name={phase.name}
                rows={phase.rows}
                live={update.live ?? {}}
                href={(id) => `/${workspaceSlug}/projects/${projectId}/plan/deliverables/${id}`}
              />
            ))}
          </div>

          <div className="space-y-1">
            <div className="text-13 font-medium text-primary">Risks and decisions needed</div>
            {isDraft && canEdit ? (
              <TextArea
                value={risks}
                onChange={(event) => setRisks(event.target.value)}
                onBlur={() => risks !== update.risks && void save({ risks })}
                placeholder="What needs a decision, and from whom?"
                className="min-h-24 w-full text-13"
              />
            ) : (
              <p className="text-13 whitespace-pre-line text-secondary">{update.risks || "None."}</p>
            )}
          </div>
        </div>

        <aside className="w-full flex-shrink-0 space-y-1 lg:w-56 print:hidden">
          <div className="pb-1 text-12 font-medium text-primary">Updates</div>
          {(list ?? []).map((item) => {
            const active = item.id === update.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelected(item.status === "draft" ? null : item.id)}
                className={cn("flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-12", {
                  "bg-layer-1": active,
                  "hover:bg-layer-1": !active,
                })}
              >
                <span className="flex items-center gap-1.5 text-secondary">
                  {item.health && <span className={cn("h-1.5 w-1.5 rounded-full", HEALTH_META[item.health].dot)} />}
                  Week {isoWeek(item.week_start)} · {shortDate(item.week_start)}
                  {item.status === "draft" && <span className="text-tertiary">· draft</span>}
                </span>
                <span className="text-tertiary tabular-nums">{item.progress}%</span>
              </button>
            );
          })}
          <p className="pt-2 text-11 text-tertiary">Not published by Friday: the draft is saved as is.</p>
        </aside>
      </div>
    </div>
  );
});
