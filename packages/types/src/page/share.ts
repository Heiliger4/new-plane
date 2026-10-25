import type { TLogoProps } from "../common";
import type { EPageAccess } from "../enums";

/** Who can open a project page; mirrors the teamspace page tiers without "teamspace". */
export type TProjectPageShareLevel = "private" | "specific_users" | "project" | "public";

export type TProjectPageShareDetails = {
  id: string;
  /** legacy public (0) / private (1) flag, kept in sync with `access_level` */
  access: EPageAccess;
  access_level: TProjectPageShareLevel;
  shared_user_ids: string[];
  secret_token: string | null;
  /** whether the people it's shared with may edit it (otherwise view only); the owner and admins always can */
  can_edit: boolean;
};

export type TProjectPageShareData = {
  access_level: TProjectPageShareLevel;
  shared_user_ids?: string[];
  can_edit?: boolean;
};

export type TPublicProjectPage = {
  name: string;
  description_html: string;
  logo_props: TLogoProps | Record<string, never>;
  project_name: string | null;
  workspace_name: string;
  updated_at: string;
};
