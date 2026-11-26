import { observer } from "mobx-react";
import { ChevronDown } from "lucide-react";
// plane imports
import { Popover } from "@plane/propel/popover";
import type { IKPIGlobalDirectorRow } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useMember } from "@/hooks/store/use-member";

type Props = {
  projects: IKPIGlobalDirectorRow["projects"];
};

/**
 * A global teamspace's projects and their leads, as one summary chip ("2 projects · 1 lead") that opens a read-only
 * list of each project's name and lead.
 */
export const ProjectsAndLeads = observer(function ProjectsAndLeads(props: Props) {
  const { projects } = props;
  const { getUserDetails } = useMember();

  if (projects.length === 0) return <span className="text-tertiary">Not used in a project yet</span>;

  const leadIds = [...new Set(projects.flatMap((project) => project.lead_ids))];
  const leadCount = leadIds.length;
  const summary = `${projects.length} ${projects.length === 1 ? "project" : "projects"} · ${
    leadCount === 0 ? "no leads" : `${leadCount} ${leadCount === 1 ? "lead" : "leads"}`
  }`;

  return (
    <Popover>
      <Popover.Button
        className={cn(
          "flex w-full max-w-56 items-center justify-between gap-2 rounded-md border border-subtle px-2 py-1 text-left text-13 text-secondary",
          "hover:bg-layer-1 focus:outline-none data-[popup-open]:bg-layer-1"
        )}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {/* the leads at a glance */}
          {leadCount > 0 && <ButtonAvatars showTooltip={false} userIds={leadIds} />}
          <span className="truncate">{summary}</span>
        </span>
        <ChevronDown className="h-3 w-3 flex-shrink-0 text-tertiary" />
      </Popover.Button>
      <Popover.Panel side="bottom" align="start" sideOffset={4}>
        <div className="w-[min(20rem,calc(100vw-2rem))] rounded-md border-[0.5px] border-strong bg-surface-1 py-1 shadow-raised-200">
          <p className="px-3 pt-1 pb-1.5 text-11 tracking-wide text-tertiary uppercase">Projects and leads</p>
          <ul className="max-h-72 overflow-y-auto">
            {projects.map((project) => {
              const names = project.lead_ids.map((id) => getUserDetails(id)?.display_name ?? "Member");
              return (
                <li key={project.team_id} className="flex items-center gap-3 px-3 py-1.5 text-13">
                  <span className="min-w-0 flex-1 truncate text-primary">{project.project_name}</span>
                  {names.length > 0 ? (
                    <span className="flex max-w-[50%] flex-shrink-0 items-center gap-1.5 text-secondary">
                      <ButtonAvatars showTooltip={false} userIds={project.lead_ids} />
                      <span className="truncate" title={names.join(", ")}>
                        {names.join(", ")}
                      </span>
                    </span>
                  ) : (
                    <span className="flex-shrink-0 text-tertiary">No lead</span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </Popover.Panel>
    </Popover>
  );
});
