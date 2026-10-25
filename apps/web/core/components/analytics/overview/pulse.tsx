import { Fragment, useMemo, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { CalendarDays, Flame, TrendingDown, TrendingUp, Trophy } from "lucide-react";
// plane imports
import { API_BASE_URL } from "@plane/constants";
import { Avatar, Loader } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useAnalytics } from "@/hooks/store/use-analytics";
import { useMember } from "@/hooks/store/use-member";
// services
import { APIService } from "@/services/api.service";
// local imports
import AnalyticsSectionWrapper from "../analytics-section-wrapper";
import { BRAND, rgb } from "@/components/branding/eaglelion";

type TPulse = {
  totals: { total: number; completed: number; in_progress: number; not_started: number; overdue: number };
  daily: { date: string; completed: number; created: number }[];
  streak: number;
  busiest_weekday: string | null;
  by_weekday: { day: string; completed: number }[];
  open_by_priority: { priority: string; count: number }[];
  top_finishers: { member_id: string; completed: number }[];
  completed_last_7_days: number;
  completed_previous_7_days: number;
};

class PulseService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  fetchPulse(workspaceSlug: string, projectIds: string[]): Promise<TPulse> {
    return this.get(`/api/workspaces/${workspaceSlug}/analytics/pulse/`, {
      params: projectIds.length ? { project_ids: projectIds.join(",") } : {},
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}

const pulseService = new PulseService();

const PRIORITY_COLORS: Record<string, string> = {
  urgent: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#38bdf8",
  none: "#64748b",
};

/** How much of the work is done, as a ring. */
function CompletionRing(props: { totals: TPulse["totals"] }) {
  const { totals } = props;
  const size = 168;
  const stroke = 14;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const share = totals.total ? totals.completed / totals.total : 0;
  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row lg:flex-col xl:flex-row">
      <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <defs>
            <linearGradient id="pulse-ring" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor={rgb(BRAND.maroon)} />
              <stop offset="100%" stopColor={rgb(BRAND.gold)} />
            </linearGradient>
          </defs>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            strokeWidth={stroke}
            stroke="var(--border-color-subtle)"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            strokeWidth={stroke}
            stroke="url(#pulse-ring)"
            strokeLinecap="round"
            strokeDasharray={`${share * circumference} ${circumference}`}
            className="transition-[stroke-dasharray] duration-1000"
          />
        </svg>
        <span className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-28 leading-none font-bold text-primary tabular-nums">{Math.round(share * 100)}%</span>
          <span className="mt-1 text-11 tracking-wide text-tertiary uppercase">done</span>
        </span>
      </div>
      <dl className="grid w-full max-w-[220px] grid-cols-2 gap-x-6 gap-y-3">
        {[
          { label: "Completed", value: totals.completed, tone: "text-success-primary" },
          { label: "In progress", value: totals.in_progress, tone: "text-accent-primary" },
          { label: "Not started", value: totals.not_started, tone: "text-secondary" },
          { label: "Overdue", value: totals.overdue, tone: totals.overdue ? "text-danger-primary" : "text-secondary" },
        ].map((item) => (
          <div key={item.label}>
            <dt className="text-11 text-tertiary">{item.label}</dt>
            <dd className={cn("text-18 font-semibold tabular-nums", item.tone)}>{item.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

const CELL = 11;
const GAP = 3;
const LABEL_WIDTH = 28;

/**
 * A compact, GitHub-style year: one small square per day, brighter the more work was finished (or created),
 * with the year's rhythm beside it: a bar per month and a few numbers.
 */
function ActivityCalendar(props: { daily: TPulse["daily"] }) {
  const { daily } = props;
  const [mode, setMode] = useState<"completed" | "created">("completed");

  const { weeks, months, max, total, monthly, stats } = useMemo(() => {
    // pad the start so each column is a Monday-to-Sunday week
    const firstWeekday = (new Date(`${daily[0]?.date}T00:00:00`).getDay() + 6) % 7;
    const cells: ((typeof daily)[number] | null)[] = [...Array<null>(firstWeekday).fill(null), ...daily];
    const columns: (typeof cells)[] = [];
    for (let index = 0; index < cells.length; index += 7) columns.push(cells.slice(index, index + 7));
    const labels: { index: number; label: string }[] = [];
    columns.forEach((column, index) => {
      const first = column.find(Boolean);
      if (!first) return;
      const date = new Date(`${first.date}T00:00:00`);
      if (date.getDate() <= 7) labels.push({ index, label: date.toLocaleDateString(undefined, { month: "short" }) });
    });

    // the last twelve calendar months
    const byMonth = new Map<string, number>();
    for (const day of daily) byMonth.set(day.date.slice(0, 7), (byMonth.get(day.date.slice(0, 7)) ?? 0) + day[mode]);
    const monthRows = [...byMonth.entries()].slice(-12).map(([key, count]) => ({
      key,
      count,
      label: new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" }),
      long: new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" }),
    }));

    let longest = 0;
    let run = 0;
    for (const day of daily) {
      run = day[mode] > 0 ? run + 1 : 0;
      longest = Math.max(longest, run);
    }
    const active = daily.filter((day) => day[mode] > 0).length;
    const best = daily.reduce<(typeof daily)[number] | null>(
      (top, day) => (day[mode] > 0 && (!top || day[mode] > top[mode]) ? day : top),
      null
    );
    return {
      weeks: columns,
      months: labels,
      max: Math.max(1, ...daily.map((day) => day[mode])),
      total: daily.reduce((sum, day) => sum + day[mode], 0),
      monthly: monthRows,
      stats: [
        { label: "Active days", value: String(active), detail: `of ${daily.length}` },
        { label: "Longest streak", value: String(longest), detail: longest === 1 ? "day" : "days" },
        {
          label: "Best day",
          value: best ? String(best[mode]) : "-",
          detail: best
            ? new Date(`${best.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" })
            : "",
        },
        {
          label: "Per week",
          value: (daily.reduce((sum, day) => sum + day[mode], 0) / 52).toFixed(1),
          detail: "on average",
        },
      ],
    };
  }, [daily, mode]);

  const level = (value: number) => (value === 0 ? 0 : Math.min(4, Math.ceil((value / max) * 4)));
  const color = mode === "completed" ? BRAND.rose : BRAND.gold;
  const fill = (lvl: number) => (lvl === 0 ? undefined : `rgba(${color},${0.2 + lvl * 0.2})`);
  const monthMax = Math.max(1, ...monthly.map((month) => month.count));
  const busiest = monthly.reduce<(typeof monthly)[number] | null>(
    (top, month) => (month.count > 0 && (!top || month.count > top.count) ? month : top),
    null
  );

  return (
    <div className="flex flex-col gap-6 xl:flex-row xl:items-stretch">
      {/* the calendar, compact like GitHub's */}
      <div className="min-w-0 overflow-x-auto">
        <div className="w-fit">
          <div
            className="grid"
            style={{
              gridTemplateColumns: `${LABEL_WIDTH}px repeat(${weeks.length}, ${CELL}px)`,
              gridAutoRows: `${CELL}px`,
              gap: GAP,
            }}
          >
            <span />
            {weeks.map((week, index) => (
              <span
                key={`label-${week.find(Boolean)?.date}`}
                className="text-10 leading-none whitespace-nowrap text-tertiary"
              >
                {months.find((month) => month.index === index)?.label ?? ""}
              </span>
            ))}
            {["mon", "tue", "wed", "thu", "fri", "sat", "sun"].map((weekday, dayIndex) => (
              <Fragment key={weekday}>
                <span className="text-10 leading-[11px] text-tertiary capitalize">
                  {["mon", "wed", "fri"].includes(weekday) ? weekday : ""}
                </span>
                {weeks.map((week) => {
                  const day = week[dayIndex];
                  if (!day) return <span key={`${weekday}-${week.find(Boolean)?.date}`} />;
                  const lvl = level(day[mode]);
                  return (
                    <span
                      key={day.date}
                      title={`${new Date(`${day.date}T00:00:00`).toDateString()}: ${day[mode]} ${mode}`}
                      className={cn(
                        "rounded-[2px] outline-1 -outline-offset-1 outline-white/5",
                        lvl === 0 && "bg-layer-2"
                      )}
                      style={{ background: fill(lvl) }}
                    />
                  );
                })}
              </Fragment>
            ))}
          </div>
          <div className="mt-2.5 flex items-center justify-between gap-4 text-11 text-tertiary">
            <span>
              <span className="font-semibold text-primary tabular-nums">{total}</span> {mode} in the last year
            </span>
            <span className="flex items-center gap-[3px]">
              Less
              {[0, 1, 2, 3, 4].map((lvl) => (
                <span
                  key={lvl}
                  className={cn("rounded-[2px]", lvl === 0 && "bg-layer-2")}
                  style={{ background: fill(lvl), width: CELL, height: CELL }}
                />
              ))}
              More
            </span>
          </div>
        </div>
      </div>

      <div className="hidden w-px bg-[var(--border-color-subtle)] xl:block" />

      {/* the year's rhythm: a bar per month, then a few numbers */}
      <div className="flex min-w-0 flex-1 flex-col justify-between gap-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-11 tracking-wide text-tertiary uppercase">Busiest month</p>
            <p className="mt-0.5 text-14 font-semibold text-primary">
              {busiest ? busiest.long : "Nothing yet"}
              {busiest && (
                <span className="font-normal ml-1.5 text-12 text-tertiary">
                  {busiest.count} {mode}
                </span>
              )}
            </p>
          </div>
          <div className="flex flex-shrink-0 rounded-lg bg-layer-1 p-0.5 text-12">
            {(["completed", "created"] as const).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setMode(key)}
                className={cn(
                  "rounded-md px-2.5 py-1 capitalize transition-colors",
                  mode === key ? "bg-surface-1 font-medium text-primary shadow-raised-100" : "text-tertiary"
                )}
              >
                {key}
              </button>
            ))}
          </div>
        </div>
        <div className="flex h-16 items-end gap-1">
          {monthly.map((month) => (
            <div key={month.key} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1">
              <div
                title={`${month.long}: ${month.count} ${mode}`}
                className="w-full rounded-[3px] transition-all"
                style={{
                  height: `${Math.max(6, (month.count / monthMax) * 100)}%`,
                  background:
                    month.count === 0
                      ? "var(--background-color-layer-2, rgba(127,127,127,0.15))"
                      : `rgba(${color},${month.key === busiest?.key ? 0.95 : 0.45})`,
                }}
              />
              <span className="text-[9px] leading-none text-tertiary">{month.label.charAt(0)}</span>
            </div>
          ))}
        </div>
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {stats.map((item) => (
            <div key={item.label} className="min-w-0 rounded-lg bg-layer-1 px-2.5 py-1.5">
              <dt className="text-10 tracking-wide text-tertiary uppercase">{item.label}</dt>
              <dd className="mt-0.5 flex items-baseline gap-1">
                <span className="text-16 font-bold text-primary tabular-nums">{item.value}</span>
                <span className="truncate text-11 text-tertiary">{item.detail}</span>
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

function Highlight(props: { icon: typeof Flame; tone: string; title: string; detail: string }) {
  const { icon: Icon, tone, title, detail } = props;
  return (
    <div className="flex items-center gap-3 rounded-xl border border-subtle bg-layer-1 px-4 py-3">
      <span
        className="grid h-9 w-9 flex-shrink-0 place-items-center rounded-lg"
        style={{ background: tone.replace("rgb(", "rgba(").replace(")", ",0.14)") }}
      >
        <Icon className="h-4 w-4" style={{ color: tone }} />
      </span>
      <div className="min-w-0">
        <p className="truncate text-14 font-semibold text-primary">{title}</p>
        <p className="truncate text-12 text-tertiary">{detail}</p>
      </div>
    </div>
  );
}

const TopFinishers = observer(function TopFinishers(props: { rows: TPulse["top_finishers"] }) {
  const { rows } = props;
  const { getUserDetails } = useMember();
  const max = Math.max(1, ...rows.map((row) => row.completed));
  if (rows.length === 0) return <p className="py-6 text-center text-13 text-tertiary">Nothing finished lately.</p>;
  return (
    <ol className="space-y-3">
      {rows.map((row, index) => {
        const user = getUserDetails(row.member_id);
        return (
          <li key={row.member_id} className="flex items-center gap-3">
            <span className="w-4 text-12 font-semibold text-tertiary">{index + 1}</span>
            <Avatar src={getFileURL(user?.avatar_url ?? "")} name={user?.display_name} size="md" />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate text-13 font-medium text-primary">{user?.display_name ?? "Member"}</span>
                <span className="text-12 text-secondary tabular-nums">{row.completed}</span>
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-layer-2">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[rgb(160,58,67)] to-[rgb(201,162,39)]"
                  style={{ width: `${(row.completed / max) * 100}%` }}
                />
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
});

/**
 * The workspace pulse: how much is done, an activity calendar, a few highlights, open work by priority, the
 * weekly rhythm and who finished the most in the last 30 days.
 */
export const WorkspacePulse = observer(function WorkspacePulse() {
  const { workspaceSlug } = useParams();
  const { selectedProjects } = useAnalytics();
  const projectIds = selectedProjects ?? [];
  const { data, isLoading } = useSWR(
    workspaceSlug ? `ANALYTICS_PULSE_${workspaceSlug}_${projectIds.join(",")}` : null,
    () => pulseService.fetchPulse(workspaceSlug as string, projectIds),
    { revalidateOnFocus: false }
  );

  if (isLoading || !data)
    return (
      <Loader className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Loader.Item height="260px" />
        <Loader.Item height="260px" className="lg:col-span-2" />
      </Loader>
    );

  const change = data.completed_previous_7_days
    ? Math.round(((data.completed_last_7_days - data.completed_previous_7_days) / data.completed_previous_7_days) * 100)
    : null;
  const openTotal = data.open_by_priority.reduce((sum, row) => sum + row.count, 0);
  const weekdayMax = Math.max(1, ...data.by_weekday.map((row) => row.completed));

  return (
    <div className="flex flex-col gap-6">
      <AnalyticsSectionWrapper title="Activity">
        <ActivityCalendar daily={data.daily} />
      </AnalyticsSectionWrapper>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <AnalyticsSectionWrapper title="Where the work stands">
          <CompletionRing totals={data.totals} />
        </AnalyticsSectionWrapper>
        <div className="grid grid-cols-1 content-center gap-3">
          <Highlight
            icon={Flame}
            tone={rgb(BRAND.rust)}
            title={data.streak ? `${data.streak}-day streak` : "No streak yet"}
            detail={data.streak ? "Days in a row with finished work" : "Finish something today to start one"}
          />
          <Highlight
            icon={change !== null && change < 0 ? TrendingDown : TrendingUp}
            tone={change !== null && change < 0 ? rgb(BRAND.rust) : rgb(BRAND.gold)}
            title={`${data.completed_last_7_days} finished this week`}
            detail={
              change === null ? "Nothing to compare with last week" : `${change >= 0 ? "+" : ""}${change}% vs last week`
            }
          />
          <Highlight
            icon={CalendarDays}
            tone={rgb(BRAND.rose)}
            title={data.busiest_weekday ? `${data.busiest_weekday}s` : "No busiest day yet"}
            detail="The day the most work gets finished"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <AnalyticsSectionWrapper title="Open work by priority">
          <p className="mb-3 text-13 text-secondary">
            <span className="font-semibold text-primary tabular-nums">{openTotal}</span> open work items
          </p>
          <div className="flex h-3 overflow-hidden rounded-full bg-layer-2">
            {data.open_by_priority
              .filter((row) => row.count)
              .map((row) => (
                <span
                  key={row.priority}
                  title={`${row.priority}: ${row.count}`}
                  style={{
                    width: `${(row.count / Math.max(1, openTotal)) * 100}%`,
                    background: PRIORITY_COLORS[row.priority],
                  }}
                />
              ))}
          </div>
          <ul className="mt-4 space-y-2">
            {data.open_by_priority.map((row) => (
              <li key={row.priority} className="flex items-center gap-2 text-13">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: PRIORITY_COLORS[row.priority] }} />
                <span className="flex-1 text-secondary capitalize">
                  {row.priority === "none" ? "No priority" : row.priority}
                </span>
                <span className="font-semibold text-primary tabular-nums">{row.count}</span>
              </li>
            ))}
          </ul>
        </AnalyticsSectionWrapper>

        <AnalyticsSectionWrapper title="Weekly rhythm">
          <p className="mb-3 text-13 text-secondary">Work finished on each weekday, last 12 months</p>
          <div className="flex h-40 items-end gap-2">
            {data.by_weekday.map((row) => (
              <div key={row.day} className="flex h-full flex-1 flex-col items-center justify-end gap-1.5">
                <span className="text-11 text-tertiary tabular-nums">{row.completed || ""}</span>
                <div
                  className={cn(
                    "w-full rounded-t-md transition-all",
                    row.day === data.busiest_weekday
                      ? "bg-gradient-to-t from-[rgb(160,58,67)] to-[rgb(201,162,39)]"
                      : "bg-layer-3"
                  )}
                  style={{ height: `${Math.max(4, (row.completed / weekdayMax) * 100)}%` }}
                />
                <span className="text-11 text-tertiary">{row.day.slice(0, 3)}</span>
              </div>
            ))}
          </div>
        </AnalyticsSectionWrapper>

        <AnalyticsSectionWrapper
          title="Top finishers"
          actions={
            <span className="flex items-center gap-1 text-11 text-tertiary">
              <Trophy className="h-3 w-3" /> last 30 days
            </span>
          }
        >
          <TopFinishers rows={data.top_finishers} />
        </AnalyticsSectionWrapper>
      </div>
    </div>
  );
});
