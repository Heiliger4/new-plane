import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ChevronLeft, ChevronRight, Crown, Pause, Play, Trophy } from "lucide-react";
// plane imports
import type { IKPIAwardRow } from "@plane/types";
import { Avatar } from "@plane/ui";
import { cn, getFileURL } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { usePerformance } from "@/hooks/store/use-performance";
// components
import { BRAND, rgb } from "@/components/branding/eaglelion";
// services
import { kpiFrameworkService } from "@/services/kpi-framework.service";
// local imports
import { formatMonth } from "../utils";

type Props = {
  workspaceSlug: string;
};

const REFRESH_INTERVAL = 60000;

const usePrefersReducedMotion = () => {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(query.matches);
    const listener = (event: MediaQueryListEvent) => setReduced(event.matches);
    query.addEventListener("change", listener);
    return () => query.removeEventListener("change", listener);
  }, []);
  return reduced;
};

const SLIDE_INTERVAL = 9000;

const scoreLabel = (score: string | null) => (score === null ? null : `${Math.round(Number(score))}`);

/** Every teamspace gets its own light on the stage; it shifts as the slides change. */
const THEMES = [
  // each teamspace lit in an Eaglelion colour
  { glow: BRAND.maroon, deep: BRAND.wine, text: rgb(BRAND.rose) },
  { glow: BRAND.gold, deep: BRAND.bronze, text: rgb(BRAND.sand) },
  { glow: BRAND.rust, deep: BRAND.wine, text: rgb(BRAND.sand) },
  { glow: BRAND.rose, deep: BRAND.maroon, text: rgb(BRAND.rose) },
  { glow: BRAND.bronze, deep: BRAND.rust, text: rgb(BRAND.gold) },
];

// podium order (2nd, 1st, 3rd) with each step's height and metal
const PODIUM = [
  { rank: 2, height: 64, metal: "linear-gradient(180deg,#e2e8f0,#64748b)", ring: "#cbd5e1" },
  {
    rank: 1,
    height: 100,
    metal: `linear-gradient(180deg,${rgb(BRAND.sand)},${rgb(BRAND.gold)})`,
    ring: rgb(BRAND.gold),
  },
  {
    rank: 3,
    height: 44,
    metal: `linear-gradient(180deg,${rgb(BRAND.bronze)},${rgb(BRAND.rust)})`,
    ring: rgb(BRAND.bronze),
  },
];

const KEYFRAMES = `
@keyframes eom-progress { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes eom-drift-a { 0%,100% { transform: translate(0,0) scale(1); } 50% { transform: translate(8%,6%) scale(1.15); } }
@keyframes eom-drift-b { 0%,100% { transform: translate(0,0) scale(1.1); } 50% { transform: translate(-10%,-4%) scale(0.95); } }
@keyframes eom-enter { from { opacity: 0; transform: translateY(14px) scale(0.98); } to { opacity: 1; transform: none; } }
@keyframes eom-rise { from { transform: scaleY(0); } to { transform: scaleY(1); } }
@keyframes eom-float { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
@keyframes eom-twinkle { 0%,100% { opacity: .15; transform: scale(.6); } 50% { opacity: 1; transform: scale(1); } }
`;

// fixed so they don't jump around between renders
const STARS = Array.from({ length: 22 }, (_, index) => ({
  left: `${(index * 37) % 100}%`,
  top: `${(index * 53) % 100}%`,
  delay: `${(index % 7) * 0.5}s`,
  size: index % 3 === 0 ? 3 : 2,
}));

// where the award pictures sit on the stage, clear of the winner and the race
const AWARD_SLOTS = [
  { left: "44%", top: "14%", rotate: -12 },
  { left: "52%", top: "58%", rotate: 10 },
  { left: "3%", top: "62%", rotate: 8 },
  { left: "36%", top: "70%", rotate: -6 },
  { left: "56%", top: "22%", rotate: 14 },
  { left: "24%", top: "8%", rotate: -16 },
  { left: "48%", top: "80%", rotate: 6 },
  { left: "14%", top: "82%", rotate: -10 },
  { left: "40%", top: "40%", rotate: 12 },
  { left: "8%", top: "16%", rotate: 9 },
  { left: "60%", top: "86%", rotate: -14 },
  { left: "30%", top: "88%", rotate: 4 },
];

const useName = (memberId: string | undefined) => {
  const { getUserDetails } = useMember();
  const user = memberId ? getUserDetails(memberId) : undefined;
  return {
    user,
    full: user ? `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim() || user.display_name : "Member",
    short: user?.first_name || user?.display_name || "Member",
  };
};

/** Last month's winner, center stage. */
const Winner = observer(function Winner(props: {
  winner: IKPIAwardRow | null;
  teamName: string;
  month: string;
  theme: (typeof THEMES)[number];
  animate: boolean;
}) {
  const { winner, teamName, month, theme, animate } = props;
  const { user, full } = useName(winner?.member_id);

  if (!winner)
    return (
      <div className="flex flex-col items-start gap-3">
        <span className="grid h-24 w-24 place-items-center rounded-full border-2 border-dashed border-subtle">
          <Crown className="h-9 w-9 text-tertiary" />
        </span>
        <h4 className="text-28 font-bold tracking-tight text-primary">The {teamName} crown is up for grabs</h4>
        <p className="max-w-sm text-14 text-secondary">
          Nobody in {teamName} was scored for {formatMonth(month)}. The race on the right decides next month.
        </p>
      </div>
    );

  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-center">
      <div
        className="relative grid h-36 w-36 flex-shrink-0 place-items-center"
        style={animate ? { animation: "eom-float 5s ease-in-out infinite" } : undefined}
      >
        <span
          className={cn("absolute inset-0 rounded-full", animate && "animate-spin [animation-duration:10s]")}
          style={{
            background: `conic-gradient(from 0deg, ${rgb(BRAND.gold)}, rgb(${theme.glow}), ${rgb(BRAND.sand)}, rgb(${theme.glow}), ${rgb(BRAND.gold)})`,
            boxShadow: `0 0 60px rgba(${theme.glow},0.45)`,
          }}
        />
        <span className="absolute inset-[5px] rounded-full bg-surface-1" />
        <span className="relative">
          <Avatar src={getFileURL(user?.avatar_url ?? "")} name={user?.display_name} size={124} shape="circle" />
        </span>
        <span className="absolute -top-5 left-1/2 -translate-x-1/2 rotate-[-8deg] text-28 drop-shadow-lg" aria-hidden>
          👑
        </span>
      </div>
      <div className="min-w-0 text-center sm:text-left">
        <p className="text-12 font-semibold tracking-[0.2em] uppercase" style={{ color: theme.text }}>
          Employee of the Month · {formatMonth(month)}
        </p>
        <h4 className="font-black mt-1 truncate text-[2.5rem] leading-[1.05] tracking-tight text-primary">{full}</h4>
        <div className="mt-5 flex flex-wrap justify-center gap-6 sm:justify-start">
          {winner.score !== null && (
            <div>
              <p className="text-28 leading-none font-bold text-primary tabular-nums">{scoreLabel(winner.score)}</p>
              <p className="mt-1 text-11 tracking-wide text-tertiary uppercase">KPI score</p>
            </div>
          )}
          <div>
            <p className="text-28 leading-none font-bold text-primary tabular-nums">{winner.completed_count}</p>
            <p className="mt-1 text-11 tracking-wide text-tertiary uppercase">Tasks done</p>
          </div>
          <div>
            <p className="text-28 leading-none font-bold text-primary tabular-nums">{winner.difficulty_points}</p>
            <p className="mt-1 text-11 tracking-wide text-tertiary uppercase">Points</p>
          </div>
        </div>
      </div>
    </div>
  );
});

const PodiumStep = observer(function PodiumStep(props: {
  row: IKPIAwardRow | undefined;
  step: (typeof PODIUM)[number];
  order: number;
  animate: boolean;
}) {
  const { row, step, order, animate } = props;
  const { user, short } = useName(row?.member_id);
  return (
    <div className="flex min-w-0 flex-1 flex-col items-center justify-end">
      {row ? (
        <>
          <span className="rounded-full p-[3px]" style={{ background: step.ring }}>
            <span className="block rounded-full bg-surface-1 p-[2px]">
              <Avatar
                src={getFileURL(user?.avatar_url ?? "")}
                name={user?.display_name}
                size={step.rank === 1 ? 48 : 38}
                shape="circle"
              />
            </span>
          </span>
          <span className="mt-2 w-full truncate text-center text-13 font-semibold text-primary">{short}</span>
          <span className="text-11 text-tertiary tabular-nums">
            {row.score !== null ? `${scoreLabel(row.score)} KPI` : `${row.completed_count} done`}
          </span>
        </>
      ) : (
        <span className="mb-2 text-11 text-placeholder">open</span>
      )}
      <div
        className="font-black mt-2 grid w-full origin-bottom place-items-start justify-center rounded-t-xl pt-2 text-20 text-white/90"
        style={{
          height: step.height,
          background: row ? step.metal : "var(--background-color-layer-2, rgba(127,127,127,0.15))",
          animation: animate ? `eom-rise 700ms ${order * 120}ms cubic-bezier(0.22,1,0.36,1) both` : undefined,
        }}
      >
        {step.rank}
      </div>
    </div>
  );
});

/** This month's race: a podium for the top three, the chasers beside it. */
const Race = observer(function Race(props: { rows: IKPIAwardRow[]; month: string; animate: boolean }) {
  const { rows, month, animate } = props;
  const { getUserDetails } = useMember();
  const chasers = rows.slice(3);
  return (
    <div className="flex h-full flex-col rounded-3xl bg-surface-1/60 p-5 backdrop-blur-md">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-11 font-semibold tracking-[0.18em] text-tertiary uppercase">Live race</p>
          <h4 className="text-16 font-bold text-primary">Who takes {formatMonth(month).split(" ")[0]}?</h4>
        </div>
        <span className="relative flex h-2.5 w-2.5">
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-success-primary opacity-75" />
          <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-success-primary" />
        </span>
      </div>
      {rows.length === 0 ? (
        <div className="mt-4 grid flex-1 place-items-center px-4 text-center text-13 text-tertiary">
          No one has scored this month yet. The first finished task starts the race.
        </div>
      ) : (
        <>
          <div className="mt-5 flex items-end gap-2">
            {PODIUM.map((step, order) => (
              <PodiumStep key={step.rank} row={rows[step.rank - 1]} step={step} order={order} animate={animate} />
            ))}
          </div>
          {chasers.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {chasers.map((row, index) => {
                const user = getUserDetails(row.member_id);
                return (
                  <span
                    key={row.member_id}
                    className="flex items-center gap-2 rounded-full bg-layer-1 py-1 pr-3 pl-1 text-12 text-secondary"
                  >
                    <Avatar src={getFileURL(user?.avatar_url ?? "")} name={user?.display_name} size="sm" />
                    <span className="font-semibold text-tertiary">#{index + 4}</span>
                    {user?.first_name || user?.display_name}
                  </span>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
});

/**
 * Employee of the Month on the home page, as a full-width stage: one act per global teamspace (Frontend,
 * Backend...), each lit in its own colour, with last month's winner center stage and this month's race on a
 * podium. Acts change on their own until someone hovers, pauses or picks a team.
 */
export const EmployeeOfTheMonthMotionWidget = observer(function EmployeeOfTheMonthMotionWidget(props: Props) {
  const { workspaceSlug } = props;
  // store hooks
  const { spotlightMap, fetchSpotlight } = usePerformance();
  const { getUserDetails } = useMember();
  const spotlight = spotlightMap[workspaceSlug];
  const reducedMotion = usePrefersReducedMotion();
  const [active, setActive] = useState(0);
  const [isHovered, setIsHovered] = useState(false);
  const [isPaused, setIsPaused] = useState(false);

  useSWR(workspaceSlug ? `PERFORMANCE_SPOTLIGHT_${workspaceSlug}` : null, () => fetchSpotlight(workspaceSlug), {
    refreshInterval: REFRESH_INTERVAL,
    revalidateOnFocus: true,
  });
  const { data } = useSWR(
    workspaceSlug ? `KPI_EMPLOYEE_OF_THE_MONTH_HOME_${workspaceSlug}` : null,
    () => kpiFrameworkService.getEmployeeOfTheMonth(workspaceSlug),
    { refreshInterval: REFRESH_INTERVAL, revalidateOnFocus: true }
  );
  const slides = data?.results ?? [];
  const count = slides.length;
  const isRunning = !isHovered && !isPaused && !reducedMotion && count > 1;

  useEffect(() => {
    if (!isRunning) return;
    const timer = setTimeout(() => setActive((index) => (index + 1) % count), SLIDE_INTERVAL);
    return () => clearTimeout(timer);
  }, [active, isRunning, count]);

  if (!spotlight?.is_enabled || !data || count === 0) return null;
  const current = Math.min(active, count - 1);
  const slide = slides[current];
  const theme = THEMES[current % THEMES.length];
  const go = (index: number) => setActive((index + count) % count);
  const motion = !reducedMotion;

  return (
    <section
      className="relative mb-10 w-full flex-shrink-0 overflow-hidden rounded-3xl"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      aria-roledescription="carousel"
      aria-label="Employee of the Month"
    >
      <style>{KEYFRAMES}</style>

      {/* the stage: two drifting lights in the team's colour, a starfield and the team's name in the back */}
      <div className="pointer-events-none absolute inset-0" aria-hidden>
        <div
          className="absolute -top-1/3 -left-[10%] h-[140%] w-[60%] rounded-full blur-3xl transition-[background] duration-1000"
          style={{
            background: `radial-gradient(circle, rgba(${theme.glow},0.2), transparent 65%)`,
            animation: motion ? "eom-drift-a 14s ease-in-out infinite" : undefined,
          }}
        />
        <div
          className="absolute -right-[10%] -bottom-1/2 h-[140%] w-[55%] rounded-full blur-3xl transition-[background] duration-1000"
          style={{
            background: `radial-gradient(circle, rgba(${theme.deep},0.22), transparent 65%)`,
            animation: motion ? "eom-drift-b 18s ease-in-out infinite" : undefined,
          }}
        />
        {STARS.map((star) => (
          <span
            key={`${star.left}-${star.top}`}
            className="absolute rounded-full bg-white"
            style={{
              left: star.left,
              top: star.top,
              width: star.size,
              height: star.size,
              animation: motion ? `eom-twinkle 3.5s ${star.delay} ease-in-out infinite` : undefined,
              opacity: motion ? undefined : 0.3,
            }}
          />
        ))}
        {/* the award pictures from Settings, floating on the stage */}
        {spotlight.award_images.map((image, index) => {
          const slot = AWARD_SLOTS[index % AWARD_SLOTS.length];
          const src = image.display_url ? getFileURL(image.display_url) : undefined;
          if (!src) return null;
          return (
            <img
              key={image.id}
              src={src}
              alt=""
              className="absolute h-14 w-14 object-contain opacity-60 drop-shadow-lg"
              style={{
                left: slot.left,
                top: slot.top,
                transform: `rotate(${slot.rotate}deg)`,
                animation: motion ? `eom-float ${5 + index}s ${index * 0.7}s ease-in-out infinite` : undefined,
              }}
            />
          );
        })}
        <span
          key={`mark-${current}`}
          className="font-black tracking-tighter absolute right-6 -bottom-6 text-[9rem] leading-none whitespace-nowrap text-transparent uppercase select-none md:text-[12rem]"
          style={{
            WebkitTextStroke: `1px rgba(${theme.glow},0.25)`,
            animation: motion ? "eom-enter 900ms ease-out both" : undefined,
          }}
        >
          {slide.global_team.name}
        </span>
      </div>

      <div className="relative px-6 pt-6 pb-5 md:px-10 md:pt-8">
        {/* title and controls */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Trophy className="h-5 w-5" style={{ color: theme.text }} />
            <h3 className="text-16 font-bold tracking-tight text-primary">
              {data.is_provisional ? "Leading this month" : "Hall of fame"}
            </h3>
            <span className="text-13 text-tertiary">· one champion per teamspace</span>
          </div>
          {count > 1 && (
            <div className="flex items-center gap-1 rounded-full bg-surface-1/60 p-1 backdrop-blur">
              <button
                type="button"
                onClick={() => go(current - 1)}
                className="grid h-8 w-8 place-items-center rounded-full text-secondary hover:bg-layer-1 hover:text-primary"
                aria-label="Previous teamspace"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setIsPaused((prev) => !prev)}
                className="grid h-8 w-8 place-items-center rounded-full text-secondary hover:bg-layer-1 hover:text-primary"
                aria-label={isPaused ? "Play" : "Pause"}
              >
                {isPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => go(current + 1)}
                className="grid h-8 w-8 place-items-center rounded-full text-secondary hover:bg-layer-1 hover:text-primary"
                aria-label="Next teamspace"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>

        {/* the act */}
        <div
          key={slide.global_team.id}
          className="mt-8 grid grid-cols-1 items-center gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]"
          style={{ animation: motion ? "eom-enter 600ms cubic-bezier(0.22,1,0.36,1) both" : undefined }}
        >
          <Winner
            winner={slide.winner}
            teamName={slide.global_team.name}
            month={data.period_start}
            theme={theme}
            animate={motion}
          />
          <Race rows={slide.leaders} month={data.month} animate={motion} />
        </div>

        {/* the teams, each wearing its champion */}
        <div className="mt-8 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5" role="tablist">
          {slides.map((item, index) => {
            const isActive = index === current;
            const champion = item.winner ? getUserDetails(item.winner.member_id) : undefined;
            const itemTheme = THEMES[index % THEMES.length];
            return (
              <button
                key={item.global_team.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => go(index)}
                className={cn(
                  "relative flex items-center gap-2.5 overflow-hidden rounded-2xl px-3 py-2.5 text-left transition-all",
                  isActive ? "bg-surface-1/80 shadow-raised-200 backdrop-blur" : "bg-surface-1/30 hover:bg-surface-1/60"
                )}
                style={isActive ? { boxShadow: `inset 0 0 0 1px rgba(${itemTheme.glow},0.6)` } : undefined}
              >
                {champion ? (
                  <Avatar
                    src={getFileURL(champion.avatar_url ?? "")}
                    name={champion.display_name}
                    size="md"
                    shape="circle"
                  />
                ) : (
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-layer-2">
                    <Crown className="h-3 w-3 text-tertiary" />
                  </span>
                )}
                <span className="min-w-0">
                  <span
                    className="block truncate text-11 font-semibold tracking-wide uppercase"
                    style={{ color: isActive ? itemTheme.text : undefined }}
                  >
                    {item.global_team.name}
                  </span>
                  <span className="block truncate text-12 text-secondary">
                    {champion ? champion.first_name || champion.display_name : "No winner yet"}
                  </span>
                </span>
                {isActive && isRunning && (
                  <span
                    key={`${current}-progress`}
                    className="absolute inset-x-0 bottom-0 h-0.5 origin-left"
                    style={{
                      background: `rgb(${itemTheme.glow})`,
                      animation: `eom-progress ${SLIDE_INTERVAL}ms linear forwards`,
                    }}
                  />
                )}
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
});
