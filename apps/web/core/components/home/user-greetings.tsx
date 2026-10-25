import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Bell, CheckCircle2, CircleDot, PenLine } from "lucide-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { IUser } from "@plane/types";
// components
import { BRAND, rgb } from "@/components/branding/eaglelion";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
// services
import userService from "@/services/user.service";

export interface IUserGreetingsView {
  user: IUser;
  workspaceSlug?: string;
}

type TPhase = "dawn" | "day" | "dusk" | "night";

/**
 * A dark, quiet panel; only a faint glow in the corner and the accent shift with the time of day.
 * glow is an "r,g,b" triple.
 */
const SKIES: Record<TPhase, { glow: string; accent: string; tagline: string; stars: boolean }> = {
  // Eaglelion colours through the day: gold in the morning, maroon by day, rust at dusk, wine at night
  dawn: { glow: BRAND.gold, accent: rgb(BRAND.gold), tagline: "A fresh start. Make it count.", stars: false },
  day: { glow: BRAND.maroon, accent: rgb(BRAND.rose), tagline: "Prime time for deep work.", stars: false },
  dusk: { glow: BRAND.rust, accent: rgb(BRAND.sand), tagline: "Time to wrap up strong.", stars: true },
  night: { glow: BRAND.wine, accent: rgb(BRAND.rose), tagline: "Burning the midnight oil?", stars: true },
};

const STARS = Array.from({ length: 28 }, (_, index) => ({
  left: `${(index * 41) % 100}%`,
  top: `${(index * 29) % 90}%`,
  delay: `${(index % 6) * 0.6}s`,
  size: index % 4 === 0 ? 3 : 2,
}));

const phaseOf = (hour: number): TPhase =>
  hour >= 5 && hour < 8 ? "dawn" : hour >= 8 && hour < 17 ? "day" : hour >= 17 && hour < 21 ? "dusk" : "night";

/** Ticks every second, in the given timezone (the browser's when there is none). */
const useClock = (timeZone: string | undefined) => {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", {
      timeZone,
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      weekday: "long",
      month: "long",
      day: "numeric",
    })
      .formatToParts(now)
      .map((part) => [part.type, part.value])
  ) as Record<string, string>;
  const hour = Number(parts.hour) % 24;
  return {
    hour,
    minute: Number(parts.minute),
    hh: String(hour).padStart(2, "0"),
    mm: parts.minute,
    ss: parts.second,
    dateLine: `${parts.weekday}, ${parts.month} ${parts.day}`,
  };
};

/** The sun (06:00 to 18:00) or the moon (18:00 to 06:00) travelling across an arc. */
function SkyArc(props: { hour: number; minute: number; accent: string }) {
  const minutes = props.hour * 60 + props.minute;
  const isSun = minutes >= 360 && minutes < 1080;
  const progress = isSun ? (minutes - 360) / 720 : ((minutes - 1080 + 1440) % 1440) / 720;
  const angle = Math.PI * (1 - progress);
  const cx = 160 + 130 * Math.cos(angle);
  const cy = 150 - 130 * Math.sin(angle);
  return (
    <svg viewBox="0 0 320 170" className="h-auto w-full max-w-[320px] text-tertiary" aria-hidden>
      <defs>
        <radialGradient id="home-sky-body">
          <stop offset="0%" stopColor={isSun ? "#fff7ed" : "#f8fafc"} />
          <stop offset="60%" stopColor={isSun ? "#fde68a" : "#e2e8f0"} />
          <stop offset="100%" stopColor={isSun ? "#f59e0b" : "#94a3b8"} stopOpacity="0" />
        </radialGradient>
      </defs>
      <path
        d="M 30 150 A 130 130 0 0 1 290 150"
        fill="none"
        stroke="currentColor"
        strokeOpacity="0.45"
        strokeDasharray="3 6"
      />
      <path
        d="M 30 150 A 130 130 0 0 1 290 150"
        fill="none"
        stroke={props.accent}
        strokeOpacity="0.85"
        strokeWidth="2"
        pathLength={1}
        strokeDasharray={`${progress} 1`}
      />
      <line x1="10" y1="150" x2="310" y2="150" stroke="currentColor" strokeOpacity="0.35" />
      <circle cx={cx} cy={cy} r="26" fill="url(#home-sky-body)" />
      <circle cx={cx} cy={cy} r="9" fill={isSun ? "#fffbeb" : "#f1f5f9"} />
      <text x="30" y="166" fill="currentColor" fontSize="10" textAnchor="middle">
        {isSun ? "06:00" : "18:00"}
      </text>
      <text x="290" y="166" fill="currentColor" fontSize="10" textAnchor="middle">
        {isSun ? "18:00" : "06:00"}
      </text>
    </svg>
  );
}

/**
 * The top of the home page: a dark panel lit faintly by the time of day, a live clock (in the workspace's timezone)
 * with the sun or moon on its way across, a greeting, and the person's own work at a glance.
 */
export const UserGreetingsView = observer(function UserGreetingsView(props: IUserGreetingsView) {
  const { user, workspaceSlug } = props;
  const { t } = useTranslation();
  const { getWorkspaceBySlug } = useWorkspace();
  // everyone in the workspace sees the workspace's time (set by admins in Settings > General)
  const workspaceTimezone = workspaceSlug ? getWorkspaceBySlug(workspaceSlug)?.timezone : undefined;
  const clock = useClock(workspaceTimezone || user?.user_timezone || undefined);
  const phase = phaseOf(clock.hour);
  const sky = SKIES[phase];
  const greeting = clock.hour < 12 ? "morning" : clock.hour < 18 ? "afternoon" : "evening";

  const { data: stats } = useSWR(
    workspaceSlug && user?.id ? `HOME_USER_STATS_${workspaceSlug}_${user.id}` : null,
    () => userService.getUserProfileData(workspaceSlug as string, user.id),
    { revalidateOnFocus: false }
  );
  const profileHref = workspaceSlug ? `/${workspaceSlug}/profile/${user.id}` : undefined;
  const glance = stats
    ? [
        { label: "open", value: stats.pending_issues, icon: CircleDot },
        { label: "done", value: stats.completed_issues, icon: CheckCircle2 },
        { label: "created", value: stats.created_issues, icon: PenLine },
        { label: "watching", value: stats.subscribed_issues, icon: Bell },
      ]
    : [];

  return (
    <section
      className="relative isolate mt-6 mb-8 w-full flex-shrink-0 overflow-hidden rounded-3xl border border-subtle bg-layer-1 px-6 py-7 text-primary md:px-10 md:py-9"
      style={{
        backgroundImage: `radial-gradient(ellipse 60% 90% at 100% 0%, rgba(${sky.glow},0.14), transparent 70%)`,
      }}
    >
      <style>
        {
          "@keyframes home-twinkle { 0%,100% { opacity: .2 } 50% { opacity: 1 } } @keyframes home-blink { 0%,100% { opacity: 1 } 50% { opacity: .25 } }"
        }
      </style>
      {sky.stars &&
        STARS.map((star) => (
          <span
            key={`${star.left}-${star.top}`}
            className="pointer-events-none absolute rounded-full bg-[currentColor] text-tertiary"
            style={{
              left: star.left,
              top: star.top,
              width: star.size,
              height: star.size,
              animation: `home-twinkle 3s ${star.delay} ease-in-out infinite`,
            }}
          />
        ))}

      <div className="flex flex-col gap-8 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0">
          <p className="text-12 font-semibold tracking-[0.2em] uppercase" style={{ color: sky.accent }}>
            {clock.dateLine}
          </p>
          <h2 className="font-black mt-2 text-[2.25rem] leading-[1.05] tracking-tight md:text-[3rem]">
            {t("good")} {t(greeting)}, {user?.first_name || user?.display_name}
          </h2>
          <p className="mt-2 text-14 text-secondary">{sky.tagline}</p>

          {glance.length > 0 && (
            <div className="mt-6 flex flex-wrap gap-2">
              {glance.map((item) => {
                const content = (
                  <>
                    <item.icon className="h-3.5 w-3.5 text-tertiary" />
                    <span className="text-14 font-bold text-primary tabular-nums">{item.value}</span>
                    <span className="text-12 text-tertiary">{item.label}</span>
                  </>
                );
                return profileHref ? (
                  <Link
                    key={item.label}
                    href={profileHref}
                    className="flex items-center gap-1.5 rounded-full border border-subtle bg-surface-1 px-3 py-1.5 transition-colors hover:border-strong hover:bg-layer-2"
                  >
                    {content}
                  </Link>
                ) : (
                  <span
                    key={item.label}
                    className="flex items-center gap-1.5 rounded-full border border-subtle bg-surface-1 px-3 py-1.5"
                  >
                    {content}
                  </span>
                );
              })}
            </div>
          )}
        </div>

        <div className="flex flex-shrink-0 flex-col items-center md:items-end">
          <SkyArc hour={clock.hour} minute={clock.minute} accent={sky.accent} />
          <p className="font-black -mt-6 flex items-baseline tabular-nums">
            <span className="text-[3.5rem] leading-none tracking-tight md:text-[4.5rem]">{clock.hh}</span>
            <span
              className="text-[3.5rem] leading-none md:text-[4.5rem]"
              style={{ animation: "home-blink 2s infinite", color: sky.accent }}
            >
              :
            </span>
            <span className="text-[3.5rem] leading-none tracking-tight md:text-[4.5rem]">{clock.mm}</span>
            <span className="ml-2 text-18 font-semibold text-tertiary">{clock.ss}</span>
          </p>
        </div>
      </div>
    </section>
  );
});
