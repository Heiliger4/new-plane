import { observer } from "mobx-react";
// components
import { PageHead } from "@/components/core/page-title";
import { PlanPortfolioRoot } from "@/components/project-plan/portfolio/root";
import type { Route } from "./+types/page";

function PortfolioPage({ params }: Route.ComponentProps) {
  return (
    <>
      <PageHead title="Portfolio" />
      <PlanPortfolioRoot workspaceSlug={params.workspaceSlug} />
    </>
  );
}

export default observer(PortfolioPage);
