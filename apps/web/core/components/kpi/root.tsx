import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Settings } from "lucide-react";
// local imports
import { KPILeaderboard } from "./leaderboard/root";
import { useKPICatalog } from "./use-kpi-catalog";

export const WorkspaceKPIRoot = observer(function WorkspaceKPIRoot(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const searchParams = useSearchParams();
  const { catalog } = useKPICatalog(workspaceSlug);

  return (
    <div className="flex h-full w-full flex-col gap-5 overflow-y-auto px-page-x py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-18 font-medium text-primary">Leaderboard & scorecards</h2>
          <p className="text-13 text-secondary">
            Teamspace members ranked by KPI score. Each teamspace scores with the template chosen in its settings.
          </p>
        </div>
        {catalog?.is_admin && (
          <Link
            href={`/${workspaceSlug}/settings/performance?tab=kpi-templates`}
            className="flex items-center gap-1 rounded-md border border-subtle px-2 py-1 text-12 text-secondary hover:bg-layer-1"
          >
            <Settings className="h-3.5 w-3.5" /> Configure KPI templates
          </Link>
        )}
      </div>
      <KPILeaderboard workspaceSlug={workspaceSlug} initialTeamId={searchParams.get("team") ?? undefined} />
    </div>
  );
});
