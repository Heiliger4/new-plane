import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
import { EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { PageIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EUserProjectRoles } from "@plane/types";
import { Loader } from "@plane/ui";
import { calculateTimeAgo } from "@plane/utils";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useUser, useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import { getTeamPageAccessOption } from "./access";

type Props = { workspaceSlug: string; projectId: string; teamspaceId: string };

export const TeamspacePagesList = observer(function TeamspacePagesList(props: Props) {
  const { workspaceSlug, projectId, teamspaceId } = props;
  const [isCreating, setIsCreating] = useState(false);
  const router = useAppRouter();
  const { fetchTeamPages, getTeamPageIds, teamPageMap, createTeamPage, getTeamspaceById } = useProjectTeamspace();
  const { getUserDetails } = useMember();
  const { data: currentUser } = useUser();
  const { allowPermissions } = useUserPermissions();
  const teamspace = getTeamspaceById(teamspaceId);
  const isAdmin = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const canCreate = isAdmin || (!!currentUser && !!teamspace?.member_ids.includes(currentUser.id));
  const { isLoading, error } = useSWR(`PROJECT_TEAMSPACE_PAGES_${teamspaceId}`, () =>
    fetchTeamPages(workspaceSlug, projectId, teamspaceId)
  );
  const pageIds = getTeamPageIds(teamspaceId);
  const pagesHref = `/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/pages`;

  const handleCreate = async () => {
    setIsCreating(true);
    try {
      const page = await createTeamPage(workspaceSlug, projectId, teamspaceId, { name: "" });
      router.push(`${pagesHref}/${page.id}`);
    } catch {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "The page could not be created." });
    } finally {
      setIsCreating(false);
    }
  };

  if (error)
    return <div className="grid h-full place-items-center text-13 text-secondary">Pages could not be loaded.</div>;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-subtle px-page-x py-2">
        <p className="text-12 text-tertiary">New pages are visible to teamspace members until you share them.</p>
        {canCreate && (
          <Button variant="primary" size="sm" loading={isCreating} onClick={() => void handleCreate()}>
            New page
          </Button>
        )}
      </div>
      {isLoading && pageIds.length === 0 ? (
        <Loader className="space-y-2 px-page-x py-4">
          <Loader.Item height="48px" />
          <Loader.Item height="48px" />
        </Loader>
      ) : pageIds.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 p-6 text-center">
          <PageIcon className="h-8 w-8 text-tertiary" />
          <p className="text-13 text-secondary">
            No team pages yet. Write specs, meeting notes and docs for the team here.
          </p>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto">
          {pageIds.map((pageId) => {
            const page = teamPageMap[pageId];
            const access = getTeamPageAccessOption(page.access_level);
            return (
              <Link
                key={pageId}
                href={`${pagesHref}/${pageId}`}
                className="flex items-center gap-3 border-b border-subtle px-page-x py-3 hover:bg-layer-1"
              >
                <PageIcon className="h-4 w-4 flex-shrink-0 text-tertiary" />
                <span className="min-w-0 flex-1 truncate text-14 font-medium text-primary">
                  {page.name || "Untitled"}
                </span>
                <span className="flex items-center gap-1 text-12 text-secondary">
                  <access.icon className="h-3 w-3" />
                  {access.label}
                </span>
                <span className="hidden w-48 truncate text-right text-12 text-tertiary sm:block">
                  {page.created_by ? getUserDetails(page.created_by)?.display_name : ""} ·{" "}
                  {calculateTimeAgo(page.updated_at)}
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
});
