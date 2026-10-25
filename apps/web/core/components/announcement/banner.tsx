import { useEffect, useId, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { Check, ChevronDown, CircleCheck, ImageOff, Info, ShieldAlert } from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";
// services
import type { TAnnouncementFormat, TAnnouncementKind } from "@/services/workspace-security.service";

/** Information is blue, good news green, security red; each has its own emoji and motion */
export const ANNOUNCEMENT_KINDS: Record<
  TAnnouncementKind,
  { label: string; hint: string; icon: LucideIcon; rgb: string; emoji: string }
> = {
  info: { label: "Information", hint: "General news and updates", icon: Info, rgb: "59,130,246", emoji: "📢" },
  success: {
    label: "Success",
    hint: "Good news, launches and wins",
    icon: CircleCheck,
    rgb: "34,160,94",
    emoji: "🎉",
  },
  critical: {
    label: "Security",
    hint: "Critical or security notices",
    icon: ShieldAlert,
    rgb: "220,53,69",
    emoji: "🚨",
  },
};

/**
 * Information: the megaphone shakes now and then and a soft light sweeps across.
 * Success: the party popper pops and sparkles rise.
 * Security: the siren flashes red and blue like an ambulance, its beacon turns, and the card's edge glows.
 * Every type's border pulses in its colour with a soft halo and shadow, faster the more urgent it is.
 * Nothing moves for people who ask their system for reduced motion.
 */
const KEYFRAMES = `
@keyframes ann-enter { from { opacity: 0; transform: translateY(-10px); } to { opacity: 1; transform: none; } }
@keyframes ann-sweep { from { transform: translateX(-120%) skewX(-18deg); } to { transform: translateX(320%) skewX(-18deg); } }
@keyframes ann-wiggle { 0%, 55%, 100% { transform: rotate(0); } 60% { transform: rotate(-16deg); } 66% { transform: rotate(13deg); } 72% { transform: rotate(-9deg); } 78% { transform: rotate(5deg); } 84% { transform: rotate(0); } }
@keyframes ann-pop { 0%, 70%, 100% { transform: scale(1) rotate(0); } 78% { transform: scale(1.3) rotate(-12deg); } 88% { transform: scale(0.95) rotate(6deg); } }
@keyframes ann-rise { 0% { transform: translateY(0) scale(0.5); opacity: 0; } 25% { opacity: 1; } 100% { transform: translateY(-46px) scale(1.05); opacity: 0; } }
@keyframes ann-beacon { to { transform: rotate(360deg); } }
@keyframes ann-strobe { 0%, 30%, 100% { opacity: 0; } 8%, 22% { opacity: 1; } }
@keyframes ann-pulse { 0%, 100% { border-color: rgba(var(--ann), 0.4); box-shadow: 0 0 0 0 rgba(var(--ann), 0), 0 8px 22px -10px rgba(var(--ann), 0.4); } 50% { border-color: rgba(var(--ann), 1); box-shadow: 0 0 0 4px rgba(var(--ann), 0.16), 0 12px 36px -6px rgba(var(--ann), 0.6); } }
@keyframes ann-siren { 0%, 50%, 100% { transform: scale(1); filter: none; } 20% { transform: scale(1.14); filter: drop-shadow(0 0 7px rgb(255, 50, 50)); } 70% { transform: scale(1.14); filter: drop-shadow(0 0 7px rgb(70, 130, 255)); } }
@keyframes ann-ping { 0% { transform: scale(1); opacity: 0.55; } 100% { transform: scale(1.9); opacity: 0; } }
@media (prefers-reduced-motion: no-preference) {
  .ann-enter { animation: ann-enter 0.5s ease-out both; }
  .ann-sweep { animation: ann-sweep 5s ease-in-out infinite; }
  .ann-info .ann-emoji { animation: ann-wiggle 3.2s ease-in-out infinite; transform-origin: 70% 70%; }
  .ann-success .ann-emoji { animation: ann-pop 2.6s ease-in-out infinite; }
  .ann-critical .ann-emoji { animation: ann-siren 1.2s ease-in-out infinite; }
  .ann-rise { animation: ann-rise 2.8s ease-out infinite; }
  .ann-beacon { animation: ann-beacon 1.6s linear infinite; }
  .ann-strobe { animation: ann-strobe 2s linear infinite; }
  .ann-info { animation: ann-enter 0.5s ease-out both, ann-pulse 3.2s ease-in-out infinite; }
  .ann-success { animation: ann-enter 0.5s ease-out both, ann-pulse 2.6s ease-in-out infinite; }
  .ann-critical { animation: ann-enter 0.5s ease-out both, ann-pulse 1.4s ease-in-out infinite; }
  .ann-ping { animation: ann-ping 1.8s cubic-bezier(0, 0, 0.2, 1) infinite; }
}
`;

type Props = {
  format: TAnnouncementFormat;
  kind: TAnnouncementKind;
  title: string;
  description: string;
  imageUrl: string | null;
  /** in the settings preview, problems are shown instead of hiding the banner */
  isPreview?: boolean;
  /** on the home page: a collapsible card with a Read button that hides it (not in the settings preview) */
  onRead?: () => void;
  className?: string;
};

/** The animated emoji badge: a ping ring for every type, a turning beacon behind the siren, sparkles for good news */
function KindBadge(props: { kind: TAnnouncementKind; size?: "md" | "sm" }) {
  const { kind, size = "md" } = props;
  const style = ANNOUNCEMENT_KINDS[kind];
  return (
    <span
      aria-hidden
      className={cn(
        "relative grid flex-shrink-0 place-items-center rounded-xl",
        size === "md" ? "h-11 w-11 text-24 sm:h-12 sm:w-12" : "h-8 w-8 text-18"
      )}
      style={{ background: `rgba(${style.rgb},0.18)` }}
    >
      <span className="ann-ping absolute inset-0 rounded-xl" style={{ border: `2px solid rgba(${style.rgb},0.6)` }} />
      {kind === "critical" && (
        <span className="absolute inset-0 overflow-hidden rounded-xl">
          <span
            className="ann-beacon absolute -inset-1/2 opacity-70"
            style={{
              background: `conic-gradient(from 0deg, transparent 0deg, rgba(${style.rgb},0.85) 40deg, transparent 90deg, transparent 180deg, rgba(${style.rgb},0.85) 220deg, transparent 270deg)`,
            }}
          />
        </span>
      )}
      <span className="ann-emoji relative inline-block leading-none">{style.emoji}</span>
      {kind === "success" &&
        ["-left-1 bottom-0", "right-0 bottom-1", "left-1/2 bottom-0"].map((place, index) => (
          <span
            key={place}
            className={cn("ann-rise absolute text-11 leading-none", place)}
            style={{ animationDelay: `${index * 0.9}s` }}
          >
            ✨
          </span>
        ))}
    </span>
  );
}

/** Light that crosses the card (information and good news) or a red flash over it (security) */
function Motion(props: { kind: TAnnouncementKind }) {
  const { kind } = props;
  const style = ANNOUNCEMENT_KINDS[kind];
  if (kind === "critical") {
    return (
      <>
        <span
          aria-hidden
          className="ann-strobe pointer-events-none absolute inset-0"
          style={{ background: `radial-gradient(120% 140% at 0% 50%, rgba(${style.rgb},0.22), transparent 60%)` }}
        />
        <span
          aria-hidden
          className="ann-strobe pointer-events-none absolute inset-x-0 top-0 h-[3px]"
          style={{
            background: `linear-gradient(90deg, transparent, rgb(${style.rgb}), transparent)`,
            animationDelay: "0.25s",
          }}
        />
      </>
    );
  }
  return (
    <span
      aria-hidden
      className="ann-sweep pointer-events-none absolute inset-y-0 left-0 w-1/3"
      style={{ background: `linear-gradient(90deg, transparent, rgba(${style.rgb},0.16), transparent)` }}
    />
  );
}

/** The picture drawn whole (at most 520px tall), with a blurred copy of it filling any space it leaves */
function BannerImage(props: {
  imageUrl: string;
  alt: string;
  ratio: number;
  onRatio: (ratio: number) => void;
  onError: () => void;
}) {
  const { imageUrl, alt, ratio, onRatio, onError } = props;
  return (
    <div className="relative isolate overflow-hidden">
      <img
        src={imageUrl}
        alt=""
        aria-hidden
        className="absolute inset-0 -z-10 h-full w-full scale-110 object-cover opacity-70 blur-2xl"
      />
      <div className="relative max-h-[520px] w-full" style={{ aspectRatio: ratio }}>
        <img
          src={imageUrl}
          alt={alt}
          onLoad={(event) => {
            const { naturalWidth, naturalHeight } = event.currentTarget;
            if (naturalWidth && naturalHeight) onRatio(naturalWidth / naturalHeight);
          }}
          onError={onError}
          className="absolute inset-0 h-full w-full object-contain"
        />
      </div>
    </div>
  );
}

/**
 * On the home page: a compact header (the type's badge, its label and the title) that opens and closes the
 * description or picture, and a Read button that hides the announcement for good, until an admin changes it.
 * Starts collapsed; the opening and closing slide is skipped for reduced motion.
 */
function CollapsibleBanner(props: {
  kind: TAnnouncementKind;
  title: string;
  body: ReactNode | null;
  frame: CSSProperties;
  onRead: () => void;
  className?: string;
}) {
  const { kind, title, body, frame, onRead, className } = props;
  const [expanded, setExpanded] = useState(false);
  const bodyId = useId();
  const style = ANNOUNCEMENT_KINDS[kind];
  const header = (
    <>
      <KindBadge kind={kind} size="sm" />
      <span
        className="hidden flex-shrink-0 text-11 font-semibold tracking-wide uppercase sm:inline"
        style={{ color: `rgb(${style.rgb})` }}
      >
        {style.label}
      </span>
      <span className="min-w-0 flex-1 truncate text-14 font-semibold text-primary">{title}</span>
    </>
  );
  return (
    <section
      aria-label={`${style.label} announcement`}
      role={kind === "critical" ? "alert" : "status"}
      className={cn(`ann-enter ann-${kind} relative flex-shrink-0 overflow-hidden rounded-2xl border-2`, className)}
      style={frame}
    >
      <style>{KEYFRAMES}</style>
      <Motion kind={kind} />
      <span aria-hidden className="absolute inset-y-0 left-0 w-1" style={{ background: `rgb(${style.rgb})` }} />
      <div className="relative flex items-center gap-2 py-2.5 pr-3 pl-4">
        {body ? (
          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={bodyId}
            onClick={() => setExpanded((open) => !open)}
            className="flex min-w-0 flex-1 items-center gap-3 rounded-lg text-left"
          >
            {header}
            <ChevronDown
              aria-hidden
              className={cn(
                "h-4 w-4 flex-shrink-0 text-tertiary transition-transform duration-200 motion-reduce:transition-none",
                expanded && "rotate-180"
              )}
            />
          </button>
        ) : (
          <div className="flex min-w-0 flex-1 items-center gap-3">{header}</div>
        )}
        <button
          type="button"
          onClick={onRead}
          aria-label="Mark the announcement as read"
          title="Hide this announcement until it changes"
          className="flex flex-shrink-0 items-center gap-1 rounded-full border bg-surface-1/60 px-3 py-1 text-12 font-semibold transition-colors hover:bg-surface-1"
          style={{ borderColor: `rgba(${style.rgb},0.5)`, color: `rgb(${style.rgb})` }}
        >
          <Check aria-hidden className="h-3.5 w-3.5" />
          Read
        </button>
      </div>
      {body && (
        <div
          id={bodyId}
          aria-hidden={!expanded}
          className={cn(
            "relative grid transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none",
            expanded ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
          )}
        >
          <div className="min-h-0 overflow-hidden">{body}</div>
        </div>
      )}
    </section>
  );
}

/**
 * The workspace announcement as it appears on the home page: a tinted, animated card with the type's emoji, or the
 * banner image across the full width, shown whole (never stretched or cropped) with a soft fill of the same image
 * behind it when its shape doesn't match.
 */
export function AnnouncementBanner(props: Props) {
  const { format, kind, title, description, imageUrl, isPreview = false, onRead, className } = props;
  const [imageFailed, setImageFailed] = useState(false);
  // width / height of the picture, known once it loads (a wide banner shape until then)
  const [imageRatio, setImageRatio] = useState(4);
  const style = ANNOUNCEMENT_KINDS[kind] ?? ANNOUNCEMENT_KINDS.info;
  const safeKind: TAnnouncementKind = ANNOUNCEMENT_KINDS[kind] ? kind : "info";

  useEffect(() => {
    setImageFailed(false);
    setImageRatio(4);
  }, [imageUrl]);

  const frame: CSSProperties & Record<"--ann", string> = {
    "--ann": style.rgb,
    borderColor: `rgba(${style.rgb},0.6)`,
    boxShadow: `0 8px 24px -10px rgba(${style.rgb},0.45)`,
    background: `linear-gradient(135deg, rgba(${style.rgb},0.16), rgba(${style.rgb},0.04))`,
  };

  if (format === "image") {
    if (!imageUrl || imageFailed) {
      if (!isPreview) return null;
      return (
        <div
          className={cn(
            "grid h-32 place-items-center rounded-xl border border-dashed text-13 text-tertiary",
            className
          )}
          style={frame}
        >
          <span className="flex items-center gap-2">
            <ImageOff className="h-4 w-4" /> {imageUrl ? "The image couldn't be loaded." : "Upload a banner image."}
          </span>
        </div>
      );
    }
    const image = (
      <BannerImage
        imageUrl={imageUrl}
        alt={title || `${style.label} announcement`}
        ratio={imageRatio}
        onRatio={setImageRatio}
        onError={() => setImageFailed(true)}
      />
    );
    if (onRead && !isPreview) {
      return (
        <CollapsibleBanner
          kind={safeKind}
          title={title || `${style.label} announcement`}
          body={<div className="mx-3 mb-3 overflow-hidden rounded-xl">{image}</div>}
          frame={frame}
          onRead={onRead}
          className={className}
        />
      );
    }
    return (
      <section
        aria-label={`${style.label} announcement`}
        className={cn(
          `ann-enter ann-${safeKind} relative isolate flex-shrink-0 overflow-hidden rounded-2xl border-2`,
          className
        )}
        style={frame}
      >
        <style>{KEYFRAMES}</style>
        {image}
        <Motion kind={safeKind} />
        <span
          className="shadow-sm absolute top-2.5 left-2.5 flex items-center gap-1.5 rounded-full py-1 pr-2.5 pl-1 text-11 font-semibold tracking-wide text-white uppercase backdrop-blur-md"
          style={{ background: `rgba(${style.rgb},0.78)` }}
        >
          <KindBadge kind={safeKind} size="sm" />
          {style.label}
        </span>
      </section>
    );
  }

  if (!title.trim()) {
    if (!isPreview) return null;
    return (
      <div className={cn("rounded-xl border border-dashed px-5 py-4 text-13 text-tertiary", className)} style={frame}>
        Add a title to see the announcement.
      </div>
    );
  }

  if (onRead && !isPreview) {
    return (
      <CollapsibleBanner
        kind={safeKind}
        title={title}
        body={
          description.trim() ? (
            <p className="pr-4 pb-4 pl-[3.75rem] text-13 leading-relaxed break-words whitespace-pre-line text-secondary">
              {description}
            </p>
          ) : null
        }
        frame={frame}
        onRead={onRead}
        className={className}
      />
    );
  }

  return (
    <section
      aria-label={`${style.label} announcement`}
      role={kind === "critical" ? "alert" : "status"}
      className={cn(
        `ann-enter ann-${safeKind} relative flex flex-shrink-0 items-start overflow-hidden rounded-2xl border-2 px-14 py-5 sm:px-16`,
        className
      )}
      style={frame}
    >
      <style>{KEYFRAMES}</style>
      <Motion kind={safeKind} />
      <span aria-hidden className="absolute inset-y-0 left-0 w-1" style={{ background: `rgb(${style.rgb})` }} />
      {/* the type's badge in all four corners */}
      {["top-3 left-3", "top-3 right-3", "bottom-3 left-3", "right-3 bottom-3"].map((corner) => (
        <span key={corner} className={cn("absolute", corner)}>
          <KindBadge kind={safeKind} size="sm" />
        </span>
      ))}
      <div className="relative min-w-0 flex-1">
        <p className="text-11 font-semibold tracking-wide uppercase" style={{ color: `rgb(${style.rgb})` }}>
          {style.label}
        </p>
        <h2 className="mt-0.5 text-16 font-semibold break-words text-primary">{title}</h2>
        {description.trim() && (
          <p className="mt-1 text-13 leading-relaxed break-words whitespace-pre-line text-secondary">{description}</p>
        )}
      </div>
    </section>
  );
}
