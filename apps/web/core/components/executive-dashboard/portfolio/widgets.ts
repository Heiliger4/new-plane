import { useCallback, useEffect, useState } from "react";

/** The Overview's widgets, in the design's order, each with its width on the 12-column grid. */
export const PORTFOLIO_WIDGETS = [
  { key: "summary", label: "Summary", hint: "Headline, project strip and the four counters", span: 12 },
  { key: "health", label: "Portfolio health", hint: "Projects off track, at risk and on track", span: 12 },
  { key: "highlights", label: "Highlights", hint: "Three findings worth a look", span: 12 },
  { key: "pipeline", label: "Work pipeline", hint: "From all work to started and completed", span: 6 },
  { key: "remaining", label: "Remaining work", hint: "Open work per project", span: 6 },
  { key: "focus", label: "Where to focus", hint: "Scope against delivery", span: 7 },
  { key: "race", label: "Delivery race", hint: "Share of each project delivered", span: 5 },
  { key: "aging", label: "Overdue aging", hint: "How late the overdue work is", span: 4 },
  { key: "on_hold", label: "On hold", hint: "Paused work by reason", span: 4 },
  { key: "teamspaces", label: "Teamspaces", hint: "Teamspaces per project", span: 4 },
  { key: "workforce", label: "Workforce", hint: "Who has work under way", span: 6 },
  { key: "allocation", label: "Allocation", hint: "People per project", span: 6 },
] as const;

export type TPortfolioWidgetKey = (typeof PORTFOLIO_WIDGETS)[number]["key"];

export type TPortfolioWidgetSettings = { order: TPortfolioWidgetKey[]; hidden: TPortfolioWidgetKey[] };

const DEFAULT_SETTINGS: TPortfolioWidgetSettings = { order: PORTFOLIO_WIDGETS.map((widget) => widget.key), hidden: [] };

/** Saved widgets with any widget added since put at the end and any removed one dropped. */
const normalise = (saved: Partial<TPortfolioWidgetSettings> | null): TPortfolioWidgetSettings => {
  const known = new Set<string>(DEFAULT_SETTINGS.order);
  const order = (saved?.order ?? []).filter((key): key is TPortfolioWidgetKey => known.has(key));
  for (const key of DEFAULT_SETTINGS.order) if (!order.includes(key)) order.push(key);
  const hidden = (saved?.hidden ?? []).filter((key): key is TPortfolioWidgetKey => known.has(key));
  return { order, hidden };
};

/**
 * Which widgets a person shows on the Overview and in what order, kept in their browser per workspace (like the
 * Home page's widgets, each person arranges their own).
 */
export function usePortfolioWidgets(workspaceSlug: string) {
  const storageKey = `dashboard_widgets_${workspaceSlug}`;
  const read = useCallback((): TPortfolioWidgetSettings => {
    try {
      const raw = window.localStorage.getItem(storageKey);
      return normalise(raw ? (JSON.parse(raw) as Partial<TPortfolioWidgetSettings>) : null);
    } catch {
      return DEFAULT_SETTINGS;
    }
  }, [storageKey]);
  const [settings, setSettings] = useState<TPortfolioWidgetSettings>(read);
  useEffect(() => setSettings(read()), [read]);

  const save = useCallback(
    (next: TPortfolioWidgetSettings) => {
      setSettings(next);
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(next));
      } catch {
        // private windows and full storage: the choice lasts this visit
      }
    },
    [storageKey]
  );

  const toggle = (key: TPortfolioWidgetKey) =>
    save({
      ...settings,
      hidden: settings.hidden.includes(key)
        ? settings.hidden.filter((hidden) => hidden !== key)
        : [...settings.hidden, key],
    });

  const move = (key: TPortfolioWidgetKey, before: TPortfolioWidgetKey | null) => {
    const order = settings.order.filter((item) => item !== key);
    const index = before ? order.indexOf(before) : order.length;
    order.splice(index < 0 ? order.length : index, 0, key);
    save({ ...settings, order });
  };

  const visible = settings.order.filter((key) => !settings.hidden.includes(key));
  return { settings, visible, toggle, move, reset: () => save(DEFAULT_SETTINGS) };
}
