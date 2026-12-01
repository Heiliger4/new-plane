import { useState } from "react";
import { GripVertical } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { EModalPosition, EModalWidth, ModalCore, ToggleSwitch } from "@plane/ui";
import { cn } from "@plane/utils";
// local
import type { TPortfolioWidgetKey, TPortfolioWidgetSettings } from "./widgets";
import { PORTFOLIO_WIDGETS } from "./widgets";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  settings: TPortfolioWidgetSettings;
  onToggle: (key: TPortfolioWidgetKey) => void;
  onMove: (key: TPortfolioWidgetKey, before: TPortfolioWidgetKey | null) => void;
  onReset: () => void;
};

/** Manage widgets, as on the Home page: drag a widget to reorder it, switch it on or off. */
export function ManageWidgetsModal(props: Props) {
  const { isOpen, onClose, settings, onToggle, onMove, onReset } = props;
  const [dragging, setDragging] = useState<TPortfolioWidgetKey | null>(null);
  const [over, setOver] = useState<TPortfolioWidgetKey | null>(null);
  const byKey = Object.fromEntries(PORTFOLIO_WIDGETS.map((widget) => [widget.key, widget]));

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.CENTER} width={EModalWidth.MD}>
      <div className="p-5">
        <h3 className="text-16 font-semibold text-primary">Manage widgets</h3>
        <p className="mt-0.5 text-12 text-tertiary">Drag to reorder. Only you see your arrangement.</p>
        <ul className="mt-4 space-y-1">
          {settings.order.map((key) => {
            const widget = byKey[key];
            const shown = !settings.hidden.includes(key);
            return (
              <li
                key={key}
                draggable
                onDragStart={() => setDragging(key)}
                onDragEnd={() => {
                  setDragging(null);
                  setOver(null);
                }}
                onDragOver={(event) => {
                  event.preventDefault();
                  setOver(key);
                }}
                onDrop={(event) => {
                  event.preventDefault();
                  if (dragging && dragging !== key) onMove(dragging, key);
                  setDragging(null);
                  setOver(null);
                }}
                className={cn(
                  "flex items-center gap-3 rounded-md px-2 py-2 transition-colors hover:bg-layer-1",
                  dragging === key && "opacity-50",
                  over === key && dragging && dragging !== key && "border-t-2 border-accent-strong"
                )}
              >
                <GripVertical className="size-4 flex-shrink-0 cursor-grab text-placeholder" aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block text-13 font-medium text-primary">{widget.label}</span>
                  <span className="block truncate text-11 text-tertiary">{widget.hint}</span>
                </span>
                <ToggleSwitch value={shown} onChange={() => onToggle(key)} label={`Show ${widget.label}`} />
              </li>
            );
          })}
        </ul>
        <div className="mt-5 flex items-center justify-between">
          <button type="button" onClick={onReset} className="text-12 text-tertiary hover:text-secondary">
            Reset to the default
          </button>
          <Button variant="secondary" size="sm" onClick={onClose}>
            Done
          </Button>
        </div>
      </div>
    </ModalCore>
  );
}
