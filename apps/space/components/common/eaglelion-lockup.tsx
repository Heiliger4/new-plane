// plane imports
import { EaglelionMark } from "@plane/propel/icons";

/** The Eaglelion mark with its wordmark, as in the web app's sign-in header. Use this wherever a logo is shown. */
export function EaglelionLockup(props: { height?: number }) {
  const { height = 28 } = props;
  return (
    <span className="inline-flex items-center gap-2.5" aria-label="Eaglelion">
      <EaglelionMark height={height} />
      <span aria-hidden className="text-11 font-semibold tracking-[0.3em] text-primary uppercase">
        Eaglelion
      </span>
    </span>
  );
}
