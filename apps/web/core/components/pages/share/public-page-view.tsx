// plane imports
import { Logo } from "@plane/propel/emoji-icon-picker";
import type { TLogoProps } from "@plane/types";
import { Loader } from "@plane/ui";
import { renderFormattedDate } from "@plane/utils";
// components
import { PageHead } from "@/components/core/page-title";
import { RichTextEditor } from "@/components/editor/rich-text";

type TPublicPage = {
  name: string;
  description_html: string;
  logo_props: TLogoProps | Record<string, never>;
  updated_at: string;
};

type Props = {
  editorId: string;
  page: TPublicPage | undefined;
  /** where the page lives, e.g. workspace, project and teamspace names */
  breadcrumbs: (string | null | undefined)[];
  hasError: boolean;
  /** why it could not be opened, e.g. the person was not invited to its project */
  errorMessage?: string;
  /** the address of one of the page's images, read through the share link */
  assetSrc: (assetId: string) => string;
};

/** Read-only page opened through a public share link. */
export function PublicPageView(props: Props) {
  const { editorId, page, breadcrumbs, hasError, errorMessage, assetSrc } = props;

  if (hasError)
    return (
      <div className="grid h-screen w-full place-items-center bg-surface-1 p-6 text-center">
        <div>
          <h1 className="text-18 font-medium text-primary">This page isn&apos;t available</h1>
          <p className="mt-1 text-13 text-secondary">
            {errorMessage ?? "The link may have been turned off or the page was deleted."}
          </p>
        </div>
      </div>
    );

  return (
    <div className="h-screen w-full overflow-y-auto bg-surface-1">
      <PageHead title={page?.name || "Shared page"} />
      <main className="mx-auto max-w-[880px] px-6 py-10">
        {!page ? (
          <Loader className="space-y-3">
            <Loader.Item height="40px" width="50%" />
            <Loader.Item height="300px" />
          </Loader>
        ) : (
          <>
            <p className="mb-2 text-12 text-tertiary">
              {[...breadcrumbs.filter(Boolean), `Updated ${renderFormattedDate(page.updated_at)}`].join(" · ")}
            </p>
            <h1 className="mb-6 flex items-center gap-2 text-24 font-semibold text-primary">
              {"in_use" in page.logo_props && <Logo logo={page.logo_props as TLogoProps} size={24} />}
              {page.name || "Untitled"}
            </h1>
            <RichTextEditor
              editable={false}
              id={editorId}
              initialValue={page.description_html || "<p></p>"}
              workspaceSlug=""
              workspaceId=""
              assetSrc={assetSrc}
              containerClassName="pl-0"
            />
          </>
        )}
      </main>
    </div>
  );
}
