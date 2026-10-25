import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { PageIcon, TeamsIcon } from "@plane/propel/icons";
import { calculateTimeAgo } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";

type Props = { workspaceSlug: string; projectId: string };

const teamspaceService = new ProjectTeamspaceService();

/** Teamspace pages that were shared with the whole project, listed in the project's Pages. */
export const ProjectSharedTeamPages = observer(function ProjectSharedTeamPages(props: Props) {
  const { workspaceSlug, projectId } = props;
  const { getProjectById } = useProject();
  const isEnabled = !!getProjectById(projectId)?.teamspace_view;
  const { data: pages } = useSWR(isEnabled ? `PROJECT_SHARED_TEAM_PAGES_${projectId}` : null, () =>
    teamspaceService.getProjectSharedPages(workspaceSlug, projectId)
  );

  if (!isEnabled || !pages?.length) return null;

  return (
    <section className="max-h-[40%] flex-shrink-0 overflow-y-auto border-t border-subtle">
      <h3 className="flex items-center gap-2 px-page-x pt-3 pb-1 text-12 font-medium text-tertiary">
        <TeamsIcon className="h-3.5 w-3.5" /> Shared from teamspaces
      </h3>
      {pages.map((page) => (
        <Link
          key={page.id}
          href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${page.team}/pages/${page.id}`}
          className="flex items-center gap-3 px-page-x py-2.5 hover:bg-layer-1"
        >
          <PageIcon className="h-4 w-4 flex-shrink-0 text-tertiary" />
          <span className="min-w-0 flex-1 truncate text-13 text-primary">{page.name || "Untitled"}</span>
          <span className="text-12 text-tertiary">
            {page.team_name} · {calculateTimeAgo(page.updated_at)}
          </span>
        </Link>
      ))}
    </section>
  );
});
