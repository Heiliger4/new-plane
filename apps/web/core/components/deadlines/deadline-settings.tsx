import { observer } from "mobx-react";
import useSWR from "swr";
import { CalendarClock } from "lucide-react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { Loader, ToggleSwitch } from "@plane/ui";
// services
import type { TDeadlineSetting } from "@/services/deadline.service";
import { deadlineService } from "@/services/deadline.service";
// local
import { formatDateTime } from "./labels";
import { refreshApprovals } from "./use-approvals";

const errorMessage = (error: unknown) =>
  (error as { error?: string } | undefined)?.error ?? "Something went wrong. Try again.";

function NumberChoice(props: {
  label: string;
  hint: string;
  value: number;
  options: number[];
  unit: string;
  onChange: (value: number) => void;
}) {
  const { label, hint, value, options, unit, onChange } = props;
  return (
    <label className="flex flex-col gap-2 border-t border-subtle px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
      <span>
        <span className="block text-13 font-medium text-primary">{label}</span>
        <span className="block text-11 text-tertiary">{hint}</span>
      </span>
      <select
        className="rounded-md border border-subtle bg-surface-1 px-2 py-1 text-13 text-primary"
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      >
        {options.map((option) => (
          <option key={option} value={option}>
            {option} {unit}
            {option === 1 ? "" : "s"}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Settings, Notifications: switch deadline approvals on or off, the grace period and each step's time limit. */
export const DeadlineApprovalsSettings = observer(function DeadlineApprovalsSettings(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const { data, mutate } = useSWR(`DEADLINE_SETTING_${workspaceSlug}`, () => deadlineService.getSetting(workspaceSlug));

  const save = async (update: Partial<TDeadlineSetting>, done: string) => {
    try {
      const next = await deadlineService.updateSetting(workspaceSlug, update);
      await mutate(next, { revalidate: false });
      await refreshApprovals(workspaceSlug);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: done });
    } catch (error) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: errorMessage(error) });
    }
  };

  return (
    <section className="rounded-xl border border-subtle bg-layer-1" aria-labelledby="deadline-approvals">
      <div className="flex items-start justify-between gap-4 p-4 sm:p-5">
        <div>
          <h3 id="deadline-approvals" className="flex items-center gap-2 text-14 font-medium text-primary">
            <CalendarClock className="size-4" /> Deadline approvals
          </h3>
          <p className="mt-1 text-12 text-tertiary">
            When a developer misses a work item&apos;s approved deadline, they justify it and the team lead, the
            director and the CTO approve it in turn. Due date changes by people who don&apos;t approve deadlines wait
            for approval (they still go through). Only deadlines missed after this is switched on count.
          </p>
          {data?.enabled && data.enabled_at && (
            <p className="mt-1 text-11 text-tertiary">On since {formatDateTime(data.enabled_at)}.</p>
          )}
        </div>
        {data ? (
          <ToggleSwitch
            value={data.enabled}
            size="sm"
            label="Deadline approvals"
            onChange={() =>
              void save(
                { enabled: !data.enabled },
                data.enabled ? "Deadline approvals switched off." : "Deadline approvals switched on."
              )
            }
          />
        ) : (
          <Loader>
            <Loader.Item height="20px" width="36px" />
          </Loader>
        )}
      </div>
      {data && (
        <>
          <NumberChoice
            label="Grace period"
            hint="Days after the due date before a work item counts as late"
            value={data.grace_days}
            options={[0, 1, 2, 3, 5, 7]}
            unit="day"
            onChange={(value) => void save({ grace_days: value }, "Grace period saved.")}
          />
          <NumberChoice
            label="Time per step"
            hint="Working days the developer and each approver get before it escalates to the next level"
            value={data.step_days}
            options={[1, 2, 3, 5, 10]}
            unit="working day"
            onChange={(value) => void save({ step_days: value }, "Time per step saved.")}
          />
        </>
      )}
    </section>
  );
});
