import { lazy } from "react";
// plane imports
import type { TProfileSettingsTabs } from "@plane/types";

export const PROFILE_SETTINGS_PAGES_MAP: Record<TProfileSettingsTabs, React.LazyExoticComponent<React.FC>> = {
  general: lazy(() => import("./general").then((m) => ({ default: m.GeneralProfileSettings }))),
  preferences: lazy(() => import("./preferences").then((m) => ({ default: m.PreferencesProfileSettings }))),
  notifications: lazy(() => import("./notifications").then((m) => ({ default: m.NotificationsProfileSettings }))),
  teamspaces: lazy(() => import("./teamspaces").then((m) => ({ default: m.TeamspacesProfileSettings }))),
  leaderboard: lazy(() => import("./leaderboard").then((m) => ({ default: m.LeaderboardProfileSettings }))),
  security: lazy(() => import("./security").then((m) => ({ default: m.SecurityProfileSettings }))),
};
