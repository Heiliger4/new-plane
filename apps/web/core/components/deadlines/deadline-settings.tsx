import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { CalendarClock, X } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Loader, ToggleSwitch } from "@plane/ui";
// services
import type { TDayOff, TDeadlineSetting } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { refreshApprovals } from "./use-approvals";

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";

// the working days a step or a rework may get (the server's limits)
const MIN_DAYS = 1;
const MAX_DAYS = 30;

/** A number of working days, typed in: saved on leaving the field or Enter, kept within the limits. */
function DaysField(props: {
  label: string;
  hint?: string;
  value: number;
  onChange: (value: number) => Promise<boolean>;
}) {
  const { label, hint, value, onChange } = props;
  const [text, setText] = useState(String(value));
  // a value saved elsewhere (or put back after an error) shows here
  useEffect(() => setText(String(value)), [value]);

  const commit = () => {
    const days = Math.round(Number(text));
    if (!text.trim() || !Number.isFinite(days)) {
      setText(String(value));
      return;
    }
    const kept = Math.min(MAX_DAYS, Math.max(MIN_DAYS, days));
    setText(String(kept));
    // not saved: back to the saved value
    if (kept !== value) void onChange(kept).then((saved) => !saved && setText(String(value)));
  };

  return (
    <label className="flex flex-col gap-2 border-t border-subtle px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
      <span>
        <span className="block text-13 font-medium text-primary">{label}</span>
        {hint && <span className="block text-11 text-tertiary">{hint}</span>}
      </span>
      <span className="flex items-center gap-2">
        <input
          type="number"
          inputMode="numeric"
          min={MIN_DAYS}
          max={MAX_DAYS}
          step={1}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onBlur={commit}
          onKeyDown={(event) => {
            if (event.key === "Enter") event.currentTarget.blur();
          }}
          className="w-16 rounded-md border border-subtle bg-surface-1 px-2 py-1 text-right text-13 text-primary tabular-nums"
        />
        <span className="text-13 text-secondary">working {Number(text) === 1 ? "day" : "days"}</span>
      </span>
    </label>
  );
}

/** The time a due date without its own due time is due at: saved on leaving the field. */
function DueTimeField(props: { value: string; onChange: (value: string) => Promise<boolean> }) {
  const { value, onChange } = props;
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);

  const commit = () => {
    if (!text || text === value) {
      setText(value);
      return;
    }
    void (async () => {
      if (!(await onChange(text))) setText(value);
    })();
  };

  return (
    <label className="flex flex-col gap-2 border-t border-subtle px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
      <span className="text-13 font-medium text-primary">Default due time</span>
      <input
        type="time"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === "Enter") event.currentTarget.blur();
        }}
        className="rounded-md border border-subtle bg-surface-1 px-2 py-1 text-13 text-primary tabular-nums"
      />
    </label>
  );
}

const shortDate = (day: string) =>
  new Date(`${day}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

const dayOffLabel = (dayOff: TDayOff) =>
  dayOff.to === dayOff.from ? shortDate(dayOff.from) : `${shortDate(dayOff.from)} – ${shortDate(dayOff.to)}`;

/** Days off the working days skip: single days or ranges, added with a from (and an optional to) date. */
function DaysOffField(props: { value: TDayOff[]; onChange: (value: TDayOff[]) => Promise<boolean> }) {
  const { value, onChange } = props;
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");

  const add = () => {
    if (!from) return;
    const last = to && to > from ? to : from;
    void (async () => {
      if (!(await onChange([...value, { from, to: last }]))) return;
      setFrom("");
      setTo("");
    })();
  };

  const inputClass = "rounded-md border border-subtle bg-surface-1 px-2 py-1 text-13 text-primary";

  return (
    <div className="flex flex-col gap-2 border-t border-subtle px-4 py-3 sm:px-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <span className="text-13 font-medium text-primary">Days off</span>
        <span className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            aria-label="From"
            value={from}
            onChange={(event) => setFrom(event.target.value)}
            className={inputClass}
          />
          <span className="text-13 text-tertiary">to</span>
          <input
            type="date"
            aria-label="To"
            min={from || undefined}
            value={to}
            onChange={(event) => setTo(event.target.value)}
            className={inputClass}
          />
          <button
            type="button"
            disabled={!from}
            onClick={add}
            className="rounded-md border border-subtle px-2.5 py-1 text-13 font-medium text-primary hover:bg-layer-1-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            Add
          </button>
        </span>
      </div>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {value.map((dayOff) => (
            <li
              key={`${dayOff.from}-${dayOff.to}`}
              className="flex items-center gap-1 rounded-md border border-subtle bg-layer-2 py-0.5 pr-1 pl-2 text-12 text-secondary"
            >
              {dayOffLabel(dayOff)}
              <button
                type="button"
                aria-label={`Remove ${dayOffLabel(dayOff)}`}
                onClick={() => void onChange(value.filter((other) => other !== dayOff))}
                className="rounded-sm p-0.5 text-tertiary hover:bg-layer-1-hover hover:text-primary"
              >
                <X className="size-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Settings, Notifications: deadline approvals (always on) and the time each step gets before it escalates. */
export const DeadlineApprovalsSettings = observer(function DeadlineApprovalsSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, mutate } = useSWR(`DEADLINE_SETTING_${workspaceSlug}`, () => deadlineService.getSetting(workspaceSlug));

  const save = async (update: Partial<TDeadlineSetting>, done: string) => {
    try {
      const next = await deadlineService.updateSetting(workspaceSlug, update);
      await mutate(next, { revalidate: false });
      await refreshApprovals(workspaceSlug);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: done });
      return true;
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
      return false;
    }
  };

  return (
    <section className="rounded-xl border border-subtle bg-layer-1" aria-labelledby="deadline-approvals">
      <div className="p-4 sm:p-5">
        <h3 id="deadline-approvals" className="flex items-center gap-2 text-14 font-medium text-primary">
          <CalendarClock className="size-4" /> Deadline approvals
        </h3>
      </div>
      {data ? (
        <>
          <DaysField
            label="Time per step"
            hint="Working days each person has to act before it escalates"
            value={data.step_days}
            onChange={(value) => save({ step_days: value }, "Time per step saved.")}
          />
          <DaysField
            label="Suggested rework time"
            value={data.rework_days}
            onChange={(value) => save({ rework_days: value }, "Rework time saved.")}
          />
          <DueTimeField
            value={data.default_due_time ?? "18:00"}
            onChange={(value) => save({ default_due_time: value }, "Default due time saved.")}
          />
          <DaysOffField
            value={data.days_off ?? []}
            onChange={(value) => save({ days_off: value }, "Days off saved.")}
          />
          <div className="flex items-center justify-between gap-2 border-t border-subtle px-4 py-3 sm:px-5">
            <span className="text-13 font-medium text-primary">Others can send back</span>
            <ToggleSwitch
              value={data.others_can_send_back}
              onChange={() =>
                void save({ others_can_send_back: !data.others_can_send_back }, "Send back setting saved.")
              }
            />
          </div>
        </>
      ) : (
        <Loader className="border-t border-subtle px-4 py-3 sm:px-5">
          <Loader.Item height="28px" width="100%" />
        </Loader>
      )}
    </section>
  );
});
