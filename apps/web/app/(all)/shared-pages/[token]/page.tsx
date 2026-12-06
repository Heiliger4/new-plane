import { API_BASE_URL } from "@plane/constants";
import useSWR from "swr";
// components
import { PublicPageView } from "@/components/pages/share/public-page-view";
// services
import { ProjectPageService } from "@/services/page";
import type { Route } from "./+types/page";

const projectPageService = new ProjectPageService();

export default function PublicProjectPage({ params }: Route.ComponentProps) {
  const { token } = params;
  const { data: page, error } = useSWR(
    `PUBLIC_PROJECT_PAGE_${token}`,
    () => projectPageService.fetchPublicPage(token),
    {
      revalidateOnFocus: false,
      shouldRetryOnError: false,
    }
  );

  return (
    <PublicPageView
      assetSrc={(assetId) => `${API_BASE_URL}/api/public/pages/${token}/assets/${assetId}/`}
      editorId={`public-project-page-${token}`}
      page={page}
      breadcrumbs={[page?.workspace_name, page?.project_name]}
      hasError={!!error}
      errorMessage={(error as { error?: string } | undefined)?.error}
    />
  );
}
