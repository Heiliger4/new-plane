import type { TLogoProps } from "../common";
import type { EPageAccess } from "../enums";
import type { TPageExtended } from "./extended";

export type TPage = {
  access: EPageAccess | undefined;
  archived_at: string | null | undefined;
  color: string | undefined;
  created_at: Date | undefined;
  created_by: string | undefined;
  description_json: object | undefined;
  description_html: string | undefined;
  id: string | undefined;
  is_favorite: boolean;
  is_locked: boolean;
  /** whether the people it's shared with may edit it (otherwise view only) */
  shared_can_edit?: boolean;
  /** from the page details: whether the current user may edit it */
  can_edit?: boolean;
  label_ids: string[] | undefined;
  name: string | undefined;
  owned_by: string | undefined;
  project_ids?: string[] | undefined;
  updated_at: Date | undefined;
  updated_by: string | undefined;
  workspace: string | undefined;
  logo_props: TLogoProps | undefined;
  /** the page's display settings, kept on the page (its header and footer, among others) */
  view_props?: TPageViewProps;
  deleted_at: Date | undefined;
} & TPageExtended;

/**
 * The header and footer on every page of a page laid out on sheets (and of its PDF): an image or a text on each side
 * of the header, a line under it, a footer text and "Page X of Y". The first `cover_pages` pages show no number (they
 * still count) and may go without the header and footer.
 */
export type TPageHeaderFooter = {
  /** data: URLs (small PNGs), or null for none */
  left_image: string | null;
  left_text: string;
  right_image: string | null;
  right_text: string;
  /** how high each header image is drawn, in points on the page (28 when not set) */
  left_image_size?: number;
  right_image_size?: number;
  divider: boolean;
  footer_text: string;
  page_numbers: boolean;
  cover_pages: number;
  hide_on_cover: boolean;
};

export type TPageViewProps = {
  full_width?: boolean;
  header_footer?: TPageHeaderFooter | null;
  [key: string]: unknown;
};

// page filters
export type TPageNavigationTabs = "public" | "private" | "archived";

export type TPageFiltersSortKey = "name" | "created_at" | "updated_at" | "opened_at";

export type TPageFiltersSortBy = "asc" | "desc";

export type TPageFilterProps = {
  created_at?: string[] | null;
  created_by?: string[] | null;
  favorites?: boolean;
  labels?: string[] | null;
};

export type TPageFilters = {
  searchQuery: string;
  sortKey: TPageFiltersSortKey;
  sortBy: TPageFiltersSortBy;
  filters?: TPageFilterProps;
};

export type TPageEmbedType = "mention" | "issue";

export type TPageVersion = {
  created_at: string;
  created_by: string;
  deleted_at: string | null;
  description_binary?: string | null;
  description_html?: string | null;
  description_json?: object;
  id: string;
  is_committed?: boolean;
  last_saved_at: string;
  message?: string;
  owned_by: string;
  page: string;
  updated_at: string;
  updated_by: string;
  workspace: string;
};

export type TDocumentPayload = {
  description_binary: string;
  description_html: string;
  description_json: object;
};

export type TWebhookConnectionQueryParams = {
  documentType: "project_page" | "team_page" | "workspace_page";
  projectId?: string;
  teamId?: string;
  workspaceSlug: string;
};
