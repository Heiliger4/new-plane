// plane imports
import { EaglelionMark } from "@plane/propel/icons";
import { cn } from "@plane/utils";

type Props = {
  /** height of the mark in px; the wordmark scales with it */
  height?: number;
  className?: string;
  /** the colour of the wordmark (e.g. "text-on-color" on a coloured background) */
  textClassName?: string;
};

/** The Eaglelion mark with its wordmark, as in the sign-in header. Use this wherever a logo is shown. */
export function EaglelionLockup(props: Props) {
  const { height = 30, className, textClassName = "text-primary" } = props;
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)} aria-label="Eaglelion">
      <EaglelionMark height={height} />
      <span
        aria-hidden
        className={cn("font-semibold tracking-[0.3em] uppercase", textClassName)}
        style={{ fontSize: Math.max(11, Math.round(height * 0.37)) }}
      >
        Eaglelion
      </span>
    </span>
  );
}
