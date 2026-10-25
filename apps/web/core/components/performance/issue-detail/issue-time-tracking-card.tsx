import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Pencil, Timer } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IIssueTimeTracking } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { usePerformance } from "@/hooks/store/use-performance";
import { useMember } from "@/hooks/store/use-member";
// local imports
import { formatDuration, getErrorMessage, splitDuration, toSeconds } from "../utils";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  /** refetches when the work item changes state, which may start or stop the timer */
  stateId?: string | null;
};

const useLiveAutomaticSeconds = (tracking: IIssueTimeTracking | null | undefined) => {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!tracking?.is_timer_running) return;
    const interval = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(interval);
  }, [tracking?.is_timer_running]);

  if (!tracking) return 0;
  if (!tracking.is_timer_running || !tracking.auto_start_time) return tracking.automatic_duration_seconds;
  const running = Math.max(0, Math.floor((now - new Date(tracking.auto_start_time).getTime()) / 1000));
  return tracking.automatic_duration_seconds + running;
};

function TimeRow(props: { label: string; value: string; emphasis?: boolean; children?: React.ReactNode }) {
  const { label, value, emphasis, children } = props;
  return (
    <div className="flex items-center justify-between gap-2 py-1">
      <span className="text-body-xs-regular text-tertiary">{label}</span>
      <span
        className={cn(
          "flex items-center gap-1.5 text-body-xs-regular",
          emphasis ? "font-semibold text-primary" : "text-secondary"
        )}
      >
        {children}
        {value}
      </span>
    </div>
  );
}

export const IssueTimeTrackingCard = observer(function IssueTimeTrackingCard(props: Props) {
  const { workspaceSlug, projectId, issueId, stateId } = props;
  // states
  const [isOverrideOpen, setIsOverrideOpen] = useState(false);
  // store hooks
  const { issueTimeTrackingMap, fetchIssueTimeTracking } = usePerformance();
  const { getUserDetails } = useMember();
  // derived values
  const data = issueTimeTrackingMap[issueId];
  const tracking = data?.tracking;
  const automaticSeconds = useLiveAutomaticSeconds(tracking);
  const effectiveSeconds = tracking?.is_manually_overridden ? tracking.manual_duration_seconds : automaticSeconds;
  const overriddenBy = tracking?.manual_set_by ? getUserDetails(tracking.manual_set_by) : undefined;

  useSWR(
    workspaceSlug && projectId && issueId ? `ISSUE_TIME_TRACKING_${issueId}_${stateId ?? ""}` : null,
    () => fetchIssueTimeTracking(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: false }
  );

  if (!data) return null;

  return (
    <div className="mt-4 mb-4 rounded-md border border-subtle p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Timer className="h-3.5 w-3.5 text-secondary" />
          <h6 className="text-body-xs-medium text-primary">Time tracking</h6>
          {tracking?.is_timer_running && (
            <span className="flex items-center gap-1 rounded-sm bg-success-subtle px-1.5 py-0.5 text-caption-sm-medium text-success-primary">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-success-primary" />
              Running
            </span>
          )}
        </div>
        {data.can_override && (
          <button
            type="button"
            className="flex items-center gap-1 text-caption-md-medium text-accent-primary hover:underline"
            onClick={() => setIsOverrideOpen(true)}
          >
            <Pencil className="h-3 w-3" />
            {tracking?.is_manually_overridden ? "Edit override" : "Override"}
          </button>
        )}
      </div>

      <div className="mt-2 divide-y divide-subtle">
        <TimeRow label="Automatic time" value={formatDuration(automaticSeconds)} />
        <TimeRow
          label="Manual time"
          value={tracking?.is_manually_overridden ? formatDuration(tracking.manual_duration_seconds) : "Not set"}
        />
        <TimeRow label="Effective time" value={formatDuration(effectiveSeconds ?? 0)} emphasis>
          {tracking?.is_manually_overridden && (
            <span className="rounded-sm bg-accent-subtle px-1.5 py-0.5 text-caption-sm-medium text-accent-primary">
              Lead override active
            </span>
          )}
        </TimeRow>
        {tracking?.target_duration_seconds ? (
          <TimeRow label="Target" value={formatDuration(tracking.target_duration_seconds)} />
        ) : null}
      </div>

      {tracking?.is_manually_overridden && (tracking.manual_reason || overriddenBy) && (
        <p className="mt-2 text-caption-md-regular text-tertiary">
          {overriddenBy ? `Set by ${overriddenBy.display_name}` : "Override"}
          {tracking.manual_reason ? `: ${tracking.manual_reason}` : ""}
        </p>
      )}
      {!tracking && <p className="mt-2 text-caption-md-regular text-tertiary">The timer starts when work begins.</p>}

      {data.can_override && (
        <TimeOverrideModal
          isOpen={isOverrideOpen}
          onClose={() => setIsOverrideOpen(false)}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          issueId={issueId}
          tracking={tracking ?? null}
          automaticSeconds={automaticSeconds}
        />
      )}
    </div>
  );
});

type TModalProps = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  tracking: IIssueTimeTracking | null;
  automaticSeconds: number;
};

type TDuration = { hours: string; minutes: string };

function DurationInputs(props: { label: string; value: TDuration; onChange: (value: TDuration) => void }) {
  const { label, value, onChange } = props;
  return (
    <div className="flex items-center gap-2">
      <Input
        type="number"
        min={0}
        aria-label={`${label} hours`}
        value={value.hours}
        onChange={(e) => onChange({ ...value, hours: e.target.value })}
        placeholder="0"
        className="w-20"
      />
      <span className="text-13 text-tertiary">h</span>
      <Input
        type="number"
        min={0}
        max={59}
        aria-label={`${label} minutes`}
        value={value.minutes}
        onChange={(e) => onChange({ ...value, minutes: e.target.value })}
        placeholder="0"
        className="w-20"
      />
      <span className="text-13 text-tertiary">m</span>
    </div>
  );
}

const TimeOverrideModal = observer(function TimeOverrideModal(props: TModalProps) {
  const { isOpen, onClose, workspaceSlug, projectId, issueId, tracking, automaticSeconds } = props;
  // states
  const [manual, setManual] = useState({ hours: "", minutes: "" });
  const [target, setTarget] = useState({ hours: "", minutes: "" });
  const [reason, setReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  // store hooks
  const { updateIssueTimeTracking } = usePerformance();

  useEffect(() => {
    if (!isOpen) return;
    setManual(splitDuration(tracking?.manual_duration_seconds));
    setTarget(splitDuration(tracking?.target_duration_seconds));
    setReason(tracking?.manual_reason ?? "");
  }, [isOpen, tracking]);

  const save = async (payload: Parameters<typeof updateIssueTimeTracking>[3], successMessage: string) => {
    setIsSubmitting(true);
    try {
      await updateIssueTimeTracking(workspaceSlug, projectId, issueId, payload);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Time updated", message: successMessage });
      onClose();
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Time not updated",
        message: getErrorMessage(error, "The time entry could not be saved. Please try again."),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = () => {
    const manualSeconds = toSeconds(manual.hours, manual.minutes);
    const targetSeconds = toSeconds(target.hours, target.minutes);
    save(
      {
        manual_duration_seconds: manualSeconds,
        manual_reason: manualSeconds === null ? null : reason.trim() || null,
        target_duration_seconds: targetSeconds,
      },
      manualSeconds === null ? "Effective time follows the automatic timer." : "Effective time now uses your entry."
    );
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.CENTER} width={EModalWidth.LG}>
      <div className="space-y-5 p-5">
        <div>
          <h3 className="text-16 font-medium text-primary">Override time</h3>
          <p className="mt-1 text-13 text-secondary">
            Your entry replaces the automatic time ({formatDuration(automaticSeconds)}) in reports and KPIs. The
            automatic time is kept.
          </p>
        </div>
        <div className="space-y-1.5">
          <span className="block text-13 font-medium text-primary">Manual time</span>
          <DurationInputs label="Manual time" value={manual} onChange={setManual} />
          <p className="text-12 text-tertiary">Leave both empty to go back to the automatic time.</p>
        </div>
        <div className="space-y-1.5">
          <span className="block text-13 font-medium text-primary">Reason</span>
          <TextArea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why the automatic time is not right"
            className="min-h-16 w-full"
          />
        </div>
        <div className="space-y-1.5">
          <span className="block text-13 font-medium text-primary">Target duration</span>
          <DurationInputs label="Target duration" value={target} onChange={setTarget} />
          <p className="text-12 text-tertiary">Used for the efficiency KPI and the early completion rule.</p>
        </div>
        <div className="flex items-center justify-between gap-2 border-t border-subtle pt-4">
          {tracking?.is_manually_overridden ? (
            <Button
              variant="error-outline"
              onClick={() => save({ manual_duration_seconds: null }, "Effective time follows the automatic timer.")}
              disabled={isSubmitting}
            >
              Clear override
            </Button>
          ) : (
            <span />
          )}
          <div className="flex gap-2">
            <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSubmit} loading={isSubmitting}>
              Save
            </Button>
          </div>
        </div>
      </div>
    </ModalCore>
  );
});
