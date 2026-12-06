import type { LucideIcon } from "lucide-react";
import { Globe2, Lock, Users, UserCheck, Building2 } from "lucide-react";
import type { TProjectTeamPageAccessLevel } from "@plane/types";

export const TEAM_PAGE_ACCESS_OPTIONS: {
  key: TProjectTeamPageAccessLevel;
  label: string;
  description: string;
  icon: LucideIcon;
}[] = [
  { key: "private", label: "Private", description: "Only you can see this page.", icon: Lock },
  {
    key: "teamspace",
    label: "Teamspace",
    description: "Members of this teamspace can see it.",
    icon: Users,
  },
  {
    key: "project",
    label: "Project",
    description: "Everyone in the project, and it is listed in the project's Pages.",
    icon: Building2,
  },
  {
    key: "specific_users",
    label: "Specific people",
    description: "Only the people you pick can see it.",
    icon: UserCheck,
  },
  {
    key: "public",
    label: "Public link",
    description: "Project members and invited guests with the link can read it after logging in.",
    icon: Globe2,
  },
];

export const getTeamPageAccessOption = (key: TProjectTeamPageAccessLevel) =>
  TEAM_PAGE_ACCESS_OPTIONS.find((option) => option.key === key) ?? TEAM_PAGE_ACCESS_OPTIONS[1];

export const getPublicTeamPageUrl = (token: string) => `${window.location.origin}/team-pages/${token}`;
