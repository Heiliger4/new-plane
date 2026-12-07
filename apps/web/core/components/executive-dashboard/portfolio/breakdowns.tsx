import { useState } from "react";
import { orderBy } from "lodash-es";
// services
import type { TPortfolioOverview } from "@/services/executive-dashboard.service";
// local
import type { TPortfolioActions } from "./types";
import { Dot, WidgetCard, percent, plural } from "./shared";

// ---------------------------------------------------------------- overdue aging

export function OverdueAging(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { total, buckets } = props.data.overdue;
  const bars = [
    { label: "Under a week", value: buckets.under_week, color: "var(--pd-age-1)" },
    { label: "1 to 4 weeks", value: buckets.weeks, color: "var(--pd-age-2)" },
    { label: "Over a month", value: buckets.over_month, color: "var(--pd-age-3)" },
  ];
  const max = Math.max(...bars.map((bar) => bar.value), 1);
  const recoverable = buckets.under_week + buckets.weeks;
  return (
    <WidgetCard title="Overdue aging" meta={`${plural(total, "item")} past due`}>
      <button type="button" onClick={props.actions.openOverdue} className="block w-full text-left">
        <div className="flex h-[156px] items-end gap-6 border-b px-2" style={{ borderColor: "var(--pd-track)" }}>
          {bars.map((bar) => (
            <div key={bar.label} className="flex flex-1 flex-col items-center justify-end gap-2">
              <span className="text-24 font-semibold">{bar.value}</span>
              <span
                className="w-full rounded-t-lg"
                style={{
                  height: `${Math.max((bar.value / max) * 110, bar.value > 0 ? 10 : 2)}px`,
                  backgroundColor: bar.color,
                }}
              />
            </div>
          ))}
        </div>
        <div className="mt-3 flex gap-6 px-2">
          {bars.map((bar) => (
            <span key={bar.label} className="pd-muted flex-1 text-center text-12">
              {bar.label}
            </span>
          ))}
        </div>
      </button>
      <p className="pd-muted mt-6 text-14 leading-6">
        {total === 0
          ? "Nothing is past its due date."
          : `${recoverable} of ${plural(total, "overdue item")} ${recoverable === 1 ? "is" : "are"} less than a month late, so they can still be recovered.`}
      </p>
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- on hold (a half donut)

export function OnHold(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { total, counts } = props.data.on_hold;
  const parts = [
    { label: "Third party", value: counts.third_party_on_hold, color: "var(--pd-gold)" },
    { label: "Parked", value: counts.parked, color: "var(--pd-grey)" },
    { label: "Internal", value: counts.internal_on_hold, color: "var(--pd-ink)" },
  ];
  const radius = 110;
  const stroke = 34;
  const cx = 140;
  const cy = 136;
  let angle = 180;
  const gapDegrees = total > 0 && parts.filter((part) => part.value > 0).length > 1 ? 1.5 : 0;
  const segment = (from: number, to: number) => {
    const point = (deg: number) => [
      cx + radius * Math.cos((deg * Math.PI) / 180),
      cy + radius * Math.sin((deg * Math.PI) / 180),
    ];
    const [x1, y1] = point(from);
    const [x2, y2] = point(to);
    return `M ${x1} ${y1} A ${radius} ${radius} 0 ${to - from > 180 ? 1 : 0} 1 ${x2} ${y2}`;
  };
  const third = counts.third_party_on_hold;
  return (
    <WidgetCard title="On hold" meta={`${plural(total, "item")} paused`}>
      <button type="button" onClick={props.actions.openOnHold} className="mx-auto block w-full max-w-[280px]">
        <svg viewBox="0 0 280 150" className="w-full" role="img" aria-label="Paused work by reason">
          {total === 0 ? (
            <path d={segment(180, 360)} fill="none" stroke="var(--pd-track)" strokeWidth={stroke} />
          ) : (
            parts.map((part) => {
              if (part.value === 0) return null;
              const sweep = (part.value / total) * 180;
              const path = segment(angle + gapDegrees / 2, angle + sweep - gapDegrees / 2);
              angle += sweep;
              return <path key={part.label} d={path} fill="none" stroke={part.color} strokeWidth={stroke} />;
            })
          )}
          <text x={cx} y={cy - 18} textAnchor="middle" fontSize="40" fontWeight={600} fill="var(--pd-text)">
            {total}
          </text>
          <text x={cx} y={cy + 6} textAnchor="middle" fontSize="12" fill="var(--pd-faint)">
            items paused
          </text>
        </svg>
      </button>
      <div className="mt-4 flex flex-wrap justify-center gap-x-5 gap-y-1 text-12">
        {parts.map((part) => (
          <span key={part.label} className="flex items-center gap-1.5">
            <Dot color={part.color} size={7} />
            <span className="font-semibold">{part.value}</span>
            <span className="pd-muted">{part.label}</span>
          </span>
        ))}
      </div>
      <p className="pd-muted mt-6 text-14 leading-6">
        {total === 0
          ? "No work is paused."
          : third * 2 >= total
            ? "Most of the paused work is waiting on third parties, not on your teams."
            : third > 0
              ? `${percent(third, total)}% of the paused work is waiting on third parties, not on your teams.`
              : "None of the paused work is waiting on third parties."}
      </p>
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- teamspaces per project

export function Teamspaces(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const rows = orderBy(
    props.data.projects.filter((row) => row.teamspaces > 0),
    [(row) => row.teamspaces],
    ["desc"]
  );
  const total = rows.reduce((sum, row) => sum + row.teamspaces, 0);
  const shown = rows.slice(0, 5);
  const max = Math.max(...shown.map((row) => row.teamspaces), 1);
  const top = shown[0];
  return (
    <WidgetCard title="Teamspaces" meta={`${total} across ${plural(rows.length, "project")}`}>
      {shown.length === 0 ? (
        <p className="pd-muted text-14">No project has a teamspace yet.</p>
      ) : (
        <>
          <div className="space-y-5">
            {shown.map((row, index) => (
              <button
                key={row.id}
                type="button"
                onClick={() => props.actions.openProject(row.id)}
                className="flex w-full items-center gap-3 text-left"
              >
                <span className="w-28 flex-shrink-0 truncate text-12">{row.name}</span>
                <span className="relative flex h-4 flex-1 items-center">
                  <span className="absolute inset-x-0 h-px" style={{ backgroundColor: "var(--pd-track)" }} />
                  <span
                    className="relative h-px"
                    style={{ width: `${(row.teamspaces / max) * 100}%`, backgroundColor: "var(--pd-track)" }}
                  />
                  <span
                    className="relative -ml-2 size-4 rounded-full"
                    style={{ backgroundColor: index === 0 ? "var(--pd-gold)" : "var(--pd-sand)" }}
                  />
                  <span className="relative ml-2 text-12 font-semibold">{row.teamspaces}</span>
                </span>
              </button>
            ))}
          </div>
          {top && total > 0 && (
            <p className="pd-muted mt-6 text-14 leading-6">
              {top.name} {rows.length === 1 ? "runs all" : `alone runs ${top.teamspaces}`} teamspaces
              {rows.length > 1 && top.teamspaces * 3 >= total ? ", more than a third of the total." : "."}
            </p>
          )}
        </>
      )}
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- workforce (a dot per employee)

export function Workforce(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { people } = props.data;
  // one dot per person, up to 300 (a bigger workspace scales down)
  const dots = Math.min(people.total, 300);
  const active = people.total > 0 ? Math.round((people.contributing / people.total) * dots) : 0;
  const idle = people.total - people.contributing;
  const share = percent(people.contributing, people.total);
  return (
    <WidgetCard title="Workforce" meta={plural(people.total, "employee")}>
      <div className="flex flex-wrap items-baseline gap-x-8 gap-y-2">
        <span className="flex items-baseline gap-2">
          <Dot color="var(--pd-gold)" />
          <span className="text-24 font-semibold">{people.contributing}</span>
          <span className="pd-muted text-14">contributing now</span>
        </span>
        <span className="flex items-baseline gap-2">
          <Dot color="var(--pd-track)" />
          <span className="text-24 font-semibold">{idle}</span>
          <span className="pd-muted text-14">not on active work</span>
        </span>
      </div>
      <div
        className="mt-6 grid gap-[7px]"
        style={{ gridTemplateColumns: "repeat(29, minmax(0, 8px))" }}
        aria-hidden="true"
      >
        {Array.from({ length: dots }, (_, index) => (
          <span
            // oxlint-disable-next-line react/no-array-index-key
            key={index}
            className="size-2 rounded-full"
            style={{ backgroundColor: index < active ? "var(--pd-gold)" : "var(--pd-track)" }}
          />
        ))}
      </div>
      <button
        type="button"
        onClick={props.actions.openPeople}
        className="mt-6 flex flex-wrap gap-x-10 gap-y-3 text-left"
      >
        {[
          { value: people.developers, label: "Developers" },
          { value: people.directors, label: "Directors" },
          { value: people.ctos, label: "Chiefs and CTOs" },
          { value: people.team_leads, label: "Team leads" },
        ].map((level) => (
          <span key={level.label}>
            <span className="text-15 block font-semibold">{level.value}</span>
            <span className="pd-faint text-12">{level.label}</span>
          </span>
        ))}
      </button>
      <p className="pd-muted mt-6 text-14 leading-6">
        {people.total === 0
          ? "Nobody works here yet."
          : share < 25
            ? "Fewer than 1 in 4 employees has active work this cycle."
            : share < 50
              ? "Fewer than half of the employees have active work this cycle."
              : `${share}% of the employees have active work this cycle.`}
      </p>
    </WidgetCard>
  );
}

// ---------------------------------------------------------------- allocation (people per project)

export function Allocation(props: { data: TPortfolioOverview; actions: TPortfolioActions }) {
  const { projects, people } = props.data;
  const rows = orderBy(
    projects.filter((row) => row.people > 0),
    [(row) => row.people],
    ["desc"]
  );
  const seats = rows.reduce((sum, row) => sum + row.people, 0);
  // the first 11; "and N more projects" opens the rest in place
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? rows : rows.slice(0, 11);
  const max = Math.max(...shown.map((row) => row.people), 1);
  const ratio = people.total > 0 ? seats / people.total : 0;
  return (
    <WidgetCard title="Allocation" meta={`${seats} project seats for ${plural(people.total, "person", "people")}`}>
      <div className="space-y-2">
        {shown.map((row, index) => (
          <button
            key={row.id}
            type="button"
            onClick={() => props.actions.openProject(row.id)}
            className="flex w-full items-center gap-4 text-left"
          >
            <span className="w-40 flex-shrink-0 truncate text-12">{row.name}</span>
            <span className="h-4 flex-1">
              <span
                className="block h-full rounded-[4px]"
                style={{
                  width: `${(row.people / max) * 100}%`,
                  backgroundColor: index === 0 ? "var(--pd-gold)" : "var(--pd-sand)",
                }}
              />
            </span>
            <span className="w-8 text-right text-12 font-semibold">{row.people}</span>
          </button>
        ))}
      </div>
      {rows.length > 11 && (
        <button
          type="button"
          onClick={() => setShowAll((value) => !value)}
          aria-expanded={showAll}
          className="pd-faint mt-3 text-12 underline-offset-2 hover:underline"
        >
          {showAll ? "Show fewer" : `and ${plural(rows.length - shown.length, "more project")}`}
        </button>
      )}
      <p className="pd-muted mt-6 text-14 leading-6">
        {ratio >= 1.5
          ? `Team sizes add up to ${ratio >= 1.9 ? "nearly twice" : `${ratio.toFixed(1)} times`} the headcount, so most people are split across two or more projects.`
          : ratio > 1
            ? "Some people are split across two or more projects."
            : "Most people work on one project."}
      </p>
    </WidgetCard>
  );
}
