import { useRef, useState } from "react";
import { createPortal } from "react-dom";
import { usePopper } from "react-popper";
import { Combobox } from "@headlessui/react";
import { Check } from "lucide-react";
// plane imports
import { ChevronDownIcon, SearchIcon } from "@plane/propel/icons";
import { cn } from "@plane/utils";
// hooks
import { useDropdown } from "@/hooks/use-dropdown";

export type TQaSelectOption = {
  value: string;
  label: string;
  hint?: string;
  /** a colour dot before the label */ color?: string;
  /** shown before the label instead of a colour dot (an avatar ...) */
  icon?: React.ReactNode;
  /** shown at the end of the row (a "Lead" badge ...) */
  badge?: React.ReactNode;
};

type BaseProps = {
  options: TQaSelectOption[];
  /** shown when nothing is chosen */
  placeholder?: string;
  /** a short text before the value inside the button, like "Sort:" */
  prefix?: string;
  ariaLabel?: string;
  disabled?: boolean;
  /** "field" fills its form column; "inline" sizes to its text, for toolbars and filters */
  variant?: "field" | "inline";
  className?: string;
  /** the options come from a search the caller runs; the list is not filtered here */
  onSearch?: (query: string) => void;
};

type Props = BaseProps & { value: string; onChange: (value: string) => void };
type MultiProps = BaseProps & {
  value: string[];
  onChange: (value: string[]) => void;
  /** a first option meaning "all of them" (nothing chosen), with this label: picking it clears the choices */
  allLabel?: string;
};

const ALL = "__all";

function Marker(props: { option: TQaSelectOption }) {
  const { option } = props;
  if (option.icon) return <span className="flex flex-shrink-0 items-center">{option.icon}</span>;
  if (option.color)
    return <span className="size-2 flex-shrink-0 rounded-full" style={{ backgroundColor: option.color }} />;
  return null;
}

/**
 * The dropdown the work item properties use (button, popover with search, check on the chosen option), for QA.
 * It closes after a pick, also when several can be chosen.
 */
function QaDropdown(
  props: BaseProps & { selected: string[]; onPick: (value: string) => void; label: React.ReactNode }
) {
  const { options, disabled, variant = "field", selected, onPick } = props;
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [referenceElement, setReferenceElement] = useState<HTMLButtonElement | null>(null);
  const [popperElement, setPopperElement] = useState<HTMLDivElement | null>(null);
  const { styles, attributes } = usePopper(referenceElement, popperElement, {
    placement: "bottom-start",
    modifiers: [{ name: "preventOverflow", options: { padding: 12 } }],
  });
  const { handleClose, handleKeyDown, handleOnClick, searchInputKeyDown } = useDropdown({
    dropdownRef,
    inputRef,
    isOpen,
    query,
    setIsOpen,
    setQuery,
  });
  const words = query.trim().toLowerCase();
  const shown =
    words && !props.onSearch
      ? options.filter((o) => o.label.toLowerCase().includes(words) || o.hint?.toLowerCase().includes(words))
      : options;

  return (
    // oxlint-disable-next-line jsx-a11y/no-static-element-interactions -- the keys open, move through and close the list
    <Combobox
      as="div"
      ref={dropdownRef}
      value={null}
      onChange={(next: string | null) => {
        if (next === null) return;
        onPick(next);
        handleClose();
      }}
      disabled={disabled}
      onKeyDown={handleKeyDown}
      className={cn("relative", variant === "field" ? "w-full" : "w-auto min-w-0", props.className)}
    >
      <button
        ref={setReferenceElement}
        type="button"
        aria-label={props.ariaLabel}
        disabled={disabled}
        onClick={handleOnClick}
        className={cn(
          "flex h-8 items-center justify-between gap-2 rounded-md border border-subtle bg-surface-1 px-2.5 text-13",
          variant === "field" ? "w-full" : "max-w-full min-w-0",
          disabled ? "cursor-not-allowed text-secondary" : "cursor-pointer hover:bg-layer-transparent-hover",
          isOpen && "border-strong"
        )}
      >
        {props.label}
        {!disabled && <ChevronDownIcon className="size-3 flex-shrink-0 text-tertiary" aria-hidden="true" />}
      </button>
      {isOpen &&
        createPortal(
          <Combobox.Options data-prevent-outside-click static>
            <div
              ref={setPopperElement}
              style={styles.popper}
              {...attributes.popper}
              className="z-[60] my-1 w-56 rounded-md border-[0.5px] border-strong bg-surface-1 px-2 py-2.5 text-13 shadow-raised-200 focus:outline-none"
            >
              <div className="flex items-center gap-1.5 rounded-sm border border-subtle bg-surface-2 px-2">
                <SearchIcon className="size-3.5 text-placeholder" strokeWidth={1.5} />
                <Combobox.Input
                  as="input"
                  ref={inputRef}
                  className="w-full bg-transparent py-1 text-12 text-secondary placeholder:text-placeholder focus:outline-none"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    props.onSearch?.(e.target.value);
                  }}
                  placeholder="Search"
                  onKeyDown={searchInputKeyDown}
                />
              </div>
              <div className="mt-2 max-h-56 space-y-0.5 overflow-y-auto">
                {shown.length ? (
                  shown.map((option) => (
                    <Combobox.Option
                      key={option.value || "__empty"}
                      value={option.value}
                      className={({ active }) =>
                        cn(
                          "flex w-full cursor-pointer items-center gap-2 rounded-sm px-1.5 py-1.5 select-none",
                          active && "bg-layer-transparent-hover",
                          selected.includes(option.value) ? "text-primary" : "text-secondary"
                        )
                      }
                    >
                      <Marker option={option} />
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="truncate">{option.label}</span>
                        {option.hint && <span className="truncate text-11 text-tertiary">{option.hint}</span>}
                      </span>
                      {option.badge}
                      {selected.includes(option.value) && <Check className="size-3.5 flex-shrink-0" />}
                    </Combobox.Option>
                  ))
                ) : (
                  <p className="px-1.5 py-1 text-12 text-placeholder italic">No matches</p>
                )}
              </div>
            </div>
          </Combobox.Options>,
          // inside a dialog the list goes in its panel, so a pick is not a click outside the dialog
          referenceElement?.closest<HTMLElement>('[id^="headlessui-dialog-panel"]') ?? document.body
        )}
    </Combobox>
  );
}

/** A QA dropdown with one choice. */
export function QaSelect(props: Props) {
  const { value, onChange, options, placeholder = "Choose…", prefix } = props;
  const chosen = options.find((o) => o.value === value);
  return (
    <QaDropdown
      {...props}
      selected={chosen ? [value] : []}
      onPick={onChange}
      label={
        <span className="flex min-w-0 items-center gap-1.5">
          {prefix && <span className="text-tertiary">{prefix}</span>}
          {chosen && <Marker option={chosen} />}
          <span className={cn("truncate", chosen ? "text-primary" : "text-placeholder")}>
            {chosen?.label ?? placeholder}
          </span>
        </span>
      }
    />
  );
}

/** A QA dropdown with several choices: each pick adds or removes one, and closes it. */
export function QaMultiSelect(props: MultiProps) {
  const { value, onChange, options, allLabel, placeholder = allLabel ?? "Choose…" } = props;
  const chosen = options.filter((o) => value.includes(o.value));
  return (
    <QaDropdown
      {...props}
      options={allLabel ? [{ value: ALL, label: allLabel }, ...options] : options}
      selected={allLabel && !value.length ? [ALL] : value}
      onPick={(picked) => {
        if (picked === ALL) onChange([]);
        else onChange(value.includes(picked) ? value.filter((v) => v !== picked) : [...value, picked]);
      }}
      label={
        <span className="flex min-w-0 items-center gap-1.5">
          {chosen.length ? (
            <>
              {chosen.slice(0, 3).map((o) => (
                <Marker key={o.value} option={o} />
              ))}
              <span className="truncate text-primary">
                {chosen.length === 1 ? chosen[0].label : `${chosen.length} selected`}
              </span>
            </>
          ) : (
            <span className="truncate text-placeholder">{placeholder}</span>
          )}
        </span>
      }
    />
  );
}
