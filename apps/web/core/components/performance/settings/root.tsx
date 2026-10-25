import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Loader } from "@plane/ui";
import { cn } from "@plane/utils";
// components
import { KPILeaderboard } from "@/components/kpi/leaderboard/root";
import { KPITemplateSettings } from "@/components/kpi/settings/root";
import { KPIGlobalSettings } from "@/components/kpi/settings/global-settings";
// hooks
import { usePerformance } from "@/hooks/store/use-performance";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { SpotlightSettings } from "./spotlight-settings";

type Props = {
  workspaceSlug: string;
};

type TTab = "leaderboard" | "kpi-templates" | "global" | "spotlight";

const TABS: { key: TTab; label: string }[] = [
  { key: "kpi-templates", label: "KPI templates" },
  { key: "global", label: "Global settings" },
  { key: "spotlight", label: "Employee of the Month" },
  { key: "leaderboard", label: "Leaderboard & scorecards" },
];

export const PerformanceSettingsRoot = observer(function PerformanceSettingsRoot(props: Props) {
  const { workspaceSlug } = props;
  // router
  const router = useAppRouter();
  const searchParams = useSearchParams();
  // store hooks
  const { settingsMap, fetchSettings } = usePerformance();
  // derived values
  const settings = settingsMap[workspaceSlug];
  const isAdmin = !!settings?.is_admin;
  const requestedTab = searchParams.get("tab") as TTab | null;
  const activeTab: TTab = TABS.some((tab) => tab.key === requestedTab) ? (requestedTab as TTab) : "kpi-templates";

  useSWR(`PERFORMANCE_SETTINGS_${workspaceSlug}`, () => fetchSettings(workspaceSlug));

  if (!settings)
    return (
      <Loader className="space-y-3">
        <Loader.Item height="36px" />
        <Loader.Item height="120px" />
      </Loader>
    );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center gap-1 border-b border-subtle">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => router.push(`/${workspaceSlug}/settings/performance?tab=${tab.key}`)}
            className={cn(
              "-mb-px border-b-2 px-3 py-2 text-13 font-medium transition-colors",
              activeTab === tab.key
                ? "border-accent-strong text-primary"
                : "border-transparent text-tertiary hover:text-secondary"
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {!isAdmin && activeTab === "spotlight" && (
        <p className="rounded-md bg-layer-1 px-3 py-2 text-13 text-secondary">
          You can view this configuration. Only workspace admins can change it.
        </p>
      )}
      {activeTab === "kpi-templates" && <KPITemplateSettings workspaceSlug={workspaceSlug} />}
      {activeTab === "leaderboard" && (
        <KPILeaderboard workspaceSlug={workspaceSlug} initialTeamId={searchParams.get("team") ?? undefined} />
      )}
      {activeTab === "global" && <KPIGlobalSettings workspaceSlug={workspaceSlug} />}
      {activeTab === "spotlight" && <SpotlightSettings workspaceSlug={workspaceSlug} isAdmin={isAdmin} />}
    </div>
  );
});
