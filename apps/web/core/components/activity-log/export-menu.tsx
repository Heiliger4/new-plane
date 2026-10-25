import { useRef, useState } from "react";
import { Download, FileSpreadsheet, FileText, Loader2, Sheet } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { useOutsideClickDetector } from "@plane/hooks";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { cn } from "@plane/utils";
// services
import type { TActivityExportRange, TActivityFilters } from "@/services/activity-log.service";
import { activityLogService } from "@/services/activity-log.service";

type TFormat = "pdf" | "csv" | "xlsx";
type TPeriod = "today" | "week" | "month" | "quarter" | "half";

const FORMATS: { key: TFormat; label: string; hint: string; icon: LucideIcon }[] = [
  { key: "pdf", label: "PDF", hint: "A report to read or print", icon: FileText },
  { key: "xlsx", label: "Excel", hint: "A spreadsheet (.xlsx)", icon: FileSpreadsheet },
  { key: "csv", label: "CSV", hint: "Plain rows for any tool", icon: Sheet },
];
// the log keeps six months, so that is the longest export
const PERIODS: { key: TPeriod; label: string; days?: number; months?: number }[] = [
  { key: "today", label: "Today", days: 0 },
  { key: "week", label: "Last 7 days", days: 6 },
  { key: "month", label: "Last 30 days", days: 29 },
  { key: "quarter", label: "Last 3 months", months: 3 },
  { key: "half", label: "Last 6 months", months: 6 },
];

const isoDay = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

function rangeOf(period: TPeriod): TActivityExportRange {
  const choice = PERIODS.find((item) => item.key === period);
  const today = new Date();
  const first = new Date(today);
  if (choice?.months) first.setMonth(today.getMonth() - choice.months);
  else first.setDate(today.getDate() - (choice?.days ?? 29));
  return { from: isoDay(first), to: isoDay(today) };
}

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

type Props = {
  workspaceSlug: string;
  workspaceName: string;
  filters: TActivityFilters;
  /** the filters in words, printed on the PDF */
  filterSummary: string;
};

/** "Export" button: pick the period and the format; the log's current filters apply. */
export function ActivityLogExportMenu(props: Props) {
  const { workspaceSlug, workspaceName, filters, filterSummary } = props;
  const [isOpen, setIsOpen] = useState(false);
  const [period, setPeriod] = useState<TPeriod>("month");
  const [busy, setBusy] = useState<TFormat | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  useOutsideClickDetector(ref, () => setIsOpen(false));

  const runExport = async (format: TFormat) => {
    const range = rangeOf(period);
    const name = `activity-log-${workspaceSlug}-${range.from === range.to ? range.to : `${range.from}-to-${range.to}`}`;
    setBusy(format);
    try {
      if (format === "pdf") {
        const [{ pdf }, { ActivityLogPDF }, data] = await Promise.all([
          import("@react-pdf/renderer"),
          import("./export-pdf"),
          activityLogService.exportRows(workspaceSlug, filters, range),
        ]);
        const periodLabel = PERIODS.find((item) => item.key === period)?.label ?? "";
        const blob = await pdf(
          <ActivityLogPDF
            data={data}
            workspaceName={workspaceName}
            period={`${periodLabel} (${range.from} to ${range.to})`}
            filters={filterSummary}
          />
        ).toBlob();
        download(blob, `${name}.pdf`);
      } else {
        download(await activityLogService.exportFile(workspaceSlug, format, filters, range), `${name}.${format}`);
      }
      setIsOpen(false);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Export failed", message: "The activity log could not be exported." });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div ref={ref} className="relative ml-auto">
      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        className="mb-1 flex items-center gap-1.5 rounded-lg border border-subtle bg-layer-1 px-3 py-1.5 text-12 font-medium text-secondary transition-colors hover:bg-layer-2 hover:text-primary"
      >
        <Download className="h-3.5 w-3.5" /> Export
      </button>
      {isOpen && (
        <div className="absolute right-0 z-20 mt-1 w-72 rounded-xl border border-subtle bg-surface-1 p-3 shadow-raised-200">
          <p className="text-11 font-medium tracking-wide text-tertiary uppercase">Period</p>
          <div className="mt-1.5 flex flex-wrap gap-1">
            {PERIODS.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setPeriod(item.key)}
                className={cn(
                  "flex-1 rounded-full px-2 py-1 text-12 transition-colors",
                  period === item.key
                    ? "bg-[rgba(160,58,67,0.15)] font-medium text-primary"
                    : "text-secondary hover:bg-layer-2"
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
          <p className="mt-3 text-11 font-medium tracking-wide text-tertiary uppercase">Format</p>
          <div className="mt-1.5 space-y-1">
            {FORMATS.map((format) => {
              const Icon = busy === format.key ? Loader2 : format.icon;
              return (
                <button
                  key={format.key}
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void runExport(format.key)}
                  className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left transition-colors hover:bg-layer-2 disabled:opacity-60"
                >
                  <span className="grid h-8 w-8 place-items-center rounded-md bg-[rgba(160,58,67,0.12)] text-[rgb(160,58,67)]">
                    <Icon className={cn("h-4 w-4", { "animate-spin": busy === format.key })} />
                  </span>
                  <span>
                    <span className="block text-13 font-medium text-primary">{format.label}</span>
                    <span className="block text-11 text-tertiary">{format.hint}</span>
                  </span>
                </button>
              );
            })}
          </div>
          <p className="mt-2 text-11 text-tertiary">
            {filterSummary ? `Only what matches: ${filterSummary}.` : "Everything in the period is included."}
          </p>
        </div>
      )}
    </div>
  );
}
