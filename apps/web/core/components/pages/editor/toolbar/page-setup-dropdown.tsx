import { Fragment, useState } from "react";
import { createPortal } from "react-dom";
import { usePopper } from "react-popper";
import { Popover, Transition } from "@headlessui/react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Check,
  ChevronDown,
  FileText,
  Hash,
  PanelBottom,
  PanelTop,
  RectangleHorizontal,
  RectangleVertical,
  ScrollText,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
// plane imports
import type { TEditorPageNumbers, TEditorPageOrientation } from "@plane/editor";
import { cn } from "@plane/utils";
// hooks
import { usePageFilters } from "@/hooks/use-page-filters";
// local
import { PAGE_SIZES, pageSizeOf } from "../page-setup";

function Choice(props: {
  icon: LucideIcon;
  label: string;
  hint?: string;
  selected: boolean;
  disabled?: boolean;
  onSelect: () => void;
}) {
  const { icon: Icon, label, hint, selected, disabled, onSelect } = props;
  return (
    <button
      type="button"
      aria-pressed={selected}
      disabled={disabled}
      onClick={onSelect}
      className={cn(
        "flex flex-1 flex-col items-center gap-1 rounded-md border px-2 py-2 text-12 transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        selected
          ? "border-accent-strong bg-accent-primary/10 text-accent-primary"
          : "border-subtle text-secondary hover:bg-layer-1"
      )}
    >
      <Icon className="size-4" />
      <span className="font-medium">{label}</span>
      {hint && <span className="text-10 text-tertiary">{hint}</span>}
    </button>
  );
}

const ORIENTATIONS: { key: TEditorPageOrientation; label: string; icon: LucideIcon }[] = [
  { key: "portrait", label: "Portrait", icon: RectangleVertical },
  { key: "landscape", label: "Landscape", icon: RectangleHorizontal },
];

const PAGE_NUMBER_POSITIONS: { key: "none" | TEditorPageNumbers["position"]; label: string; icon: LucideIcon }[] = [
  { key: "none", label: "None", icon: Hash },
  { key: "top", label: "Header", icon: PanelTop },
  { key: "bottom", label: "Footer", icon: PanelBottom },
];

const PAGE_NUMBER_ALIGNS: { key: TEditorPageNumbers["align"]; label: string; icon: LucideIcon }[] = [
  { key: "left", label: "Left", icon: AlignLeft },
  { key: "center", label: "Centre", icon: AlignCenter },
  { key: "right", label: "Right", icon: AlignRight },
];

/**
 * Page setup, in the page's toolbar: pages on paper (A3, A4, A5, Letter, Legal; portrait or landscape) as in Google
 * Docs, or one long pageless page. A PDF export uses the same paper.
 */
export function PageSetupDropdown() {
  const {
    isPaged,
    handlePaged,
    orientation,
    handleOrientation,
    pageSize,
    handlePageSize,
    pageNumbers,
    handlePageNumbers,
  } = usePageFilters();
  const numbers = pageNumbers ?? { position: "bottom" as const, align: "right" as const };
  const setNumbers = (change: Partial<TEditorPageNumbers>) => handlePageNumbers({ ...numbers, ...change });
  const paper = pageSizeOf(pageSize);
  const summary = isPaged ? paper.label : "Pageless";
  const SummaryIcon = !isPaged ? ScrollText : orientation === "landscape" ? RectangleHorizontal : RectangleVertical;
  // the panel opens over the page, outside the toolbar strip (which would cut it off)
  const [buttonElement, setButtonElement] = useState<HTMLButtonElement | null>(null);
  const [panelElement, setPanelElement] = useState<HTMLDivElement | null>(null);
  const { styles, attributes } = usePopper(buttonElement, panelElement, {
    placement: "bottom-end",
    modifiers: [{ name: "offset", options: { offset: [0, 6] } }],
  });

  return (
    <Popover className="relative">
      <Popover.Button
        ref={setButtonElement}
        className="flex h-7 items-center gap-1.5 rounded-sm border-[0.5px] border-strong px-2 text-12 text-secondary transition-colors outline-none hover:bg-layer-transparent-hover hover:text-primary"
        title="Page setup"
        aria-label={`Page setup: ${isPaged ? `${paper.label}, ${orientation}` : "pageless"}`}
      >
        <SummaryIcon className="size-3.5" />
        <span className="whitespace-nowrap">{summary}</span>
        <ChevronDown className="size-3" />
      </Popover.Button>
      {createPortal(
        <Transition
          as={Fragment}
          enter="transition ease-out duration-100"
          enterFrom="opacity-0 translate-y-1"
          enterTo="opacity-100 translate-y-0"
          leave="transition ease-in duration-75"
          leaveFrom="opacity-100"
          leaveTo="opacity-0"
        >
          <Popover.Panel
            ref={setPanelElement}
            style={styles.popper}
            {...attributes.popper}
            className="z-[100] w-72 space-y-3 rounded-lg border border-subtle bg-surface-1 p-3 shadow-raised-200"
          >
            <div>
              <p className="mb-1.5 text-11 font-medium tracking-wide text-tertiary uppercase">Layout</p>
              <div className="flex gap-2">
                <Choice
                  icon={FileText}
                  label="Pages"
                  hint="On paper, like Google Docs"
                  selected={isPaged}
                  onSelect={() => handlePaged(true)}
                />
                <Choice
                  icon={ScrollText}
                  label="Pageless"
                  hint="One long page"
                  selected={!isPaged}
                  onSelect={() => handlePaged(false)}
                />
              </div>
            </div>
            <div>
              <p className="mb-1.5 text-11 font-medium tracking-wide text-tertiary uppercase">Orientation</p>
              <div className="flex gap-2">
                {ORIENTATIONS.map((option) => (
                  <Choice
                    key={option.key}
                    icon={option.icon}
                    label={option.label}
                    selected={isPaged && orientation === option.key}
                    disabled={!isPaged}
                    onSelect={() => handleOrientation(option.key)}
                  />
                ))}
              </div>
            </div>
            <div>
              <p className="mb-1.5 text-11 font-medium tracking-wide text-tertiary uppercase">Page numbers</p>
              <div className="flex gap-2">
                {PAGE_NUMBER_POSITIONS.map((option) => (
                  <Choice
                    key={option.key}
                    icon={option.icon}
                    label={option.label}
                    selected={option.key === "none" ? !pageNumbers : pageNumbers?.position === option.key}
                    disabled={!isPaged}
                    onSelect={() =>
                      option.key === "none" ? handlePageNumbers(null) : setNumbers({ position: option.key })
                    }
                  />
                ))}
              </div>
              {pageNumbers && isPaged && (
                <div className="mt-2 flex items-center gap-2">
                  <div
                    className="flex flex-1 rounded-md border border-subtle p-0.5"
                    role="group"
                    aria-label="Alignment"
                  >
                    {PAGE_NUMBER_ALIGNS.map((option) => (
                      <button
                        key={option.key}
                        type="button"
                        title={option.label}
                        aria-pressed={pageNumbers.align === option.key}
                        onClick={() => setNumbers({ align: option.key })}
                        className={cn(
                          "grid flex-1 place-items-center rounded-sm py-1 text-secondary hover:bg-layer-1",
                          {
                            "bg-accent-primary/10 text-accent-primary": pageNumbers.align === option.key,
                          }
                        )}
                      >
                        <option.icon className="size-3.5" />
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {pageNumbers && isPaged && (
                // numbering starts on this page with 1; the pages before it (a cover, contents) show none
                <label className="mt-2 flex items-center gap-2 text-12 text-secondary">
                  Start on page
                  <input
                    type="number"
                    min={1}
                    max={999}
                    value={pageNumbers.startPage ?? 1}
                    onChange={(event) => {
                      const value = Math.min(999, Math.max(1, Math.floor(Number(event.target.value) || 1)));
                      setNumbers({ startPage: value });
                    }}
                    className="w-16 rounded-md border border-subtle bg-surface-1 px-2 py-1 text-12 text-primary"
                    aria-label="Page numbering starts on page"
                  />
                  <span className="text-11 text-tertiary">
                    {(pageNumbers.startPage ?? 1) > 1
                      ? `pages 1 to ${(pageNumbers.startPage ?? 1) - 1} have no number`
                      : "numbered from the first page"}
                  </span>
                </label>
              )}
            </div>
            <div>
              <p className="mb-1 text-11 font-medium tracking-wide text-tertiary uppercase">Paper size</p>
              <ul>
                {PAGE_SIZES.map((size) => {
                  const selected = size.key === paper.key;
                  return (
                    <li key={size.key}>
                      <button
                        type="button"
                        aria-pressed={selected}
                        disabled={!isPaged}
                        onClick={() => handlePageSize(size.key)}
                        className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-13 text-secondary hover:bg-layer-1 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        <span className="grid size-4 place-items-center">
                          {selected && <Check className="size-3.5 text-accent-primary" />}
                        </span>
                        <span className={cn("flex-1", { "font-medium text-primary": selected })}>{size.label}</span>
                        <span className="text-11 text-tertiary">{size.hint}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          </Popover.Panel>
        </Transition>,
        document.body
      )}
    </Popover>
  );
}
