import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import type { CalendarProps } from "@plane/propel/calendar";
import { ChevronLeftIcon } from "@plane/propel/icons";
import { cn } from "@plane/utils";

type TCalendarComponents = NonNullable<CalendarProps["components"]>;
type DropdownProps = Parameters<NonNullable<TCalendarComponents["Dropdown"]>>[0];

/**
 * The month and year pickers in the calendar header. The browser's own <select> list opened outside the page,
 * unstyled, and flickered shut inside modals and dropdowns (it opened only on the second click); this list is part
 * of the page, themed, and closes on a pick, a click elsewhere or Escape.
 */
function CalendarSelect(props: DropdownProps) {
  const { options = [], value, onChange, disabled, "aria-label": ariaLabel } = props;
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);
  const selected = options.find((option) => option.value === Number(value));

  useEffect(() => {
    if (!isOpen) return;
    // start the list at the current choice
    listRef.current?.querySelector<HTMLElement>("[data-selected='true']")?.scrollIntoView({ block: "center" });
    const onMouseDown = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setIsOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        // only this list closes, not the calendar or the modal around it
        event.stopPropagation();
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown, true);
    };
  }, [isOpen]);

  const choose = (optionValue: number) => {
    setIsOpen(false);
    // DayPicker reads the new month or year from event.target.value, as it would from its own <select>
    onChange?.({ target: { value: String(optionValue) } } as unknown as ChangeEvent<HTMLSelectElement>);
  };

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        disabled={disabled}
        onClick={() => setIsOpen((open) => !open)}
        className="flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-14 font-semibold text-primary hover:bg-layer-1 disabled:cursor-not-allowed"
      >
        {selected?.label}
        <ChevronLeftIcon className={cn("size-3.5 -rotate-90 transition-transform", { "rotate-90": isOpen })} />
      </button>
      {isOpen && (
        <div
          ref={listRef}
          role="listbox"
          aria-label={ariaLabel}
          className="absolute top-full left-0 z-40 mt-1 max-h-56 min-w-full overflow-y-auto rounded-md border border-subtle bg-surface-1 py-1 shadow-raised-200"
        >
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              role="option"
              aria-selected={option.value === selected?.value}
              data-selected={option.value === selected?.value}
              disabled={option.disabled}
              onClick={() => choose(option.value)}
              className={cn(
                "block w-full px-3 py-1 text-left text-13 whitespace-nowrap text-secondary hover:bg-layer-1 disabled:cursor-not-allowed disabled:text-placeholder",
                { "bg-layer-1 font-medium text-primary": option.value === selected?.value }
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function CalendarChevron({ className, orientation }: { className?: string; orientation?: string }) {
  return (
    <ChevronLeftIcon
      className={cn(
        "size-4",
        { "rotate-180": orientation === "right", "-rotate-90": orientation === "down" },
        className
      )}
    />
  );
}

/** Components for <Calendar components={...}>: replaces DayPicker's native month and year <select>s. */
export const CALENDAR_COMPONENTS: TCalendarComponents = {
  Dropdown: CalendarSelect,
  Chevron: CalendarChevron,
};
