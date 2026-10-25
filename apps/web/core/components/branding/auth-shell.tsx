import type { ReactNode } from "react";
// plane imports
import { EaglelionMark } from "@plane/propel/icons";
// assets
import eagleArt from "@/app/assets/branding/eaglelion-eagle.webp?url";
import lionArt from "@/app/assets/branding/eaglelion-lion.webp?url";
// local imports
import { BRAND, rgb } from "./eaglelion";

const KEYFRAMES = `
@keyframes auth-pulse { 0%,100% { transform: translateY(-50%) scale(1); } 50% { transform: translateY(-50%) scale(1.04); } }
@keyframes auth-rise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
@keyframes auth-glow { 0%,100% { opacity: .55; } 50% { opacity: .9; } }
`;

// the eagle and the lion pulse together, in step, from the first frame
const PULSE = { transform: "translateY(-50%)", animation: "auth-pulse 5s ease-in-out infinite" };

type Props = {
  children: ReactNode;
  /** shown at the top right, e.g. the signed-in email */
  topRight?: ReactNode;
};

/**
 * The Eaglelion entrance used by sign-in, sign-up, invitations and two-factor: one centred card, with the red eagle
 * and lion watching from either side. Light theme: a deep burgundy stage with gold accents, the eagle and lion glowing
 * red; dark theme: the dark, maroon-lit stage.
 */
export function EaglelionAuthShell(props: Props) {
  const { children, topRight } = props;
  return (
    <div className="relative isolate flex h-full w-full flex-col overflow-hidden bg-[radial-gradient(ellipse_at_50%_42%,#7d1530_0%,#560d21_45%,#2e0712_100%)] dark:[background:#0b0708]">
      <style>{KEYFRAMES}</style>

      {/* the eagle and the lion, facing each other across the page: on the burgundy stage their black drops out
          (screen blending) and they glow red; in dark mode the original art, dimmed */}
      <img
        src={eagleArt}
        alt=""
        aria-hidden
        className="pointer-events-none absolute top-1/2 -left-48 -z-10 hidden h-[110%] w-auto [mask-image:radial-gradient(ellipse_at_35%_50%,black_30%,transparent_72%)] opacity-85 mix-blend-screen select-none sm:block lg:-left-24 dark:opacity-[0.32] dark:mix-blend-normal"
        style={PULSE}
      />
      <img
        src={lionArt}
        alt=""
        aria-hidden
        className="pointer-events-none absolute top-1/2 -right-48 -z-10 hidden h-[110%] w-auto [mask-image:radial-gradient(ellipse_at_65%_50%,black_30%,transparent_72%)] opacity-85 mix-blend-screen select-none sm:block lg:-right-24 dark:opacity-[0.32] dark:mix-blend-normal"
        style={PULSE}
      />
      {/* the glow behind the card breathes in step with them: gold on the burgundy stage, maroon in dark mode */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 -z-10 dark:hidden"
        style={{
          background: `radial-gradient(ellipse 34% 44% at 50% 48%, ${rgb(BRAND.gold, 0.22)}, transparent 70%)`,
          animation: "auth-glow 5s ease-in-out infinite",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 -z-10 hidden dark:block"
        style={{
          background: `radial-gradient(ellipse 40% 50% at 50% 48%, ${rgb(BRAND.maroon, 0.3)}, transparent 70%)`,
          animation: "auth-glow 5s ease-in-out infinite",
        }}
      />

      {/* top bar */}
      <header className="flex min-h-16 items-center justify-between gap-4 px-6 pt-5 md:px-10">
        <span className="flex items-center gap-2.5">
          {/* an ivory chip with a gold edge keeps the maroon mark visible on burgundy */}
          <span className="grid place-items-center rounded-lg bg-[#fff8ec] p-1 ring-1 ring-[#c9a227]/60 dark:bg-transparent dark:p-0 dark:ring-0">
            <EaglelionMark height={30} />
          </span>
          <span className="text-11 font-semibold tracking-[0.3em] text-[#e3c46a] uppercase dark:text-primary">
            Eaglelion
          </span>
        </span>
        {topRight && <div className="min-w-0 truncate text-13 text-[#f3e6c8] dark:text-secondary">{topRight}</div>}
      </header>

      {/* the card */}
      <main className="flex flex-1 items-center justify-center overflow-y-auto px-4 py-8">
        <div
          className="relative w-full max-w-[28rem] overflow-hidden rounded-3xl border border-[#c9a227]/50 bg-[#fffaf3] px-6 py-8 shadow-[0_30px_80px_rgba(20,0,6,0.6)] backdrop-blur-xl sm:px-10 sm:py-10 dark:border-subtle dark:bg-surface-1/80 dark:shadow-raised-200"
          style={{ animation: "auth-rise 0.6s ease-out both" }}
        >
          <span
            aria-hidden
            className="absolute inset-x-0 top-0 h-px"
            style={{
              background: `linear-gradient(to right, transparent, ${rgb(BRAND.gold, 0.8)}, ${rgb(BRAND.maroon, 0.9)}, transparent)`,
            }}
          />
          <div className="mb-6 flex justify-center">
            <span
              className="grid h-16 w-16 place-items-center rounded-2xl border"
              style={{ borderColor: rgb(BRAND.gold, 0.3), background: rgb(BRAND.maroon, 0.08) }}
            >
              <EaglelionMark height={44} />
            </span>
          </div>
          <div className="flex flex-col items-center [&>*]:w-full">{children}</div>
        </div>
      </main>

      <footer className="px-4 pb-5 text-center text-11 text-[#e3c46a]/80 dark:text-tertiary">
        © {new Date().getFullYear()} Eaglelion System Group · The eagle&apos;s sight, the lion&apos;s strength
      </footer>
    </div>
  );
}
