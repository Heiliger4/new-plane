import type { ComponentType, CSSProperties, ReactNode } from "react";
// assets
import eagleArt from "@/app/assets/branding/eaglelion-eagle.webp?url";
import lionArt from "@/app/assets/branding/eaglelion-lion.webp?url";
// local imports
import { BRAND, GOLD_TEXT, rgb } from "./eaglelion";

export type TBrandedPageStat = {
  label: string;
  value: number | string;
};

type Props = {
  /** small gold line above the title; the company's name unless a page needs something else */
  eyebrow?: string;
  title: string;
  subtitle?: string;
  icon?: ComponentType<{ className?: string; style?: CSSProperties }>;
  /** a slimmer band for pages that need the room, like a project's work items */
  compact?: boolean;
  /** which of the logo's animals watches over the page */
  art?: "eagle" | "lion";
  stats?: TBrandedPageStat[];
  /** anything on the right, under the stats (buttons, filters) */
  children?: ReactNode;
};

/**
 * The Eaglelion page header used across the workspace pages (projects, views, analytics, archives): the same warm
 * near-black, maroon glow, gold eyebrow and faded eagle or lion as the C-Suite's assistant desk.
 */
export function BrandedPageHero(props: Props) {
  const {
    eyebrow = "Eaglelion System Group",
    title,
    subtitle,
    icon: Icon,
    art = "eagle",
    stats = [],
    children,
    compact = false,
  } = props;
  const isEagle = art === "eagle";

  return (
    <section
      className={`relative isolate mx-4 flex-shrink-0 overflow-hidden rounded-2xl border border-subtle bg-layer-1 md:mx-6 md:px-8 ${
        compact ? "mt-3 mb-1 px-5 py-3" : "mt-4 px-6 py-5"
      }`}
      style={{
        backgroundImage: `radial-gradient(ellipse 55% 140% at ${isEagle ? "100%" : "0%"} 0%, ${rgb(BRAND.maroon, 0.22)}, transparent 70%), radial-gradient(ellipse 30% 90% at ${isEagle ? "0%" : "100%"} 100%, ${rgb(BRAND.gold, 0.07)}, transparent 70%)`,
      }}
    >
      <style>
        {
          "@keyframes brand-hero-breathe { 0%,100% { transform: scale(1); filter: brightness(1); } 50% { transform: scale(1.04); filter: brightness(1.2); } }"
        }
      </style>
      <img
        src={isEagle ? eagleArt : lionArt}
        alt=""
        aria-hidden
        className="pointer-events-none absolute -top-6 -right-6 -z-10 hidden h-[160%] w-auto [mask-image:linear-gradient(to_left,black_25%,transparent_85%)] opacity-[0.16] select-none sm:block"
        style={{ animation: "brand-hero-breathe 10s ease-in-out infinite" }}
      />
      {/* a thin gold-to-maroon rule along the top edge */}
      <span
        aria-hidden
        className="absolute inset-x-0 top-0 h-px"
        style={{
          background: `linear-gradient(to right, transparent, ${rgb(BRAND.gold, 0.7)}, ${rgb(BRAND.maroon, 0.8)}, transparent)`,
        }}
      />

      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className={`flex min-w-0 gap-4 ${compact ? "items-center" : "items-start"}`}>
          {Icon && (
            <span
              className={`flex flex-shrink-0 ${compact ? "h-9 w-9" : "mt-1 h-11 w-11"} items-center justify-center rounded-xl text-white shadow-raised-100`}
              style={{ background: `linear-gradient(135deg, ${rgb(BRAND.maroon)}, ${rgb(BRAND.wine)})` }}
            >
              <Icon className={compact ? "h-4 w-4" : "h-5 w-5"} />
            </span>
          )}
          <div className="min-w-0">
            <p className={`text-11 font-semibold tracking-[0.3em] uppercase ${GOLD_TEXT}`}>{eyebrow}</p>
            <h1
              className={`truncate leading-tight ${compact ? "mt-0.5 text-18" : "mt-1 text-24"} font-bold tracking-tight text-primary`}
            >
              {title}
            </h1>
            {subtitle && <p className={`text-secondary ${compact ? "text-12" : "mt-1 text-13"}`}>{subtitle}</p>}
          </div>
        </div>

        {(stats.length > 0 || children) && (
          <div className="flex flex-shrink-0 flex-wrap items-center gap-2">
            {stats.map((stat) => (
              <div
                key={stat.label}
                className="flex min-w-[76px] flex-col rounded-xl border border-subtle bg-surface-1/70 px-3 py-2 backdrop-blur-sm"
              >
                <span className="text-18 leading-none font-bold text-primary tabular-nums">{stat.value}</span>
                <span className="mt-1 text-11 tracking-wide text-tertiary uppercase">{stat.label}</span>
              </div>
            ))}
            {children}
          </div>
        )}
      </div>
    </section>
  );
}
