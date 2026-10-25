/**
 * Where to go when leaving the inbox: the page it was opened from. Kept per tab (sessionStorage) and only ever an
 * in-app path of the same workspace, never a full URL.
 */
const KEY = "eaglelion:inbox-return";

/** The inbox itself (/<workspace>/notifications/...), not pages that merely have "notifications" in their path */
export const isInboxPath = (path: string | null | undefined) => !!path && /^\/[^/]+\/notifications(\/|$)/.test(path);

export function rememberInboxReturn(path: string) {
  if (!path.startsWith("/") || path.startsWith("//") || isInboxPath(path)) return;
  try {
    sessionStorage.setItem(KEY, path);
  } catch {
    // storage unavailable (private window): leaving goes to the workspace home
  }
}

export function inboxReturnPath(workspaceSlug: string): string {
  const home = `/${workspaceSlug}/`;
  try {
    const saved = sessionStorage.getItem(KEY);
    if (saved && saved.startsWith(home) && !saved.startsWith("//")) return saved;
  } catch {
    // ignore
  }
  return home;
}

/** A short name for where "Back" goes, from the path */
export function describeReturnPath(path: string, workspaceSlug: string): string {
  const rest = path.slice(`/${workspaceSlug}/`.length).split("?")[0];
  if (!rest) return "Home";
  if (rest.startsWith("browse/")) return rest.split("/")[1]?.toUpperCase() || "work item";
  const first = rest.split("/")[0];
  const names: Record<string, string> = {
    projects: rest.includes("/pages/") ? "page" : rest.includes("/issues") ? "work items" : "project",
    settings: "settings",
    analytics: "analytics",
    profile: "profile",
    "active-cycles": "cycles",
    stickies: "stickies",
    drafts: "drafts",
  };
  return names[first] ?? first.replace(/-/g, " ");
}
