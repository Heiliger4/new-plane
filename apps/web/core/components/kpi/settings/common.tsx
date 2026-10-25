import type { ReactNode } from "react";
// plane imports
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IKPIVersionDimension, TKPIVersionStatus } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { getErrorMessage } from "@/components/performance/utils";
// local imports
import { getDimensionPresentation } from "../registry";

export const notifyError = (error: unknown, fallback: string) =>
  setToast({ type: TOAST_TYPE.ERROR, title: "Not saved", message: getErrorMessage(error, fallback) });

export const notifySuccess = (title: string, message: string) => setToast({ type: TOAST_TYPE.SUCCESS, title, message });

/** A titled card, one per configuration area of the studio. */
export function SettingsSection(props: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { title, description, actions, children } = props;
  return (
    <section className="rounded-lg border border-subtle bg-surface-1">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-subtle px-4 py-3">
        <div className="space-y-0.5">
          <h4 className="text-14 font-medium text-primary">{title}</h4>
          {description && <p className="text-12 text-tertiary">{description}</p>}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

const STATUS_STYLES: Record<TKPIVersionStatus, { label: string; className: string }> = {
  active: { label: "Active", className: "bg-success-subtle text-success-primary" },
  draft: { label: "Draft", className: "bg-warning-subtle text-warning-primary" },
  historical: { label: "Historical archive", className: "bg-layer-1 text-tertiary" },
};

export function VersionStatusBadge(props: { status: TKPIVersionStatus }) {
  const style = STATUS_STYLES[props.status];
  return <span className={cn("rounded-sm px-1.5 py-0.5 text-11 font-medium", style.className)}>{style.label}</span>;
}

/** "Delivery: 20%" chips for a version's enabled dimensions, tinted with each formula's colour. */
export function WeightChips(props: { dimensions: IKPIVersionDimension[]; size?: "sm" | "md" }) {
  const { dimensions, size = "md" } = props;
  return (
    <div className="flex flex-wrap gap-1">
      {dimensions
        .filter((dimension) => dimension.enabled)
        .map((dimension) => {
          const { color } = getDimensionPresentation(dimension.formula);
          return (
            <span
              key={dimension.key}
              className={cn("font-mono rounded-sm border font-medium", {
                "px-1.5 py-0.5 text-11": size === "md",
                "px-1 text-10": size === "sm",
              })}
              style={{ color, borderColor: `${color}40`, backgroundColor: `${color}14` }}
            >
              {dimension.short_label}: {dimension.weight}%
            </span>
          );
        })}
    </div>
  );
}

export function TableHead(props: { columns: { label: string; className?: string }[] }) {
  return (
    <thead className="bg-layer-1 text-left text-11 tracking-wide text-tertiary uppercase">
      <tr>
        {props.columns.map((column) => (
          <th key={column.label} className={cn("px-3 py-2 font-medium", column.className)}>
            {column.label}
          </th>
        ))}
      </tr>
    </thead>
  );
}
