import { sortBy } from "lodash-es";
import type { IProjectTeamCycle } from "@plane/types";
import { renderFormattedDate } from "@plane/utils";

type Props = { cycle: IProjectTeamCycle; scope: number };

const WIDTH = 600;
const HEIGHT = 220;
const PENDING_COLOR = "#22c55e";
const SCOPE_COLOR = "#1d4ed8";
const IDEAL_COLOR = "#93a3c4";

/**
 * Team-scoped burn-down: pending team work items per day against the ideal line.
 * Lines are drawn in a stretched SVG; labels are HTML so they stay readable at any width.
 */
export function TeamCycleBurndownChart(props: Props) {
  const { cycle, scope } = props;
  const points = cycle.burndown;
  if (points.length < 2) return <p className="py-16 text-center text-13 text-tertiary">No burn-down data yet.</p>;

  const maxY = Math.max(1, scope, ...points.map((point) => point.pending ?? 0));
  const x = (index: number) => (index / (points.length - 1)) * WIDTH;
  const y = (value: number) => HEIGHT - (value / maxY) * HEIGHT;
  const line = (values: (number | null)[]) =>
    values
      .map((value, index) => (value === null ? null : `${x(index)},${y(value)}`))
      .filter(Boolean)
      .join(" ");
  // the last day with data is today (or the cycle end for completed cycles)
  const todayIndex = points.reduce((last, point, index) => (point.pending !== null ? index : last), -1);
  const labelIndexes = sortBy(
    Array.from(new Set([0, Math.floor((points.length - 1) / 2), points.length - 1, todayIndex])).filter(
      (index) => index >= 0
    )
  );

  return (
    <div>
      <div className="flex gap-2">
        <div className="flex h-[220px] flex-col justify-between text-right text-11 text-tertiary">
          <span>{maxY}</span>
          <span>{Math.round(maxY / 2)}</span>
          <span>0</span>
        </div>
        <div className="relative h-[220px] flex-1">
          <svg
            viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            preserveAspectRatio="none"
            className="h-full w-full overflow-visible border-b border-l border-subtle"
            role="img"
            aria-label={`Burn-down for ${cycle.name}`}
          >
            <polyline
              points={line(points.map(() => scope))}
              fill="none"
              stroke={SCOPE_COLOR}
              strokeWidth={2}
              vectorEffect="non-scaling-stroke"
            />
            <polyline
              points={line(points.map((point) => point.ideal))}
              fill="none"
              stroke={IDEAL_COLOR}
              strokeWidth={1.5}
              strokeDasharray="6 4"
              vectorEffect="non-scaling-stroke"
            />
            <polyline
              points={line(points.map((point) => point.pending))}
              fill="none"
              stroke={PENDING_COLOR}
              strokeWidth={2.5}
              vectorEffect="non-scaling-stroke"
            />
            {todayIndex >= 0 && todayIndex < points.length - 1 && (
              <line
                x1={x(todayIndex)}
                x2={x(todayIndex)}
                y1={0}
                y2={HEIGHT}
                stroke="currentColor"
                className="text-tertiary"
                strokeDasharray="4 4"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>
          <div className="relative mt-1 h-4 text-11 text-tertiary">
            {labelIndexes.map((index) => (
              <span
                key={index}
                className="absolute -translate-x-1/2 whitespace-nowrap"
                style={{ left: `${(index / (points.length - 1)) * 100}%` }}
              >
                {index === todayIndex && todayIndex < points.length - 1
                  ? "Today"
                  : renderFormattedDate(points[index].date, "MMM dd")}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
