import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { Trash2 } from "lucide-react";
import { EUserPermissionsLevel } from "@plane/constants";
import { ViewsIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EUserProjectRoles } from "@plane/types";
import { Loader } from "@plane/ui";
import { calculateTimeAgo } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUser, useUserPermissions } from "@/hooks/store/user";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

export const TeamspaceViewsList = observer(function TeamspaceViewsList(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const { fetchTeamViews, getTeamViewIds, teamViewMap, deleteTeamView } = useProjectTeamspace();
  const { getUserDetails } = useMember();
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const { isLoading, error } = useSWR(`PROJECT_TEAMSPACE_VIEWS_${teamspaceId}`, () =>
    fetchTeamViews(workspaceSlug, projectId, teamspaceId)
  );
  const viewIds = getTeamViewIds(teamspaceId);

  const handleDelete = async (viewId: string) => {
    try {
      await deleteTeamView(workspaceSlug, projectId, teamspaceId, viewId);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The view could not be deleted." });
    }
  };

  if (error)
    return <div className="grid h-full place-items-center text-13 text-secondary">Views could not be loaded.</div>;
  if (isLoading && viewIds.length === 0)
    return (
      <Loader className="space-y-2 px-page-x py-4">
        <Loader.Item height="48px" />
        <Loader.Item height="48px" />
      </Loader>
    );
  if (viewIds.length === 0)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-6 text-center">
        <ViewsIcon className="h-8 w-8 text-tertiary" />
        <p className="text-13 text-secondary">
          No team views yet. Filter the team&apos;s work items and choose &quot;Save view&quot; to keep them here.
        </p>
        <Link
          href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/work-items`}
          className="text-13 font-medium text-accent-primary"
        >
          Go to work items
        </Link>
      </div>
    );

  return (
    <div className="h-full overflow-y-auto">
      {viewIds.map((viewId) => {
        const view = teamViewMap[viewId];
        const canDelete = view.owned_by === currentUser?.id || isAdmin;
        return (
          <div
            key={viewId}
            className="group flex items-center gap-3 border-b border-subtle px-page-x py-3 hover:bg-layer-1"
          >
            <Link
              href={`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/views/${viewId}`}
              className="flex min-w-0 flex-1 items-center gap-2"
            >
              <ViewsIcon className="h-4 w-4 flex-shrink-0 text-tertiary" />
              <div className="min-w-0">
                <p className="truncate text-14 font-medium text-primary">{view.name}</p>
                {view.description && <p className="truncate text-12 text-tertiary">{view.description}</p>}
              </div>
            </Link>
            <span className="hidden text-12 text-tertiary sm:block">
              {getUserDetails(view.owned_by)?.display_name} · {calculateTimeAgo(view.created_at)}
            </span>
            {canDelete && (
              <button
                type="button"
                onClick={() => void handleDelete(viewId)}
                className="text-tertiary opacity-0 group-hover:opacity-100 hover:text-danger-primary"
                aria-label={`Delete view ${view.name}`}
              >
                <Trash2 className="h-4 w-4" />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
});
