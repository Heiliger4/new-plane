import type { LucideIcon } from "lucide-react";
import {
  ArrowUpToLine,
  BookMarked,
  Bell,
  Building,
  ClipboardCheck,
  CreditCard,
  KeyRound,
  Megaphone,
  ShieldCheck,
  Trophy,
  UserCheck,
  Users,
  History as HistoryIcon,
  Webhook,
} from "lucide-react";
// plane imports
import { TeamsIcon } from "@plane/propel/icons";
import type { ISvgIcons } from "@plane/propel/icons";
import type { TWorkspaceSettingsTabs } from "@plane/types";

export const WORKSPACE_SETTINGS_ICONS: Record<TWorkspaceSettingsTabs, LucideIcon | React.FC<ISvgIcons>> = {
  general: Building,
  members: Users,
  export: ArrowUpToLine,
  "billing-and-plans": CreditCard,
  webhooks: Webhook,
  performance: Trophy,
  teamspaces: TeamsIcon,
  directors: UserCheck,
  roles: KeyRound,
  "ai-knowledge": BookMarked,
  "activity-log": HistoryIcon,
  security: ShieldCheck,
  notifications: Bell,
  announcement: Megaphone,
  qa: ClipboardCheck,
};
