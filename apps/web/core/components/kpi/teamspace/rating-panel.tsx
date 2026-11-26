import { useEffect, useMemo, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Gauge } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IKPIRatingPanel, TKPIRatingSubmission } from "@plane/types";
import { Input, Loader } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { getErrorMessage } from "@/components/performance/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useUser } from "@/hooks/store/user";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { getDimensionPresentation } from "../registry";

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
  /** embedded use (Directors page): no header, tighter padding */
  compact?: boolean;
  /** show only the people the viewer can rate */
  onlyRateable?: boolean;
};

/** Typed values, kept as text while editing; "" means not rated. */
type TDraft = Record<string, Record<string, string>>;

const draftFromPanel = (panel: IKPIRatingPanel): TDraft =>
  Object.fromEntries(
    panel.members.map((member) => [
      member.member_id,
      Object.fromEntries(
        panel.rating_dimensions.map((dimension) => [
          dimension.key,
          member.ratings[dimension.key]?.score?.toString() ?? "",
        ])
      ),
    ])
  );

/** A whole number from 0 to 100, or null when the text is anything else. */
const parseScore = (value: string | undefined): number | null => {
  if (value === undefined || value.trim() === "" || !/^\d{1,3}$/.test(value.trim())) return null;
  const score = Number(value);
  return score >= 0 && score <= 100 ? score : null;
};

/** The scale band a percentage falls in (Strong for 80 to 99, and so on), as guidance; the scale is highest first. */
const bandFor = (score: number, scale: IKPIRatingPanel["rating_scale"]) =>
  scale.find((step) => score >= step.score) ?? scale[scale.length - 1];

const toneFor = (score: number) =>
  score >= 80 ? "text-success-primary" : score >= 60 ? "text-warning-primary" : "text-danger-primary";

export const TeamspaceKPIRatingPanel = observer(function TeamspaceKPIRatingPanel(props: Props) {
  const { workspaceSlug, projectId, teamspaceId, compact = false, onlyRateable = false } = props;
  const { getUserDetails } = useMember();
  const { data: currentUser } = useUser();
  const [draft, setDraft] = useState<TDraft>({});
  const [isSaving, setIsSaving] = useState(false);

  const { data: panel, mutate } = useSWR(
    `KPI_RATINGS_${teamspaceId}`,
    () => kpiFrameworkService.getRatingPanel(workspaceSlug, projectId, teamspaceId),
    { revalidateOnFocus: false }
  );

  useEffect(() => {
    if (panel) setDraft(draftFromPanel(panel));
  }, [panel]);

  // only ratings the evaluator actually changed (or never gave) are submitted
  const changes = useMemo<TKPIRatingSubmission[]>(() => {
    if (!panel) return [];
    const result: TKPIRatingSubmission[] = [];
    for (const member of panel.members) {
      if (!member.can_rate) continue;
      for (const dimension of panel.rating_dimensions) {
        // a director rating of the lead stands for its cycle
        if (member.ratings[dimension.key]?.locked) continue;
        const score = parseScore(draft[member.member_id]?.[dimension.key]);
        if (score === null) continue;
        if (member.ratings[dimension.key]?.score !== score)
          result.push({ member_id: member.member_id, dimension_key: dimension.key, score });
      }
    }
    return result;
  }, [panel, draft]);

  // typed values that aren't a whole number from 0 to 100 block saving
  const hasInvalid = Object.values(draft).some((values) =>
    Object.values(values).some((value) => value.trim() !== "" && parseScore(value) === null)
  );

  if (!panel)
    return (
      <Loader className="space-y-3 p-6">
        <Loader.Item height="40px" />
        <Loader.Item height="120px" />
      </Loader>
    );

  const evaluator = panel.evaluator_role;
  const canRateAnyone = panel.members.some((member) => member.can_rate);
  // whoever rates here is the viewer, one of the teamspace's leads or directors
  const evaluatorName = evaluator ? currentUser?.display_name : undefined;

  const handleSave = async () => {
    setIsSaving(true);
    try {
      const updated = await kpiFrameworkService.submitRatings(workspaceSlug, projectId, teamspaceId, changes);
      await mutate(updated, { revalidate: false });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Ratings saved", message: "Team evaluations were updated." });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not saved",
        message: getErrorMessage(error, "The ratings could not be saved."),
      });
    } finally {
      setIsSaving(false);
    }
  };

  const visibleMembers = onlyRateable ? panel.members.filter((member) => member.can_rate) : panel.members;

  return (
    <div className={cn("flex flex-col gap-4", compact ? "p-4" : "h-full overflow-y-auto p-6")}>
      {!compact && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h3 className="text-16 font-semibold text-primary">Team evaluations</h3>
            <p className="text-13 text-secondary">
              {panel.template.name} · rated every {panel.rating_dimensions[0]?.cadence_days ?? 15} days
            </p>
          </div>
          <div className="flex items-center gap-2">
            {evaluator && (
              <span className="rounded-full bg-accent-subtle px-2.5 py-1 text-12 font-medium text-accent-primary">
                {evaluator === "lead" ? "Team lead" : "Director"}
                {evaluatorName ? ` · ${evaluatorName}` : ""}
              </span>
            )}
            <Link
              href={`/${workspaceSlug}/settings/performance?tab=leaderboard&team=${teamspaceId}`}
              className="flex items-center gap-1 rounded-full border border-subtle px-2.5 py-1 text-12 text-secondary hover:bg-layer-1"
            >
              <Gauge className="h-3.5 w-3.5" /> Team scores
            </Link>
          </div>
        </div>
      )}

      {!evaluator && !compact && (
        <p className="rounded-md bg-layer-1 px-3 py-2 text-13 text-secondary">
          Only the lead and the director give ratings. You see your own here.
        </p>
      )}

      {visibleMembers.length === 0 && (
        <p className="rounded-md border border-dashed border-subtle px-4 py-6 text-center text-13 text-tertiary">
          {onlyRateable ? "This teamspace has no lead to rate yet." : "This teamspace has no members yet."}
        </p>
      )}

      <div className="space-y-3">
        {visibleMembers.map((member) => {
          const user = getUserDetails(member.member_id);
          return (
            <div key={member.member_id} className="rounded-lg border border-subtle bg-surface-1 p-4">
              <div className="mb-3 flex items-center gap-2">
                <ButtonAvatars showTooltip={false} userIds={member.member_id} />
                <span className="text-14 font-medium text-primary">{user?.display_name ?? "Member"}</span>
                {member.is_lead && (
                  <span className="rounded-full bg-layer-1 px-2 py-0.5 text-11 text-secondary">Lead</span>
                )}
              </div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {panel.rating_dimensions.map((dimension) => {
                  const current = member.ratings[dimension.key];
                  const { icon: Icon, colorClassName } = getDimensionPresentation(dimension.formula);
                  return (
                    <div key={dimension.key} className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 text-13 font-medium text-primary">
                          <Icon className={cn("h-3.5 w-3.5", colorClassName)} />
                          {dimension.label}
                        </span>
                        <span className="text-11 text-tertiary">
                          {current?.locked
                            ? `Rated by ${getUserDetails(current.rated_by ?? "")?.display_name ?? "another director"} ${renderFormattedDate(current.rated_at)} · next rating ${renderFormattedDate(current.next_due)}`
                            : current
                              ? `Rated ${renderFormattedDate(current.rated_at)} · due ${renderFormattedDate(current.next_due)}`
                              : `Not rated yet · default ${dimension.default_rating ?? 60}%`}
                        </span>
                      </div>
                      {(() => {
                        const text = draft[member.member_id]?.[dimension.key] ?? "";
                        const parsed = parseScore(text);
                        const invalid = text.trim() !== "" && parsed === null;
                        // a director rating of the lead stands for its cycle: shown, not editable
                        const editable = member.can_rate && !current?.locked;
                        const shown = editable ? parsed : (current?.score ?? null);
                        return (
                          <div className="flex items-center gap-3">
                            <div className="flex items-center gap-1">
                              <Input
                                type="number"
                                inputMode="numeric"
                                min={0}
                                max={100}
                                step={1}
                                value={editable ? text : (current?.score?.toString() ?? "")}
                                placeholder={editable ? `${dimension.default_rating ?? 60}` : "-"}
                                disabled={!editable}
                                hasError={invalid}
                                onChange={(event) =>
                                  setDraft((prev) => ({
                                    ...prev,
                                    [member.member_id]: {
                                      ...prev[member.member_id],
                                      [dimension.key]: event.target.value,
                                    },
                                  }))
                                }
                                className="w-20 text-right text-14 font-medium"
                                aria-label={`${dimension.label} for ${user?.display_name ?? "member"} (0 to 100)`}
                              />
                              <span className="text-13 text-tertiary">%</span>
                            </div>
                            {invalid ? (
                              <span className="text-12 text-danger-primary">Enter a whole number from 0 to 100</span>
                            ) : shown !== null ? (
                              <span className={cn("text-12 font-medium", toneFor(shown))}>
                                {bandFor(shown, panel.rating_scale).label}
                              </span>
                            ) : (
                              <span className="text-12 text-tertiary">Not rated</span>
                            )}
                          </div>
                        );
                      })()}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {canRateAnyone && (
        <div className="flex items-center justify-end gap-3">
          <span className="text-12 text-tertiary">
            {changes.length === 0 ? "No changes" : `${changes.length} rating${changes.length === 1 ? "" : "s"} to save`}
          </span>
          <Button
            variant="primary"
            onClick={() => void handleSave()}
            loading={isSaving}
            disabled={!changes.length || hasInvalid}
          >
            Save ratings
          </Button>
        </div>
      )}
    </div>
  );
});
