// plane package imports
import React from "react";
import type { LucideIcon } from "lucide-react";
import {
  Archive,
  CheckCircle2,
  Circle,
  FolderKanban,
  Inbox,
  Layers,
  PlayCircle,
  RefreshCcw,
  ShieldCheck,
  User,
  UserPlus,
  Users,
} from "lucide-react";
import type { IAnalyticsResponseFields } from "@plane/types";
import { BRAND } from "@/components/branding/eaglelion";
import { Loader } from "@plane/ui";

export type InsightCardProps = {
  data?: IAnalyticsResponseFields;
  label: string;
  isLoading?: boolean;
  /** the insight's key, which picks its icon and colour */
  insightKey?: string;
  /** when set, the tile shows its share of this total */
  total?: number;
};

// icon and an Eaglelion colour for each insight
const LOOKS: Record<string, { icon: LucideIcon; rgb: string }> = {
  total_users: { icon: Users, rgb: BRAND.maroon },
  total_admins: { icon: ShieldCheck, rgb: BRAND.gold },
  total_members: { icon: User, rgb: BRAND.rust },
  total_guests: { icon: UserPlus, rgb: BRAND.sand },
  total_projects: { icon: FolderKanban, rgb: BRAND.bronze },
  total_work_items: { icon: Layers, rgb: BRAND.maroon },
  total_cycles: { icon: RefreshCcw, rgb: BRAND.gold },
  total_intake: { icon: Inbox, rgb: BRAND.rose },
  started_work_items: { icon: PlayCircle, rgb: BRAND.gold },
  backlog_work_items: { icon: Archive, rgb: BRAND.bronze },
  un_started_work_items: { icon: Circle, rgb: BRAND.rose },
  completed_work_items: { icon: CheckCircle2, rgb: BRAND.maroon },
};

function InsightCard(props: InsightCardProps) {
  const { data, label, isLoading = false, insightKey, total } = props;
  const count = data?.count ?? 0;
  const look = (insightKey && LOOKS[insightKey]) || { icon: Layers, rgb: BRAND.maroon };
  const share = total ? Math.round((count / total) * 100) : null;

  return (
    <div
      className="relative flex min-w-0 flex-col gap-4 overflow-hidden rounded-2xl border border-subtle bg-layer-1 p-4 md:p-5"
      style={{ backgroundImage: `radial-gradient(circle at 100% 0%, rgba(${look.rgb},0.12), transparent 55%)` }}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-12 text-secondary">{label}</span>
        <span
          className="grid h-8 w-8 flex-shrink-0 place-items-center rounded-lg"
          style={{ background: `rgba(${look.rgb},0.14)`, color: `rgb(${look.rgb})` }}
        >
          <look.icon className="h-4 w-4" />
        </span>
      </div>
      {!isLoading ? (
        <div>
          <p className="text-28 leading-none font-bold tracking-tight text-primary tabular-nums">
            {count.toLocaleString()}
          </p>
          {share !== null && (
            <div className="mt-3 flex items-center gap-2">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-layer-3">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${Math.min(100, share)}%`, background: `rgb(${look.rgb})` }}
                />
              </div>
              <span className="text-11 text-tertiary tabular-nums">{share}%</span>
            </div>
          )}
        </div>
      ) : (
        <Loader.Item height="40px" width="100%" />
      )}
    </div>
  );
}

export default InsightCard;
