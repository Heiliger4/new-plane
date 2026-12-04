import { useEffect, useRef, useState } from "react";
import { usePopper } from "react-popper";
import { Clock } from "lucide-react";
import { Combobox, Portal } from "@headlessui/react";
import { CloseIcon } from "@plane/propel/icons";
import { ComboDropDown } from "@plane/ui";
import { cn } from "@plane/utils";
import { sortBy } from "lodash-es";
// hooks
import { useDropdown } from "@/hooks/use-dropdown";

type Props = {
  /** "HH:MM" or "HH:MM:SS" (as the API returns it), or null for no time */
  value: string | null | undefined;
  /** called with "HH:MM" (24-hour), or null when the time is cleared */
  onChange: (value: string | null) => void;
  disabled?: boolean;
  className?: string;
  /** what the field is called, e.g. "Due time" */
  label: string;
};

type TParts = { hour: number; minute: number; pm: boolean };

const HOURS = [12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
const MINUTE_STEPS = Array.from({ length: 12 }, (_, index) => index * 5);

/** "09:30:00" → "09:30"; anything else → "" */
export const toTimeText = (value: string | null | undefined): string =>
  value && /^\d{2}:\d{2}/.test(value) ? value.slice(0, 5) : "";

const toParts = (text: string): TParts | null => {
  if (!text) return null;
  const [hours, minutes] = text.split(":").map(Number);
  return { hour: hours % 12 === 0 ? 12 : hours % 12, minute: minutes, pm: hours >= 12 };
};

const fromParts = ({ hour, minute, pm }: TParts): string => {
  const hours = (hour % 12) + (pm ? 12 : 0);
  return `${String(hours).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
};

/** "17:30" → "5:30 PM" */
export const formatTime = (value: string | null | undefined): string => {
  const parts = toParts(toTimeText(value));
  if (!parts) return "";
  return `${parts.hour}:${String(parts.minute).padStart(2, "0")} ${parts.pm ? "PM" : "AM"}`;
};

/** What someone types: "17:30", "5:30 pm", "5pm", "0930" → "HH:MM", or null when it isn't a time */
export const parseTypedTime = (input: string): string | null => {
  const match = input
    .trim()
    .toLowerCase()
    .match(/^(\d{1,2})(?::?(\d{2}))?\s*(am|pm|a|p)?$/);
  if (!match) return null;
  let hours = Number(match[1]);
  const minutes = match[2] ? Number(match[2]) : 0;
  const period = match[3]?.[0];
  if (minutes > 59) return null;
  if (period) {
    if (hours < 1 || hours > 12) return null;
    hours = (hours % 12) + (period === "p" ? 12 : 0);
  } else if (hours > 23) return null;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
};

/**
 * The hours and minutes of a start or due date, picked from the app's own dropdown (hours, minutes in 5-minute
 * steps, AM/PM, or typed). It saves once, when the dropdown closes, not on every click.
 */
export function TimeInput(props: Props) {
  const { value, onChange, disabled = false, className, label } = props;
  const saved = toTimeText(value);
  const [isOpen, setIsOpen] = useState(false);
  const [draft, setDraft] = useState(saved);
  const [typed, setTyped] = useState("");
  // the latest pick, read when the dropdown closes (the outside-click handler may hold an older render's closure)
  const draftRef = useRef(saved);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const [referenceElement, setReferenceElement] = useState<HTMLButtonElement | null>(null);
  const [popperElement, setPopperElement] = useState<HTMLDivElement | null>(null);
  const { styles, attributes } = usePopper(referenceElement, popperElement, {
    placement: "bottom-start",
    modifiers: [{ name: "preventOverflow", options: { padding: 12 } }],
  });

  useEffect(() => {
    if (isOpen) return;
    setDraft(saved);
    draftRef.current = saved;
  }, [saved, isOpen]);

  const pick = (next: string) => {
    setDraft(next);
    draftRef.current = next;
  };

  const commit = () => {
    const next = draftRef.current;
    setTyped("");
    if (next !== saved) onChange(next || null);
  };

  const { handleClose, handleKeyDown, handleOnClick } = useDropdown({
    dropdownRef,
    isOpen,
    onClose: commit,
    setIsOpen,
  });

  const parts = toParts(draft) ?? { hour: 9, minute: 0, pm: false };
  const minutes = MINUTE_STEPS.includes(parts.minute) ? MINUTE_STEPS : sortBy([...MINUTE_STEPS, parts.minute]);

  const option = (selected: boolean) =>
    cn(
      "flex h-7 w-11 flex-shrink-0 cursor-pointer items-center justify-center rounded-sm text-body-xs-medium text-secondary hover:bg-layer-1 hover:text-primary",
      { "bg-accent-primary text-on-color hover:bg-accent-primary hover:text-on-color": selected }
    );

  const button = (
    <button
      type="button"
      ref={setReferenceElement}
      aria-label={label}
      disabled={disabled}
      onClick={handleOnClick}
      className={cn(
        "group/time flex h-6 items-center gap-1 rounded-sm px-1 text-body-xs-regular whitespace-nowrap outline-none",
        disabled ? "cursor-not-allowed" : "cursor-pointer hover:bg-layer-1",
        saved ? "text-primary" : "text-placeholder"
      )}
    >
      <Clock className="h-3 w-3 flex-shrink-0" />
      <span>{saved ? formatTime(saved) : "Time"}</span>
      {!disabled && saved && (
        <CloseIcon
          className="hidden h-2.5 w-2.5 flex-shrink-0 group-hover/time:inline"
          aria-label={`Clear ${label.toLowerCase()}`}
          onClick={(e) => {
            e.stopPropagation();
            e.preventDefault();
            pick("");
            onChange(null);
          }}
        />
      )}
    </button>
  );

  return (
    // the dropdown's keyboard handling lives on its wrapper, as in every dropdown here
    // oxlint-disable-next-line jsx_a11y/no-static-element-interactions
    <ComboDropDown
      as="div"
      ref={dropdownRef}
      className={cn("flex-shrink-0", className)}
      onKeyDown={handleKeyDown}
      button={button}
      disabled={disabled}
      renderByDefault
    >
      {isOpen && (
        <Portal>
          <Combobox.Options data-prevent-outside-click static>
            <div
              className="z-30 my-1 w-52 overflow-hidden rounded-md border-[0.5px] border-strong bg-surface-1 p-2 shadow-raised-200"
              ref={setPopperElement}
              style={styles.popper}
              {...attributes.popper}
            >
              <input
                type="text"
                value={typed}
                placeholder="Type a time, e.g. 5:30 pm"
                aria-label={`${label}, typed`}
                onChange={(e) => {
                  setTyped(e.target.value);
                  const parsed = parseTypedTime(e.target.value);
                  if (parsed) pick(parsed);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    e.stopPropagation();
                    handleClose();
                  }
                }}
                className="mb-2 w-full rounded-sm border-[0.5px] border-subtle bg-layer-1 px-2 py-1 text-body-xs-regular text-primary outline-none placeholder:text-placeholder focus:border-strong"
              />
              <div className="flex gap-1">
                <div className="flex max-h-48 flex-col gap-0.5 overflow-y-auto" aria-label="Hour">
                  {HOURS.map((hour) => (
                    <button
                      key={hour}
                      type="button"
                      className={option(!!draft && parts.hour === hour)}
                      onClick={() => pick(fromParts({ ...parts, hour }))}
                    >
                      {String(hour).padStart(2, "0")}
                    </button>
                  ))}
                </div>
                <div className="flex max-h-48 flex-col gap-0.5 overflow-y-auto" aria-label="Minute">
                  {minutes.map((minute) => (
                    <button
                      key={minute}
                      type="button"
                      className={option(!!draft && parts.minute === minute)}
                      onClick={() => pick(fromParts({ ...parts, minute }))}
                    >
                      {String(minute).padStart(2, "0")}
                    </button>
                  ))}
                </div>
                <div className="flex flex-col gap-0.5" aria-label="AM or PM">
                  {[false, true].map((pm) => (
                    <button
                      key={pm ? "pm" : "am"}
                      type="button"
                      className={option(!!draft && parts.pm === pm)}
                      onClick={() => pick(fromParts({ ...parts, pm }))}
                    >
                      {pm ? "PM" : "AM"}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mt-2 flex items-center justify-between border-t border-subtle pt-2">
                <button
                  type="button"
                  className="text-body-xs-medium text-tertiary hover:text-primary"
                  onClick={() => {
                    pick("");
                    handleClose();
                  }}
                >
                  Clear
                </button>
                <button
                  type="button"
                  className="rounded-sm bg-accent-primary px-2 py-1 text-body-xs-medium text-on-color"
                  onClick={handleClose}
                >
                  Done
                </button>
              </div>
            </div>
          </Combobox.Options>
        </Portal>
      )}
    </ComboDropDown>
  );
}
