import type { LucideIcon } from "lucide-react";
import { Activity, Bug, CalendarClock, Gauge, Handshake, ShieldCheck, Sparkles, Star } from "lucide-react";
import type { TKPIDataSource } from "@plane/types";

/**
 * Presentation for KPI dimensions and data sources. The templates and dimensions themselves come from the API
 * registry; a dimension registered later without an entry here renders with the generic fallback.
 */
type TDimensionPresentation = { icon: LucideIcon; colorClassName: string; color: string };

const DIMENSION_PRESENTATION: Record<string, TDimensionPresentation> = {
  delivery: { icon: CalendarClock, colorClassName: "text-[#06b6d4]", color: "#06b6d4" },
  engineering_quality: { icon: Sparkles, colorClassName: "text-[#10b981]", color: "#10b981" },
  testing: { icon: Bug, colorClassName: "text-[#f59e0b]", color: "#f59e0b" },
  stability: { icon: Activity, colorClassName: "text-[#6366f1]", color: "#6366f1" },
  security: { icon: ShieldCheck, colorClassName: "text-[#f43f5e]", color: "#f43f5e" },
  collaboration: { icon: Handshake, colorClassName: "text-[#a855f7]", color: "#a855f7" },
  lead_rating: { icon: Star, colorClassName: "text-[#ec4899]", color: "#ec4899" },
};

const FALLBACK_DIMENSION: TDimensionPresentation = { icon: Gauge, colorClassName: "text-secondary", color: "#94a3b8" };

/** Presentation by formula key (a dimension looks like the formula that scores it). */
export const getDimensionPresentation = (formulaKey: string): TDimensionPresentation =>
  DIMENSION_PRESENTATION[formulaKey] ?? FALLBACK_DIMENSION;

const DATA_SOURCE_LABELS: Record<string, string> = {
  work_items: "Work items",
  rating: "Lead rating",
  issue_tracker: "Issue Tracker API",
  incident_management: "Incident Management API",
  security_scanner: "Security Scanner API",
};

export const getDataSourceLabel = (source: TKPIDataSource): string => DATA_SOURCE_LABELS[source] ?? source;

/** `2026-10` for the month containing the date */
export const toMonthValue = (date: Date): string =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;

export const formatPoints = (value: number | string | null | undefined): string => {
  if (value === null || value === undefined || value === "") return "-";
  const number = Number(value);
  return Number.isInteger(number) ? number.toString() : number.toFixed(1);
};
