import type { ReactNode } from "react";
// plane imports
import { cn } from "@plane/utils";
// services
import type { TPortfolioGroup, TPortfolioProject } from "@/services/executive-dashboard.service";

/** a share as a whole percent (0 when there is nothing to share) */
export const percent = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 100) : 0);

export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

export const GROUP: Record<TPortfolioGroup, { label: string; color: string; hint: string }> = {
  off_track: { label: "Off track", color: "var(--pd-off)", hint: "3 or more overdue items" },
  at_risk: { label: "At risk", color: "var(--pd-risk)", hint: "1 or 2 overdue items" },
  on_track: { label: "On track", color: "var(--pd-on)", hint: "No overdue items" },
  completed: { label: "Completed", color: "var(--pd-done)", hint: "Nothing left to do" },
  not_started: { label: "Not started", color: "var(--pd-idle)", hint: "Nothing under way yet" },
};

export const GROUP_ORDER: TPortfolioGroup[] = ["off_track", "at_risk", "on_track", "completed", "not_started"];

/** projects with work going on: the ones the charts track */
export const activeProjects = (projects: TPortfolioProject[]) =>
  projects.filter((project) => ["off_track", "at_risk", "on_track"].includes(project.group));

/** a short tag for a project in tight charts: its initials ("FAST TAXI" → "FT"), or its identifier */
export const shortName = (project: TPortfolioProject) => {
  const words = project.name.split(/\s+/).filter(Boolean);
  const initials = words.map((word) => word[0]).join("");
  return (initials.length >= 2 && initials.length <= 3 ? initials : project.identifier.slice(0, 3)).toUpperCase();
};

export function Dot(props: { color: string; size?: number }) {
  const size = props.size ?? 8;
  return (
    <span
      className="inline-block flex-shrink-0 rounded-full"
      style={{ width: size, height: size, backgroundColor: props.color }}
    />
  );
}

/** A widget's frame: its title on the left, a short fact on the right. */
export function WidgetCard(props: { title: string; meta?: ReactNode; className?: string; children: ReactNode }) {
  const { title, meta, className, children } = props;
  return (
    <section className={cn("pd-card flex h-full min-w-0 flex-col p-6", className)}>
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="text-15 font-medium">{title}</h2>
        {meta && <p className="pd-faint text-13">{meta}</p>}
      </div>
      {children}
    </section>
  );
}

/** A thin bar split into parts, each a colour; what's left of `total` is the track. */
export function SplitBar(props: { parts: { value: number; color: string }[]; total: number; height?: number }) {
  const { parts, total, height = 8 } = props;
  return (
    <div
      className="flex w-full overflow-hidden rounded-full"
      style={{ height, backgroundColor: "var(--pd-track)", gap: parts.length > 1 ? 2 : 0 }}
    >
      {parts
        .filter((part) => part.value > 0)
        .map((part, index) => (
          <span
            // oxlint-disable-next-line react/no-array-index-key
            key={index}
            className="h-full"
            style={{ width: `${total > 0 ? (part.value / total) * 100 : 0}%`, backgroundColor: part.color }}
          />
        ))}
    </div>
  );
}

/** A small ring showing how much of something is done (the design's project rings). */
export function Ring(props: { value: number | null; size?: number; stroke?: number; color?: string }) {
  const { value, size = 36, stroke = 4, color = "var(--pd-brand)" } = props;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const done = Math.max(0, Math.min(100, value ?? 0));
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="flex-shrink-0" aria-hidden="true">
      <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--pd-track)" strokeWidth={stroke} />
      {done > 0 && (
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeDasharray={`${(done / 100) * circumference} ${circumference}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      )}
    </svg>
  );
}
