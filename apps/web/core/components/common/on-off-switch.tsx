import { Lock } from "lucide-react";
// plane imports
import { cn } from "@plane/utils";

/** An on / off switch (the knob in the middle for "some"); `caption` sits beside it, e.g. "6/7" */
export function OnOffSwitch(props: {
  state: "on" | "off" | "some";
  label: string;
  /** shown beside the switch, e.g. "6/7" for a group that is partly on */
  caption?: string;
  disabled?: boolean;
  locked?: boolean;
  onToggle?: () => void;
}) {
  const { state, label, caption, disabled, locked, onToggle } = props;
  return (
    <span className="inline-flex items-center gap-2">
      <button
        type="button"
        role="switch"
        aria-checked={state === "some" ? "mixed" : state === "on"}
        aria-label={label}
        title={locked ? "Viewing can't be switched off yet" : undefined}
        disabled={disabled}
        onClick={onToggle}
        className={cn(
          "relative inline-flex h-6 w-11 flex-shrink-0 items-center rounded-full shadow-[inset_0_1px_3px_rgba(0,0,0,0.25)] transition-colors duration-200",
          {
            "bg-accent-primary": state === "on",
            "bg-accent-primary/50": state === "some",
            "bg-layer-3": state === "off",
            "cursor-pointer": !disabled,
            "cursor-not-allowed opacity-60": disabled,
          }
        )}
      >
        <span
          className={cn(
            "grid size-5 place-items-center rounded-full bg-white shadow-[0_2px_4px_rgba(0,0,0,0.3)] transition-transform duration-200",
            {
              "translate-x-[22px]": state === "on",
              "translate-x-[12px]": state === "some",
              "translate-x-0.5": state === "off",
            }
          )}
        >
          {locked && <Lock className="size-2.5 text-placeholder" />}
        </span>
      </button>
      {caption && <span className="w-7 text-11 font-medium text-tertiary">{caption}</span>}
    </span>
  );
}
