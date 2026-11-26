import type { CSSProperties, ReactNode } from "react";
// plane imports
import { EaglelionMark } from "@plane/propel/icons";
// assets
import dayEagleHeadMask from "@/app/assets/branding/eaglelion-auth-daylight-eagle-head-mask.png?url";
import dayEagleMask from "@/app/assets/branding/eaglelion-auth-daylight-eagle-mask.png?url";
import dayLionChestMask from "@/app/assets/branding/eaglelion-auth-daylight-lion-chest-mask.png?url";
import dayArt from "@/app/assets/branding/eaglelion-auth-daylight.webp?url";
import nightEagleHeadMask from "@/app/assets/branding/eaglelion-auth-night-eagle-head-mask.png?url";
import nightEagleMask from "@/app/assets/branding/eaglelion-auth-night-eagle-mask.png?url";
import nightLionChestMask from "@/app/assets/branding/eaglelion-auth-night-lion-chest-mask.png?url";
import nightArt from "@/app/assets/branding/eaglelion-auth-night.webp?url";
// local imports
import { BRAND, rgb } from "./eaglelion";

// Every movement is a slow transform (the graphics card moves the layers, nothing is redrawn), eased in and out, with
// pauses between, so the animals look alive rather than animated. `--k` is the size of one picture pixel on screen.
const KEYFRAMES = `
@keyframes auth-rise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
@keyframes auth-eagle-sway { 0%,100% { transform: none; } 50% { transform: rotate(-0.35deg) scale(1.005); } }
@keyframes auth-eagle-head {
  0%,18%,84%,100% { transform: none; } 34%,50% { transform: rotate(-0.8deg); } 66% { transform: rotate(0.3deg); }
}
@keyframes auth-lion-chest { 0%,100% { transform: none; } 45% { transform: scale(1.005, 1.012); } }
@keyframes auth-eagle-look {
  0%,30%,76%,100% { transform: none; } 42%,64% { transform: translate(calc(var(--k) * -1.4), calc(var(--k) * -0.3)); }
}
@keyframes auth-lion-look {
  0%,40%,84%,100% { transform: none; } 52%,72% { transform: translate(calc(var(--k) * 1.2), calc(var(--k) * 0.2)); }
}
@keyframes auth-blink { 0%,93%,100% { transform: scaleY(0); } 95.5% { transform: scaleY(1); } }
@keyframes auth-blink-slow { 0%,85%,100% { transform: scaleY(0); } 90%,93% { transform: scaleY(1); } }
.auth-move { will-change: transform; animation-timing-function: cubic-bezier(0.45, 0, 0.55, 1); }
@media (prefers-reduced-motion: reduce) { .auth-move { animation: none !important; } }
`;
const EASE = "cubic-bezier(0.45, 0, 0.55, 1)";

/** a point or a box on a scene picture, in the picture's own pixels */
type TPoint = { x: number; y: number };
type TBox = TPoint & { w: number; h: number };
/** a moving part of a picture: its cut-out (a mask the same shape as the picture) and the point it moves around */
type TPart = { mask: string; pivot: TPoint };
type TScene = {
  src: string;
  width: number;
  height: number;
  eagle: { body: TPart; head: TPart; eye: TBox };
  lion: { chest: TPart; eye: TBox };
};

const SCENES: { day: TScene; night: TScene } = {
  day: {
    src: dayArt,
    width: 1893,
    height: 831,
    eagle: {
      body: { mask: dayEagleMask, pivot: { x: 450, y: 831 } },
      head: { mask: dayEagleHeadMask, pivot: { x: 440, y: 480 } },
      eye: { x: 306, y: 211, w: 60, h: 50 },
    },
    lion: {
      chest: { mask: dayLionChestMask, pivot: { x: 1520, y: 831 } },
      eye: { x: 1611, y: 285, w: 44, h: 34 },
    },
  },
  night: {
    src: nightArt,
    width: 1888,
    height: 833,
    eagle: {
      body: { mask: nightEagleMask, pivot: { x: 450, y: 833 } },
      head: { mask: nightEagleHeadMask, pivot: { x: 440, y: 480 } },
      eye: { x: 295, y: 212, w: 58, h: 48 },
    },
    lion: {
      chest: { mask: nightLionChestMask, pivot: { x: 1520, y: 833 } },
      eye: { x: 1620, y: 284, w: 44, h: 36 },
    },
  },
};

/**
 * The picture fills the scene like `object-fit: cover`, so a picture pixel maps to the scene by one scale, `--k` (set
 * on the scene: `max(width ratio, height ratio)`), from the centre; these turn picture pixels into scene lengths and
 * positions.
 */
const len = (n: number) => `calc(${n} * var(--k))`;
const posX = (scene: TScene, x: number) => `calc(50cqw + ${len(x - scene.width / 2)})`;
const posY = (scene: TScene, y: number) => `calc(50cqh + ${len(y - scene.height / 2)})`;
const at = (scene: TScene, p: TPoint) => `${posX(scene, p.x)} ${posY(scene, p.y)}`;

const IMG = "pointer-events-none absolute inset-0 h-full w-full object-cover select-none";

/** A copy of the picture cut out to one part, moving around that part's pivot. */
function Part(props: { scene: TScene; part: TPart; animation: string; children?: ReactNode }) {
  const { scene, part, animation, children } = props;
  const cutOut = `url(${part.mask}) center / cover no-repeat`;
  return (
    <div className="auth-move absolute inset-0" style={{ transformOrigin: at(scene, part.pivot), animation }}>
      <img src={scene.src} alt="" className={IMG} style={{ mask: cutOut, WebkitMask: cutOut }} />
      {children}
    </div>
  );
}

/** Where a piece of the picture (a box in picture pixels) sits on screen, filled with the picture lined up under it. */
function pictureAt(scene: TScene, x: number, y: number, w: number, h: number) {
  return {
    left: posX(scene, x),
    top: posY(scene, y),
    width: len(w),
    height: len(h),
    backgroundImage: `url(${scene.src})`,
    backgroundSize: `${len(scene.width)} ${len(scene.height)}`,
    backgroundPosition: `${len(-x)} ${len(-y)}`,
  };
}

/** The eye glancing: the eye itself, inside a soft oval, drifting a pixel or so and back. */
function Glance(props: { scene: TScene; eye: TBox; animation: string }) {
  const { scene, eye, animation } = props;
  const x0 = eye.x - eye.w / 2;
  const y0 = eye.y - eye.h / 2;
  const pad = 4;
  const oval = "radial-gradient(closest-side, black 55%, transparent)";
  return (
    <span
      className="absolute overflow-hidden"
      style={{
        ...pictureAt(scene, x0, y0, eye.w, eye.h),
        backgroundImage: "none",
        maskImage: oval,
        WebkitMaskImage: oval,
      }}
    >
      <span
        className="auth-move absolute"
        style={{
          left: len(-pad),
          top: len(-pad),
          width: len(eye.w + pad * 2),
          height: len(eye.h + pad * 2),
          backgroundImage: `url(${scene.src})`,
          backgroundSize: `${len(scene.width)} ${len(scene.height)}`,
          backgroundPosition: `${len(-(x0 - pad))} ${len(-(y0 - pad))}`,
          animation,
        }}
      />
    </span>
  );
}

/** An eyelid for one eye: the feathers or fur just above the eye, drawn over it and closing for a moment. */
function Eyelid(props: { scene: TScene; eye: TBox; animation: string }) {
  const { scene, eye, animation } = props;
  const lidMask = "radial-gradient(closest-side, black 70%, transparent)";
  return (
    <span
      className="auth-move absolute rounded-[50%]"
      style={{
        ...pictureAt(scene, eye.x - eye.w / 2, eye.y - eye.h / 2, eye.w, eye.h),
        backgroundPosition: `${len(-(eye.x - eye.w / 2))} ${len(-(eye.y - eye.h * 1.4))}`,
        maskImage: lidMask,
        WebkitMaskImage: lidMask,
        transformOrigin: "50% 10%",
        transform: "scaleY(0)",
        animation,
      }}
    />
  );
}

/** The picture and its moving parts, filling the nearest container (`--k` is measured against it). */
function SceneLayers(props: { scene: TScene }) {
  const { scene } = props;
  const { eagle, lion } = scene;
  const k = `max(100cqw / ${scene.width}, 100cqh / ${scene.height})`;
  return (
    <div className="absolute inset-0" style={{ "--k": k } as CSSProperties}>
      <img src={scene.src} alt="" className={IMG} />
      <Part scene={scene} part={eagle.body} animation={`auth-eagle-sway 8s ${EASE} infinite`}>
        <Part scene={scene} part={eagle.head} animation={`auth-eagle-head 13s ${EASE} 2s infinite`}>
          <Glance scene={scene} eye={eagle.eye} animation={`auth-eagle-look 10s ${EASE} 1s infinite`} />
          <Eyelid scene={scene} eye={eagle.eye} animation="auth-blink 5.5s ease-in-out 1.5s infinite" />
        </Part>
      </Part>
      <Part scene={scene} part={lion.chest} animation={`auth-lion-chest 5.5s ${EASE} infinite`} />
      <Glance scene={scene} eye={lion.eye} animation={`auth-lion-look 13s ${EASE} 3s infinite`} />
      <Eyelid scene={scene} eye={lion.eye} animation="auth-blink-slow 9s ease-in-out 2s infinite" />
    </div>
  );
}

/*
 * Both pictures have a glass panel painted between the eagle and the lion, for the card to sit on. They are much
 * wider than most screens (about 2.27 : 1), so filling a phone, tablet or ordinary laptop screen with them would cut
 * the eagle's head and the lion's face off at its sides. On any screen narrower than 2 : 1 the panel is left out
 * instead, bringing the two closer: the eagle's side (up to EAGLE_END) and the lion's
 * side (from LION_START) are drawn apart, with real scenery between them, the plain background at the picture's right
 * edge (from GAP_FROM, past the lion's nose), once mirrored and once as is so the two halves meet seamlessly. Each
 * side cross-fades into the gap over FADE. Shares of the picture's width throughout.
 */
const EAGLE_END = 0.37;
const LION_START = 0.63;
const GAP_FROM = 0.965;
const FADE = 0.035;
const GAP_HALF = 1 - GAP_FROM;
// where each piece starts along the band, and the band's width, in the same shares of the picture's width
const MIRRORED_AT = EAGLE_END - FADE;
const STRIP_AT = MIRRORED_AT + GAP_HALF;
const LION_AT = STRIP_AT + GAP_HALF - FADE;
const BAND = LION_AT + (1 - LION_START);
/** A whole copy of the picture, positioned so its pixel `x` (a share of its width) lands at `start` along the band. */
const piece = (x: number, start: number, mask: string, mirrored = false): CSSProperties => ({
  left: `${((start - (mirrored ? 1 - x : x)) / BAND) * 100}%`,
  width: `${100 / BAND}%`,
  maskImage: mask,
  WebkitMaskImage: mask,
  transform: mirrored ? "scaleX(-1)" : undefined,
});
const pct = (share: number) => `${share * 100}%`;
const EAGLE_SIDE = piece(
  0,
  0,
  `linear-gradient(to right, black ${pct(EAGLE_END - FADE)}, transparent ${pct(EAGLE_END)})`
);
// mirrored: its right edge (the picture's own edge) comes first along the band, fading in over the eagle's side
const GAP_MIRRORED = piece(
  1,
  MIRRORED_AT,
  // it runs a little past the middle, under the other half, so no hairline shows where the two meet
  `linear-gradient(to right, transparent ${pct(GAP_FROM - 0.01)}, black ${pct(GAP_FROM - 0.01)}, black ${pct(1 - FADE)}, transparent)`,
  true
);
const GAP_STRIP = piece(
  GAP_FROM,
  STRIP_AT,
  `linear-gradient(to right, transparent ${pct(GAP_FROM)}, black ${pct(GAP_FROM)})`
);
const LION_SIDE = piece(
  LION_START,
  LION_AT,
  `linear-gradient(to right, transparent ${pct(LION_START)}, black ${pct(LION_START + FADE)})`
);
const PIECE = "[container-type:size] absolute inset-y-0";
// The band put together that way is BAND_ASPECT wide by 1 high. It fills the scene like `object-fit: cover`, except
// that its sides are never cut by more than MAX_SIDE_CROP each (the eagle's beak and the lion's nose are near them):
// on a boxy screen (4:3) it stops short of the top and bottom instead, and fades into the page there.
const BAND_ASPECT = BAND * 2.27;
const MAX_SIDE_CROP = 0.03;
const BAND_FADE = "linear-gradient(to bottom, transparent, black 7%, black 93%, transparent)";
const JOINED: CSSProperties = {
  width: `max(100cqw, min(calc(100cqh * ${BAND_ASPECT}), calc(100cqw * ${1 + 2 * MAX_SIDE_CROP})))`,
  aspectRatio: `${BAND_ASPECT}`,
  maskImage: BAND_FADE,
  WebkitMaskImage: BAND_FADE,
};

/**
 * The eagle (left) and the lion (right) are parts of one still picture; copies cut out to just their moving parts
 * play over it. The eagle sways gently, now and then turns its head a touch as if watching something far off, glances
 * and blinks quickly; the lion breathes in its chest and shoulders, glances and blinks slowly, heavy-lidded.
 *
 * On a wide screen (4:3 or wider) the picture fills the page. On a tall one (phones, tablets held upright) filling it
 * would show only the empty sky between the two, so there the picture is a band under the top bar, fading into the
 * page, with the card below it, and without the glass panel strip between the two (see EAGLE_SIDE_FADE).
 */
function AuthScene(props: { scene: TScene; className: string }) {
  const { scene, className } = props;
  return (
    <div
      aria-hidden
      className={`[container-type:size] pointer-events-none absolute inset-x-0 top-16 -z-10 aspect-[1.68] overflow-hidden [@media(min-aspect-ratio:4/3)]:top-0 [@media(min-aspect-ratio:4/3)]:bottom-0 [@media(min-aspect-ratio:4/3)]:aspect-auto ${className}`}
    >
      {/* very wide screens: the whole picture, the card sitting on the glass panel painted between the two */}
      <div className="hidden [@media(min-aspect-ratio:2/1)]:block">
        <SceneLayers scene={scene} />
      </div>
      {/* everything narrower: the panel left out, real scenery between the two, so neither is cut off */}
      <div
        className="[container-type:size] absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 [@media(min-aspect-ratio:2/1)]:hidden"
        style={JOINED}
      >
        <div className={PIECE} style={EAGLE_SIDE}>
          <SceneLayers scene={scene} />
        </div>
        <div className={PIECE} style={GAP_MIRRORED}>
          <img src={scene.src} alt="" className={IMG} />
        </div>
        <div className={PIECE} style={GAP_STRIP}>
          <img src={scene.src} alt="" className={IMG} />
        </div>
        <div className={PIECE} style={LION_SIDE}>
          <SceneLayers scene={scene} />
        </div>
      </div>
      {/* on tall screens the band fades into the page under it */}
      <div className="absolute inset-x-0 bottom-0 h-1/4 bg-gradient-to-b from-transparent to-[#f4ede1] dark:to-[#140a0d] [@media(min-aspect-ratio:4/3)]:hidden" />
    </div>
  );
}

type Props = {
  children: ReactNode;
  /** shown at the top right, e.g. the signed-in email */
  topRight?: ReactNode;
};

/**
 * The Eaglelion entrance used by sign-in, sign-up, invitations and two-factor: one centred card, with the eagle and
 * the lion facing each other across a full-bleed picture. Light theme: the daylight scene with a cream card; dark
 * theme: the same pair under a red night sky, with a near-black card and a gold Continue button.
 */
export function EaglelionAuthShell(props: Props) {
  const { children, topRight } = props;
  return (
    <div className="relative isolate flex h-full w-full flex-col overflow-hidden bg-[#f4ede1] dark:bg-[#140a0d]">
      <style>{KEYFRAMES}</style>

      {/* the eagle and the lion, edge to edge (the middle of each picture sits behind the card) */}
      <AuthScene scene={SCENES.day} className="dark:hidden" />
      <AuthScene scene={SCENES.night} className="hidden dark:block" />

      {/* top bar */}
      <header className="flex min-h-16 items-center justify-between gap-4 px-6 pt-5 md:px-10">
        <span className="flex items-center gap-3">
          {/* an ivory tile keeps the maroon mark visible on either picture */}
          <span className="grid place-items-center rounded-xl bg-[#fffaf3] p-1.5 shadow-[0_4px_14px_rgba(120,90,30,0.18)] ring-1 ring-[#e6d3a8] dark:shadow-[0_4px_14px_rgba(0,0,0,0.4)] dark:ring-0">
            <EaglelionMark height={30} />
          </span>
          <span className="text-13 font-semibold tracking-[0.3em] uppercase">
            <span className="text-[#3d3020] dark:text-[#f5efe6]">Eagle</span>
            <span className="text-[#b8892a] dark:text-[#d9ae4a]">lion</span>
          </span>
        </span>
        {topRight && <div className="min-w-0 truncate text-13 text-[#4a3b28] dark:text-[#f3e6c8]">{topRight}</div>}
      </header>

      {/* the card (on tall screens just under the picture band); in dark mode its submit button is gold */}
      <main className="flex flex-1 items-start justify-center overflow-y-auto px-4 pt-[calc(59.5vw-1.25rem)] pb-8 [@media(min-aspect-ratio:4/3)]:items-center [@media(min-aspect-ratio:4/3)]:py-8">
        <div
          className="relative w-full max-w-[28rem] overflow-hidden rounded-3xl border border-[#e6d3a8] bg-[#fdf9f3] px-6 py-8 shadow-[0_24px_60px_rgba(120,90,30,0.22)] sm:px-10 sm:py-10 dark:border-[#c9a227]/45 dark:bg-[#120d10]/92 dark:shadow-[0_30px_80px_rgba(0,0,0,0.6)] dark:[&_button[type=submit]:not(:disabled)]:bg-[linear-gradient(180deg,#e2c06a,#b98d2e)] dark:[&_button[type=submit]:not(:disabled)]:text-[#1a1208] dark:[&_button[type=submit]:not(:disabled):hover]:brightness-110"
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
              className="grid h-16 w-16 place-items-center rounded-2xl border shadow-[0_4px_14px_rgba(120,90,30,0.15)] dark:shadow-none"
              style={{ borderColor: rgb(BRAND.gold, 0.35), background: rgb(BRAND.sand, 0.18) }}
            >
              <EaglelionMark height={44} />
            </span>
          </div>
          <div className="flex flex-col items-center [&>*]:w-full">{children}</div>
        </div>
      </main>

      <footer className="flex items-center justify-center gap-4 px-4 pb-5 text-center text-12 text-[#3d3020] dark:text-[#e9dfd0]">
        <span aria-hidden className="hidden h-px w-16 bg-current opacity-40 sm:block" />
        <span>© {new Date().getFullYear()} Eaglelion System Group. All rights reserved.</span>
        <span aria-hidden className="hidden h-px w-16 bg-current opacity-40 sm:block" />
      </footer>
    </div>
  );
}
