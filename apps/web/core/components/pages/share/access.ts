import type { TProjectPageShareLevel } from "@plane/types";
// components
import type { TPageShareOption } from "@/components/pages/modals/page-share-modal-base";
import { TEAM_PAGE_ACCESS_OPTIONS } from "@/components/project-teamspaces/pages/access";

const PROJECT_PAGE_DESCRIPTIONS: Record<TProjectPageShareLevel, string> = {
  private: "Only you can see this page.",
  specific_users: "Only you and the people you pick can see it.",
  project: "Everyone in the project can see it.",
  public: "Everyone in the project, plus anyone with the link can read it without a Eaglelion account.",
};

/** Same tiers and icons as teamspace pages, without the teamspace tier. */
export const PROJECT_PAGE_SHARE_OPTIONS: TPageShareOption<TProjectPageShareLevel>[] = TEAM_PAGE_ACCESS_OPTIONS.filter(
  (option): option is TPageShareOption<TProjectPageShareLevel> => option.key !== "teamspace"
).map(({ key, label, icon }) => ({ key, label, icon, description: PROJECT_PAGE_DESCRIPTIONS[key] }));

export const getPublicProjectPageUrl = (token: string) => `${window.location.origin}/shared-pages/${token}`;
