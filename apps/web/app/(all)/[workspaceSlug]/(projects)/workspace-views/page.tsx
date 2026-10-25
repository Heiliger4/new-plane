import React, { useState } from "react";
import { observer } from "mobx-react";
import { Layers } from "lucide-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { SearchIcon } from "@plane/propel/icons";
import { Input } from "@plane/ui";
// components
import { BrandedPageHero } from "@/components/branding/page-hero";
import { PageHead } from "@/components/core/page-title";
import { GlobalDefaultViewListItem } from "@/components/workspace/views/default-view-list-item";
import { LISTED_GLOBAL_VIEWS } from "@/components/workspace/views/listed-views";
import { GlobalViewsList } from "@/components/workspace/views/views-list";
// hooks
import { useGlobalView } from "@/hooks/store/use-global-view";
import { useWorkspace } from "@/hooks/store/use-workspace";

function WorkspaceViewsPage() {
  const [query, setQuery] = useState("");
  // store
  const { currentWorkspace } = useWorkspace();
  const { currentWorkspaceViews } = useGlobalView();
  const { t } = useTranslation();
  // derived values
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace?.name} - All Views` : undefined;

  return (
    <>
      <PageHead title={pageTitle} />
      <div className="flex h-full w-full flex-col overflow-hidden">
        <BrandedPageHero
          title="Views"
          subtitle="Saved lenses on the company's work items, across every project."
          icon={Layers}
          stats={[{ label: "custom views", value: currentWorkspaceViews?.length ?? 0 }]}
        />
        <div className="mx-4 mt-4 flex h-10 items-center gap-2.5 overflow-hidden rounded-xl border border-subtle bg-layer-1 px-4 md:mx-6">
          <SearchIcon className="text-secondary" width={14} height={14} strokeWidth={2} />
          <Input
            className="w-full bg-transparent !p-0 text-11 leading-5 text-secondary placeholder:text-placeholder focus:outline-none"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search"
            mode="true-transparent"
          />
        </div>
        <div className="vertical-scrollbar mt-3 flex scrollbar-lg h-full w-full flex-col">
          {LISTED_GLOBAL_VIEWS.filter((v) => t(v.i18n_label).toLowerCase().includes(query.toLowerCase())).map(
            (option) => (
              <GlobalDefaultViewListItem key={option.key} view={option} />
            )
          )}
          <GlobalViewsList searchQuery={query} />
        </div>
      </div>
    </>
  );
}

export default observer(WorkspaceViewsPage);
