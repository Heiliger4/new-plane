import { API_BASE_URL } from "@plane/constants";
import { observer } from "mobx-react";
import useSWR from "swr";
// components
import { PublicPageView } from "@/components/pages/share/public-page-view";
// services
import { ProjectTeamspaceService } from "@/services/project-teamspace.service";
import type { Route } from "./+types/page";

const teamspaceService = new ProjectTeamspaceService();

function PublicTeamPage({ params }: Route.ComponentProps) {
  const { token } = params;
  const { data: page, error } = useSWR(`PUBLIC_TEAM_PAGE_${token}`, () => teamspaceService.getPublicPage(token), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });

  return (
    <PublicPageView
      assetSrc={(assetId) => `${API_BASE_URL}/api/public/team-pages/${token}/assets/${assetId}/`}
      editorId={`public-team-page-${token}`}
      page={page}
      breadcrumbs={[page?.workspace_name, page?.project_name, page?.team_name]}
      hasError={!!error}
      errorMessage={(error as { error?: string } | undefined)?.error}
    />
  );
}

export default observer(PublicTeamPage);
