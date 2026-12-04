import { orderBy, sortBy } from "lodash-es";
import { ArrowDown } from "lucide-react";
// services
import type { TPortfolioOverview, TPortfolioProject } from "@/services/executive-dashboard.service";
// local
import type { TPortfolioActions } from "./types";
import { Dot, WidgetCard, activeProjects, percent, plural, shortName } from "./shared";

/** the projects with work still open, most open work first (the charts that compare projects track these) */
const tracked = (projects: TPortfolioProject[]) =>
  orderBy(
    activeProjects(projects).filter((project) => project.total > 0),
    [(project) => project.open],
    ["desc"]
  );

// ---------------------------------------------------------------- work pipeline

function PipelineStep(props: { value: number; label: string; width: number; color: string }) {
  return (
    <div>
      <p className="flex items-baseline gap-2">
        <span className="text-24 font-semibold">{props.value}</span>
        <span className="pd-muted text-14">{props.label}</span>
      </p>
      <span
        className="mt-3 block h-6 rounded-md"
        style={{ width: `${Math.max(props.width, 2)}%`, backgroundColor: props.color }}
      />
    </div>
  );
}

function PipelineDrop(props: { text: string }) {
  return (
    <p className="pd-faint my-4 flex items-center gap-2 text-12">
      <ArrowDown className="size-3" /> {props.text}
    </p>
  );
}

export function WorkPipeline(props: { data: TPortfolioOverview }) {
  const { work } = props.data;
  const started = work.started;
  const now = percent(work.completed, work.total);
  const after = percent(work.completed + work.in_progress, work.total);
  return (
    <WidgetCard title="Work pipeline" meta={plural(work.total, "work item")}>
      <PipelineStep value={work.total} label="All work items" width={100} color="var(--pd-track)" />
      <PipelineDrop text={`${percent(started, work.total)}% have started`} />
      <PipelineStep value={started} label="Started" width={percent(started, work.total)} color="var(--pd-gold)" />
      <PipelineDrop text={`${percent(work.completed, started)}% of started work is done`} />
      <PipelineStep
        value={work.completed}
        label="Completed"
        width={percent(work.completed, work.total)}
        color="var(--pd-brand)"
      />
      <p className="pd-muted mt-6 text-14 leading-6">
        Finishing the {plural(work.in_progress, "item")} in progress would take delivery from {now}% to {after}%.
      </p>
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- remaining work (a Pareto chart)

export function RemainingWork(props: { data: TPortfolioOverview }) {
  const rows = tracked(props.data.projects).slice(0, 8);
  const totalOpen = rows.reduce((sum, row) => sum + row.open, 0);
  const max = Math.max(...rows.map((row) => row.open), 1);
  let running = 0;
  const points = rows.map((row) => {
    running += row.open;
    return totalOpen > 0 ? running / totalOpen : 0;
  });
  // the projects that together hold most of the open work
  const leaders: TPortfolioProject[] = [];
  let share = 0;
  for (const row of rows) {
    if (leaders.length >= 2 || share >= 0.5) break;
    leaders.push(row);
    share += totalOpen > 0 ? row.open / totalOpen : 0;
  }
  const width = 480;
  const height = 220;
  const step = rows.length > 0 ? width / rows.length : width;
  // room above the 100% line for its label and the line's top point
  const top = 12;
  const y = (fraction: number) => top + height - fraction * height;

  return (
    <WidgetCard
      title="Remaining work"
      meta={`${plural(totalOpen, "open item")} in ${plural(rows.length, "tracked project")}`}
    >
      {rows.length === 0 ? (
        <p className="pd-muted text-14">No open work in an active project.</p>
      ) : (
        <>
          <svg
            viewBox={`0 0 ${width + 56} ${top + height + 44}`}
            className="w-full"
            role="img"
            aria-label="Open work per project"
          >
            {[1, 0.8, 0.5].map((line) => (
              <g key={line}>
                <line
                  x1={0}
                  x2={width}
                  y1={y(line)}
                  y2={y(line)}
                  stroke="var(--pd-track)"
                  strokeDasharray={line === 0.8 ? "4 4" : undefined}
                />
                <text
                  x={width + 10}
                  y={y(line) + 4}
                  fontSize="11"
                  fill="var(--pd-faint)"
                  fontWeight={line === 0.8 ? 600 : 400}
                >
                  {Math.round(line * 100)}%
                </text>
              </g>
            ))}
            <text x={width + 10} y={top + height + 4} fontSize="11" fill="var(--pd-faint)">
              0%
            </text>
            {rows.map((row, index) => {
              const barHeight = (row.open / max) * height;
              return (
                <g key={row.id}>
                  <rect
                    x={index * step + step * 0.18}
                    y={top + height - barHeight}
                    width={step * 0.64}
                    height={barHeight}
                    rx={3}
                    fill={index < leaders.length ? "var(--pd-gold)" : "var(--pd-sand)"}
                  />
                  <text
                    x={index * step + step / 2}
                    y={top + height + 18}
                    fontSize="11"
                    textAnchor="middle"
                    fill="var(--pd-text)"
                    fontWeight={500}
                  >
                    {shortName(row)}
                  </text>
                  <text
                    x={index * step + step / 2}
                    y={top + height + 34}
                    fontSize="11"
                    textAnchor="middle"
                    fill="var(--pd-faint)"
                  >
                    {row.open}
                  </text>
                </g>
              );
            })}
            <polyline
              points={points.map((point, index) => `${index * step + step / 2},${y(point)}`).join(" ")}
              fill="none"
              stroke="var(--pd-ink)"
              strokeWidth={1.5}
            />
            {points.map((point, index) => (
              // oxlint-disable-next-line react/no-array-index-key
              <circle key={index} cx={index * step + step / 2} cy={y(point)} r={3.5} fill="var(--pd-ink)" />
            ))}
          </svg>
          <div className="pd-muted mt-4 flex flex-wrap gap-6 text-12">
            <span className="flex items-center gap-2">
              <Dot color="var(--pd-sand)" /> Open items
            </span>
            <span className="flex items-center gap-2">
              <Dot color="var(--pd-ink)" /> Running share of open work
            </span>
          </div>
          <p className="pd-muted mt-4 text-14 leading-6">
            {leaders.map((row) => row.name).join(" and ")} hold{leaders.length === 1 ? "s" : ""}{" "}
            {percent(
              leaders.reduce((sum, row) => sum + row.open, 0),
              totalOpen
            )}
            % of the open work.
          </p>
        </>
      )}
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- where to focus (scope against delivery)

type TBox = { x1: number; y1: number; x2: number; y2: number };
type TLabelSpot = { x: number; y: number; anchor: "start" | "middle" | "end" };

const LABEL_SIZE = 12;
const MAX_LABEL_CHARS = 20;

/** A project's name for a chart label: long names end in "…" (the full name is the dot's tooltip). */
const labelText = (name: string) =>
  name.length > MAX_LABEL_CHARS ? `${name.slice(0, MAX_LABEL_CHARS - 1).trimEnd()}…` : name;

/** About how wide a label is drawn at 12px (the SVG can't measure it before it is on screen). */
const labelWidth = (text: string) => text.length * LABEL_SIZE * 0.6;

const overlap = (a: TBox, b: TBox) =>
  Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1)) * Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));

const labelBox = (spot: TLabelSpot, width: number): TBox => {
  const x1 = spot.anchor === "start" ? spot.x : spot.anchor === "end" ? spot.x - width : spot.x - width / 2;
  return { x1: x1 - 2, y1: spot.y - LABEL_SIZE + 1, x2: x1 + width + 2, y2: spot.y + 4 };
};

/**
 * Where each dot's name goes: right of it, left of it, above, below or on a diagonal, whichever overlaps the least
 * with the other names, the dots and the quadrant captions, and stays inside the chart. Dots are placed from the
 * top down, each name keeping the first spot that overlaps nothing.
 */
const placeLabels = (
  points: { id: string; cx: number; cy: number; text: string }[],
  bounds: TBox,
  obstacles: TBox[]
): Record<string, TLabelSpot> => {
  const taken: TBox[] = [
    ...obstacles,
    ...points.map((point) => ({ x1: point.cx - 8, y1: point.cy - 8, x2: point.cx + 8, y2: point.cy + 8 })),
  ];
  const result: Record<string, TLabelSpot> = {};
  for (const point of sortBy(points, [(item) => item.cy, (item) => item.cx])) {
    const { cx, cy } = point;
    const width = labelWidth(point.text);
    const candidates: TLabelSpot[] = [
      { x: cx + 11, y: cy + 4, anchor: "start" },
      { x: cx - 11, y: cy + 4, anchor: "end" },
      { x: cx, y: cy - 11, anchor: "middle" },
      { x: cx, y: cy + 20, anchor: "middle" },
      { x: cx + 9, y: cy - 9, anchor: "start" },
      { x: cx + 9, y: cy + 17, anchor: "start" },
      { x: cx - 9, y: cy - 9, anchor: "end" },
      { x: cx - 9, y: cy + 17, anchor: "end" },
    ];
    let best = candidates[0];
    let bestCost = Number.POSITIVE_INFINITY;
    for (const candidate of candidates) {
      const box = labelBox(candidate, width);
      const outside =
        Math.max(0, bounds.x1 - box.x1) +
        Math.max(0, box.x2 - bounds.x2) +
        Math.max(0, bounds.y1 - box.y1) +
        Math.max(0, box.y2 - bounds.y2);
      const cost = taken.reduce((sum, other) => sum + overlap(box, other), 0) + outside * 1000;
      if (cost < bestCost) {
        best = candidate;
        bestCost = cost;
      }
      if (cost === 0) break;
    }
    result[point.id] = best;
    taken.push(labelBox(best, width));
  }
  return result;
};

export function WhereToFocus(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const rows = tracked(props.data.projects).slice(0, 10);
  const width = 600;
  const height = 300;
  const left = 40;
  const maxScope = Math.max(...rows.map((row) => row.total), 1);
  // scope on a square-root scale, so small and large projects both read; the dots keep clear of the edges
  const sy = (scope: number) => height - 18 - (Math.sqrt(scope) / Math.sqrt(maxScope)) * (height - 46);
  const sx = (delivered: number) => left + 10 + (delivered / 100) * (width - left - 30);
  const average = rows.length
    ? Math.round(rows.reduce((sum, row) => sum + percent(row.completed, row.total), 0) / rows.length)
    : 0;
  const scopes = sortBy(rows.map((row) => row.total));
  const medianScope = scopes.length ? scopes[Math.floor(scopes.length / 2)] : 0;
  const splitX = sx(average);
  const splitY = sy(medianScope);
  const ticks = [10, 50, 150, 500].filter((tick) => tick <= maxScope * 1.1);
  const behind = rows.filter((row) => percent(row.completed, row.total) < average && row.total <= medianScope);
  // the quadrant captions sit in their corners; names keep off them
  const captionBoxes: TBox[] = [
    { x1: left, y1: 6, x2: left + 110, y2: 26 },
    { x1: width - 120, y1: 6, x2: width, y2: 26 },
    { x1: left, y1: height - 26, x2: left + 110, y2: height - 4 },
    { x1: width - 120, y1: height - 26, x2: width, y2: height - 4 },
  ];
  const dots = rows.map((row) => ({
    id: row.id,
    cx: sx(percent(row.completed, row.total)),
    cy: sy(row.total),
    text: labelText(row.name),
  }));
  const spots = placeLabels(dots, { x1: left, y1: 0, x2: width, y2: height }, captionBoxes);
  return (
    <WidgetCard title="Where to focus" meta={`Scope against delivery, ${plural(rows.length, "tracked project")}`}>
      {rows.length === 0 ? (
        <p className="pd-muted text-14">No active project to compare yet.</p>
      ) : (
        <>
          <svg
            viewBox={`0 0 ${width} ${height + 28}`}
            className="w-full"
            role="img"
            aria-label="Projects by scope and delivery"
          >
            {/* the four quadrants */}
            {[
              { x: left, y: 0, w: splitX - left - 2, h: splitY - 2, label: "Large and behind", align: "start" },
              { x: splitX + 2, y: 0, w: width - splitX - 2, h: splitY - 2, label: "Large and moving", align: "end" },
              {
                x: left,
                y: splitY + 2,
                w: splitX - left - 2,
                h: height - splitY - 2,
                label: "Small and behind",
                align: "start",
              },
              {
                x: splitX + 2,
                y: splitY + 2,
                w: width - splitX - 2,
                h: height - splitY - 2,
                label: "Small and moving",
                align: "end",
              },
            ].map((quadrant, index) => (
              <g key={quadrant.label}>
                <rect
                  x={quadrant.x}
                  y={quadrant.y}
                  width={Math.max(quadrant.w, 0)}
                  height={Math.max(quadrant.h, 0)}
                  rx={8}
                  fill="var(--pd-quadrant)"
                />
                <text
                  x={quadrant.align === "start" ? quadrant.x + 10 : quadrant.x + quadrant.w - 10}
                  y={index < 2 ? quadrant.y + 20 : quadrant.y + quadrant.h - 12}
                  fontSize="11"
                  textAnchor={quadrant.align}
                  fill="var(--pd-faint)"
                >
                  {quadrant.label}
                </text>
              </g>
            ))}
            {ticks.map((tick) => (
              <text key={tick} x={left - 8} y={sy(tick) + 4} fontSize="11" textAnchor="end" fill="var(--pd-faint)">
                {tick}
              </text>
            ))}
            {[0, average, 40, 60, 80]
              .filter(
                (tick, index, all) => all.indexOf(tick) === index && (tick === average || Math.abs(tick - average) > 12)
              )
              .map((tick) => (
                <text
                  key={tick}
                  x={sx(tick)}
                  y={height + 20}
                  fontSize="11"
                  textAnchor="middle"
                  fill={tick === average ? "var(--pd-text)" : "var(--pd-faint)"}
                  fontWeight={tick === average ? 600 : 400}
                >
                  {tick === average ? `Average ${tick}%` : `${tick}%`}
                </text>
              ))}
            {/* the dots first, then every name above them, so no dot covers a name */}
            {rows.map((row, index) => (
              <circle
                key={row.id}
                cx={dots[index].cx}
                cy={dots[index].cy}
                r={6}
                fill={row.overdue > 0 ? "var(--pd-off)" : "var(--pd-ink)"}
                stroke="var(--pd-quadrant)"
                strokeWidth={1.5}
                className="cursor-pointer"
                onClick={() => props.actions.openProject(row.id)}
              >
                <title>{`${row.name}: ${percent(row.completed, row.total)}% delivered, ${plural(row.total, "item")}`}</title>
              </circle>
            ))}
            {rows.map((row, index) => {
              const spot = spots[row.id];
              return (
                <text
                  key={row.id}
                  x={spot.x}
                  y={spot.y}
                  fontSize={LABEL_SIZE}
                  textAnchor={spot.anchor}
                  fill="var(--pd-text)"
                  fontWeight={500}
                  paintOrder="stroke"
                  stroke="var(--pd-quadrant)"
                  strokeWidth={3}
                  strokeLinejoin="round"
                  className="cursor-pointer"
                  onClick={() => props.actions.openProject(row.id)}
                >
                  {dots[index].text}
                </text>
              );
            })}
          </svg>
          <div className="pd-muted mt-4 flex flex-wrap gap-6 text-12">
            <span className="flex items-center gap-2">
              <Dot color="var(--pd-off)" /> Has overdue items
            </span>
            <span className="flex items-center gap-2">
              <Dot color="var(--pd-ink)" /> No overdue items
            </span>
          </div>
          <p className="pd-muted mt-4 text-14 leading-6">
            {behind.length > 0
              ? `${behind.map((row) => row.name).join(" and ")} ${behind.length === 1 ? "is" : "are"} small but behind. `
              : "No small project is behind the average. "}
            Scope uses a square-root scale.
          </p>
        </>
      )}
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- delivery race (three-quarter rings)

export function DeliveryRace(props: { data: TPortfolioOverview }) {
  const delivered = (row: TPortfolioProject) => percent(row.completed, row.total);
  const rows = orderBy(tracked(props.data.projects), [delivered], ["desc"]).slice(0, 8);
  const size = 300;
  const center = size / 2;
  const ringWidth = 9;
  const gap = 5;
  const outer = center - 6;
  // a ring is three quarters of a circle, opening at the top left (from 12 o'clock round to 9 o'clock)
  const arc = (radius: number, fraction: number) => {
    const sweep = 270 * fraction;
    if (sweep <= 0) return "";
    const start = -90;
    const end = start + sweep;
    const toXY = (angle: number) => {
      const rad = (angle * Math.PI) / 180;
      return [center + radius * Math.cos(rad), center + radius * Math.sin(rad)];
    };
    const [x1, y1] = toXY(start);
    const [x2, y2] = toXY(end);
    return `M ${x1} ${y1} A ${radius} ${radius} 0 ${sweep > 180 ? 1 : 0} 1 ${x2} ${y2}`;
  };
  const best = rows[0] ? delivered(rows[0]) : 0;

  return (
    <WidgetCard title="Delivery race" meta="Share of each project delivered">
      {rows.length === 0 ? (
        <p className="pd-muted text-14">No active project yet.</p>
      ) : (
        <>
          <div className="relative mx-auto w-full max-w-[300px]">
            <svg
              viewBox={`0 0 ${size} ${size}`}
              className="w-full"
              role="img"
              aria-label="Share of each project delivered"
            >
              {rows.map((row, index) => {
                const radius = outer - index * (ringWidth + gap);
                return (
                  <g key={row.id}>
                    <path
                      d={arc(radius, 1)}
                      fill="none"
                      stroke="var(--pd-track)"
                      strokeWidth={ringWidth}
                      strokeLinecap="butt"
                    />
                    <path
                      d={arc(radius, delivered(row) / 100)}
                      fill="none"
                      stroke={index === 0 ? "var(--pd-brand)" : "var(--pd-ink)"}
                      strokeWidth={ringWidth}
                    />
                  </g>
                );
              })}
            </svg>
            {/* the names, in the open quarter at the top left */}
            <div className="absolute top-[6px] right-1/2 mr-2 space-y-[0px] text-right text-11 leading-[14px]">
              {rows.map((row, index) => (
                <p
                  key={row.id}
                  className={index === 0 ? "font-semibold" : "pd-muted"}
                  style={{ height: ringWidth + gap }}
                >
                  <span className="whitespace-nowrap">
                    {row.name.length > 16 ? shortName(row) : row.name} {delivered(row)}%
                  </span>
                </p>
              ))}
            </div>
          </div>
          <p className="pd-muted mt-6 text-14 leading-6">
            A full three-quarter ring is 100% delivered.{" "}
            {best >= 100
              ? "A tracked project has delivered everything."
              : `No tracked project is past ${Math.floor(best / 10) * 10 || best}% yet.`}
          </p>
        </>
      )}
    </WidgetCard>
  );
}
