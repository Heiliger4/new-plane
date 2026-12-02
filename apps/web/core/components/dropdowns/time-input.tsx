import { useEffect, useState } from "react";
import { CloseIcon } from "@plane/propel/icons";
import { cn } from "@plane/utils";

type Props = {
  /** "HH:MM" or "HH:MM:SS" (as the API returns it), or null for no time */
  value: string | null | undefined;
  /** called with "HH:MM", or null when the time is cleared */
  onChange: (value: string | null) => void;
  disabled?: boolean;
  className?: string;
  /** what screen readers call the field, e.g. "Due time" */
  label: string;
};

/** "09:30:00" → "09:30"; anything else → "" */
export const toTimeText = (value: string | null | undefined): string =>
  value && /^\d{2}:\d{2}/.test(value) ? value.slice(0, 5) : "";

/**
 * The hours and minutes of a start or due date. It saves when the field loses focus (or on Enter), not on every
 * keystroke, so typing "14:30" sends one update.
 */
export function TimeInput(props: Props) {
  const { value, onChange, disabled = false, className, label } = props;
  const saved = toTimeText(value);
  const [draft, setDraft] = useState(saved);

  useEffect(() => setDraft(saved), [saved]);

  const commit = (next: string) => {
    if (next === saved) return;
    onChange(next || null);
  };

  return (
    <span className={cn("group/time inline-flex flex-shrink-0 items-center gap-1", className)}>
      <input
        type="time"
        step={60}
        aria-label={label}
        value={draft}
        disabled={disabled}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={() => commit(draft)}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit(draft);
        }}
        className={cn(
          "h-6 rounded-sm border-none bg-transparent px-1 text-body-xs-regular outline-none hover:bg-layer-1",
          { "text-placeholder": !draft, "cursor-not-allowed": disabled }
        )}
      />
      {!disabled && saved && (
        <button
          type="button"
          aria-label={`Clear ${label.toLowerCase()}`}
          className="hidden group-hover/time:inline"
          onClick={() => onChange(null)}
        >
          <CloseIcon className="h-2.5 w-2.5" />
        </button>
      )}
    </span>
  );
}
