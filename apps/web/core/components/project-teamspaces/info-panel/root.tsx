import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import { Activity, Info, MessageSquare, Users } from "lucide-react";
import { Tooltip } from "@plane/propel/tooltip";
import { cn } from "@plane/utils";
// local imports
import { ProjectTeamspaceActivity } from "./activity";
import { ProjectTeamspaceComments } from "./comments";
import { ProjectTeamspaceMembers } from "./members";
import { ProjectTeamspaceProperties } from "./properties";

type Props = {
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
};

const TABS = [
  { key: "details", label: "Details", icon: Info },
  { key: "members", label: "Members", icon: Users },
  { key: "comments", label: "Comments", icon: MessageSquare },
  { key: "activity", label: "Activity", icon: Activity },
] as const;

export const ProjectTeamspaceInfoPanel = observer(function ProjectTeamspaceInfoPanel(props: Props) {
  // a notification about a comment links here with ?comment=<id>: open on the discussion
  const commentId = useSearchParams().get("comment");
  const [activeTab, setActiveTab] = useState<(typeof TABS)[number]["key"]>(commentId ? "comments" : "details");

  useEffect(() => {
    if (commentId) setActiveTab("comments");
  }, [commentId]);

  return (
    <aside className="flex h-full w-full flex-shrink-0 flex-col border-l border-subtle bg-surface-1 sm:w-[360px]">
      <div className="px-4 pt-4">
        <div className="grid grid-cols-4 gap-1 rounded-md bg-layer-1 p-0.5" role="tablist">
          {TABS.map((tab) => (
            <Tooltip key={tab.key} tooltipContent={tab.label}>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === tab.key}
                aria-label={tab.label}
                onClick={() => setActiveTab(tab.key)}
                className={cn("flex items-center justify-center rounded py-1.5 text-secondary", {
                  "bg-surface-1 text-primary shadow-raised-100": activeTab === tab.key,
                })}
              >
                <tab.icon className="h-4 w-4" />
              </button>
            </Tooltip>
          ))}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        {activeTab === "details" && <ProjectTeamspaceProperties {...props} />}
        {activeTab === "members" && <ProjectTeamspaceMembers {...props} />}
        {activeTab === "comments" && <ProjectTeamspaceComments {...props} />}
        {activeTab === "activity" && <ProjectTeamspaceActivity {...props} />}
      </div>
    </aside>
  );
});
