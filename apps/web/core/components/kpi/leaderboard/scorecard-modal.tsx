import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { AlertTriangle, X } from "lucide-react";
// plane imports
import type { IKPIScoredDimension, IKPIScoreSnapshot } from "@plane/types";
import { CustomSelect, EModalPosition, EModalWidth, Loader, ModalCore } from "@plane/ui";
import { cn, renderFormattedDate } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { formatPoints, getDataSourceLabel, getDimensionPresentation } from "../registry";
import { useKPICatalog } from "../use-kpi-catalog";

type Props = {
  workspaceSlug: string;
  memberId: string | null;
  month: string;
  onClose: () => void;
};

const asRecord = (value: unknown) => (value && typeof value === "object" ? (value as Record<string, number>) : {});

/** One line explaining where a dimension's raw score came from. */
function DimensionDetail(props: { dimension: IKPIScoredDimension }) {
  const { dimension } = props;
  const { getUserDetails } = useMember();
  const inputs = dimension.inputs;
  if (dimension.source === "rating") {
    if (!dimension.has_data) return <>Not rated yet; default {String(inputs.default_rating)}% used</>;
    const rater = typeof inputs.rated_by === "string" ? getUserDetails(inputs.rated_by)?.display_name : undefined;
    return (
      <>
        Rated by {rater ?? "the lead"} on {renderFormattedDate(String(inputs.rated_at))}
      </>
    );
  }
  if ((dimension.formula ?? dimension.key) === "delivery") {
    if (!dimension.has_data) return <>No completed work items this month</>;
    return (
      <>
        {String(inputs.net_points)} net of {String(inputs.base_points)} base points over{" "}
        {String(inputs.completed_count)} item(s)
      </>
    );
  }
  const breakdown = asRecord(inputs.bugs_by_severity ?? inputs.incidents_by_severity);
  if (Object.keys(breakdown).length) {
    const parts = Object.entries(breakdown)
      .filter(([, count]) => count > 0)
      .map(([severity, count]) => `${count} ${severity}`);
    return <>{parts.length ? `${parts.join(", ")} (−${String(inputs.deduction)})` : "None reported"}</>;
  }
  if ("scan_count" in inputs) {
    return Number(inputs.scan_count) > 0 ? (
      <>
        Average pass rate {String(inputs.average_pass_rate)}% over {String(inputs.scan_count)} scan(s)
      </>
    ) : (
      <>No scans reported</>
    );
  }
  return null;
}

function SnapshotView(props: { snapshot: IKPIScoreSnapshot }) {
  const { snapshot } = props;
  const lifecycle = snapshot.lifecycle;
  const enabled = snapshot.dimensions.filter((dimension) => dimension.enabled);

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {[
          { label: "Difficulty-wise", value: formatPoints(lifecycle.difficulty_points), hint: "Estimate points" },
          {
            label: "Time-wise",
            value: `${lifecycle.time_points > 0 ? "+" : ""}${formatPoints(lifecycle.time_points)}`,
            hint: "Early bonus minus late penalty",
          },
          { label: "Count-wise", value: lifecycle.completed_count.toString(), hint: "Completed work items" },
          {
            label: "Bug-wise",
            value: `QA ${lifecycle.qa_bugs ?? 0} · Prod ${lifecycle.prod_bugs ?? 0}`,
            hint: `−${lifecycle.bug_deduction}% testing deduction`,
          },
        ].map((card) => (
          <div key={card.label} className="rounded-md border border-subtle p-3">
            <p className="text-11 text-tertiary">{card.label}</p>
            <p className="mt-1 text-16 font-semibold text-primary">{card.value}</p>
            <p className="text-11 text-tertiary">{card.hint}</p>
          </div>
        ))}
      </div>

      <div className="overflow-x-auto rounded-md border border-subtle">
        <table className="w-full min-w-[640px] text-13">
          <thead className="bg-layer-1 text-left text-12 text-tertiary">
            <tr>
              <th className="px-3 py-2 font-medium">Dimension</th>
              <th className="px-3 py-2 text-right font-medium">Weight</th>
              <th className="px-3 py-2 text-right font-medium">Raw score</th>
              <th className="px-3 py-2 text-right font-medium">Weighted</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-subtle">
            {snapshot.dimensions.map((dimension) => {
              const { icon: Icon, colorClassName } = getDimensionPresentation(dimension.formula ?? dimension.key);
              return (
                <tr key={dimension.key} className={cn({ "opacity-50": !dimension.enabled })}>
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-1.5 text-primary">
                      <Icon className={cn("h-3.5 w-3.5", colorClassName)} />
                      {dimension.label}
                      <span className="rounded-sm bg-layer-1 px-1.5 py-0.5 text-11 text-secondary">
                        {getDataSourceLabel(dimension.source)}
                      </span>
                    </span>
                    <span className="block pl-5 text-11 text-tertiary">
                      {dimension.enabled ? <DimensionDetail dimension={dimension} /> : "Disabled in this version"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{dimension.weight}%</td>
                  <td className="px-3 py-2 text-right">{Number(dimension.score).toFixed(1)}%</td>
                  <td className="px-3 py-2 text-right font-medium">{Number(dimension.weighted_score).toFixed(2)}</td>
                </tr>
              );
            })}
          </tbody>
          <tfoot className="bg-layer-1">
            <tr>
              <td className="px-3 py-2 text-12 text-secondary" colSpan={3}>
                Σ (raw score × weight) ={" "}
                {enabled.map((dimension) => `${Number(dimension.score).toFixed(0)} × ${dimension.weight}%`).join(" + ")}
              </td>
              <td className="px-3 py-2 text-right text-14 font-semibold text-primary">
                {Number(snapshot.overall_score).toFixed(2)}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>

      {lifecycle.work_items.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-13 font-medium text-primary">Completed work items</h4>
          <div className="overflow-x-auto rounded-md border border-subtle">
            <table className="w-full min-w-[640px] text-12">
              <thead className="bg-layer-1 text-left text-tertiary">
                <tr>
                  <th className="px-3 py-1.5 font-medium">Work item</th>
                  <th className="px-3 py-1.5 font-medium">Estimate</th>
                  <th className="px-3 py-1.5 font-medium">Due → done</th>
                  <th className="px-3 py-1.5 text-right font-medium">Days</th>
                  <th className="px-3 py-1.5 text-right font-medium">Base</th>
                  <th className="px-3 py-1.5 text-right font-medium">Net</th>
                  <th className="px-3 py-1.5 font-medium">KPI version</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-subtle">
                {lifecycle.work_items.map((item) => {
                  // scorecards calculated before estimates replaced task weights carry weight fields
                  const isAssigned = item.estimate_assigned ?? item.weight_assigned ?? true;
                  return (
                    <tr key={item.id}>
                      <td className="max-w-56 truncate px-3 py-1.5 text-primary" title={item.name}>
                        <span className="text-tertiary">{item.identifier}</span> {item.name}
                      </td>
                      <td className={cn("px-3 py-1.5", { "text-warning-primary": !isAssigned })}>
                        {item.estimate_name ?? item.weight_label ?? item.weight_key ?? "-"}
                        {!isAssigned && " (no estimate)"}
                      </td>
                      <td className="px-3 py-1.5 text-secondary">
                        {item.target_date ?? "-"} → {item.completed_date ?? "-"}
                      </td>
                      <td
                        className={cn("px-3 py-1.5 text-right", {
                          "text-success-primary": item.variance_days > 0,
                          "text-danger-primary": item.variance_days < 0,
                        })}
                      >
                        {item.variance_days > 0
                          ? `${item.variance_days} early`
                          : item.variance_days < 0
                            ? `${-item.variance_days} late`
                            : "on time"}
                      </td>
                      <td className="px-3 py-1.5 text-right">{formatPoints(item.base_points)}</td>
                      <td className="px-3 py-1.5 text-right font-medium">{formatPoints(item.net_points)}</td>
                      <td className="px-3 py-1.5">
                        <span className="rounded-sm bg-layer-1 px-1.5 py-0.5 text-secondary">
                          {item.version ?? "-"}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="text-11 text-tertiary">
            Weekends are excluded from early and late days. Total net points: {formatPoints(lifecycle.total_points)}.
          </p>
        </div>
      )}

      {snapshot.warnings.length > 0 && (
        <ul className="space-y-1 rounded-md bg-warning-subtle px-3 py-2 text-12 text-secondary">
          {snapshot.warnings.map((warning) => (
            <li key={warning} className="flex items-start gap-1.5">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-warning-primary" />
              {warning}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const snapshotLabel = (item: IKPIScoreSnapshot) =>
  `${item.team_name ?? "Teamspace"} · ${Number(item.overall_score).toFixed(1)}${item.is_best ? " (best)" : ""}`;

export const KPIScorecardModal = observer(function KPIScorecardModal(props: Props) {
  const { workspaceSlug, memberId, month, onClose } = props;
  const { getUserDetails } = useMember();
  const { getTemplate } = useKPICatalog(workspaceSlug);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { data } = useSWR(memberId ? `KPI_SCORECARD_${workspaceSlug}_${memberId}_${month}` : null, () =>
    kpiFrameworkService.getScorecard(workspaceSlug, memberId as string, month)
  );

  useEffect(() => setSelectedId(null), [memberId]);

  const snapshots = data?.snapshots ?? [];
  const snapshot = snapshots.find((item) => item.id === selectedId) ?? snapshots[0];
  const user = memberId ? getUserDetails(memberId) : undefined;

  return (
    <ModalCore isOpen={!!memberId} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.VIXL}>
      <div className="max-h-[85vh] space-y-5 overflow-y-auto p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-18 font-medium text-primary">{user?.display_name ?? "Member"}&apos;s scorecard</h3>
            {snapshot && (
              <p className="text-13 text-secondary">
                {getTemplate(snapshot.template_key)?.name ?? snapshot.template_key} {snapshot.version} ·{" "}
                {data?.run ? `${data.run.period_start} to ${data.run.period_end}` : ""}
              </p>
            )}
          </div>
          <div className="flex items-center gap-3">
            {snapshot && (
              <span className="text-24 font-semibold text-primary">{Number(snapshot.overall_score).toFixed(1)}</span>
            )}
            <button type="button" onClick={onClose} className="text-tertiary hover:text-primary" aria-label="Close">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {snapshots.length > 1 && snapshot && (
          <div className="flex items-center gap-2 text-13">
            <span className="text-secondary">Teamspace</span>
            <CustomSelect
              value={snapshot.id}
              label={snapshotLabel(snapshot)}
              onChange={(value: string) => setSelectedId(value)}
              buttonClassName="rounded-md border border-subtle px-2 py-1 text-13"
            >
              {snapshots.map((item) => (
                <CustomSelect.Option key={item.id} value={item.id}>
                  {snapshotLabel(item)}
                </CustomSelect.Option>
              ))}
            </CustomSelect>
            <span className="text-12 text-tertiary">Scored independently per teamspace; the best score ranks.</span>
          </div>
        )}

        {!data ? (
          <Loader className="space-y-3">
            <Loader.Item height="80px" />
            <Loader.Item height="200px" />
          </Loader>
        ) : snapshot ? (
          <SnapshotView snapshot={snapshot} />
        ) : (
          <p className="text-13 text-tertiary">No score for this month yet.</p>
        )}
      </div>
    </ModalCore>
  );
});
