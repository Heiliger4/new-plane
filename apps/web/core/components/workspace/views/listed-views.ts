import { DEFAULT_GLOBAL_VIEWS_LIST } from "@plane/constants";

/**
 * The built-in workspace views offered in lists and switchers: only "All work items". Assigned, Created and
 * Subscribed still open from an old link, but aren't listed next to the views people create.
 */
export const LISTED_GLOBAL_VIEWS = DEFAULT_GLOBAL_VIEWS_LIST.filter((view) => view.key === "all-issues");
