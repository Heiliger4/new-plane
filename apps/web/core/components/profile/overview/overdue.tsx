import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import type { IUserOverdueItem, IUserProfileData } from "@plane/types";
import { Logo } from "@plane/propel/emoji-icon-picker";
import { renderFormattedDate } from "@plane/utils";
// hooks
import { useProject } from "@/hooks/store/use-project";
const DAY = 24 * 60 * 60 * 1000;

const lateBy = (targetDate: string) => {
  const days = Math.max(1, Math.round((Date.now() - new Date(targetDate).getTime()) / DAY));
  return `${days} day${days === 1 ? "" : "s"} late`;
};

/**
 * Their open work past its due date, grouped by project (the most overdue project first), each item most overdue
 * first. The project's header counts its overdue items and opens the project.
 */
export const ProfileOverdueByProject = observer(function ProfileOverdueByProject(props: {
  workspaceSlug: string;
  userProfile: IUserProfileData | undefined;
}) {
  const { workspaceSlug, userProfile } = props;
  const { getProjectById } = useProject();
  const items = userProfile?.overdue_items ?? [];
  if (items.length === 0)
    return (
      <div className="grid place-items-center rounded-lg border border-dashed border-subtle px-4 py-12 text-center">
        <p className="text-14 font-medium text-primary">Nothing overdue</p>
        <p className="text-13 text-tertiary">Every open work item is within its due date.</p>
      </div>
    );

  // items come most overdue first, so the groups do too
  const groups: { projectId: string; projectName: string; items: IUserOverdueItem[] }[] = [];
  for (const item of items) {
    let group = groups.find((entry) => entry.projectId === item.project_id);
    if (!group) {
      group = { projectId: item.project_id, projectName: item.project_name, items: [] };
      groups.push(group);
    }
    group.items.push(item);
  }

  return (
    <div className="space-y-4">
      {groups.map((group) => {
        const details = getProjectById(group.projectId);
        return (
          <section
            key={group.projectId}
            className="overflow-hidden rounded-lg border border-danger-subtle bg-surface-1"
          >
            <Link
              href={`/${workspaceSlug}/projects/${group.projectId}/issues`}
              className="flex items-center gap-3 border-b border-subtle bg-layer-1/60 px-4 py-2.5 hover:bg-layer-1"
            >
              {details && (
                <span className="grid size-7 flex-shrink-0 place-items-center rounded-md bg-surface-1">
                  <Logo logo={details.logo_props} size={14} />
                </span>
              )}
              <span className="min-w-0 flex-1 truncate text-14 font-semibold text-primary">{group.projectName}</span>
              <span className="rounded-full bg-danger-subtle px-2 py-0.5 text-11 font-medium text-danger-primary">
                {group.items.length} overdue
              </span>
            </Link>
            <ul className="divide-y divide-subtle">
              {group.items.map((item) => (
                <li key={item.id}>
                  <Link
                    href={`/${workspaceSlug}/browse/${item.identifier}/`}
                    className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-13 hover:bg-layer-1"
                  >
                    <span className="font-mono flex-shrink-0 text-11 text-tertiary">{item.identifier}</span>
                    <span className="min-w-0 flex-1 truncate text-primary">{item.name}</span>
                    {item.state_name && (
                      <span className="flex items-center gap-1.5 text-12 text-secondary">
                        <span className="size-2 rounded-full" style={{ background: item.state_color ?? undefined }} />
                        {item.state_name}
                      </span>
                    )}
                    <span className="text-12 text-tertiary">Due {renderFormattedDate(item.target_date)}</span>
                    <span className="rounded-full bg-danger-subtle px-2 py-0.5 text-11 font-medium text-danger-primary">
                      {lateBy(item.target_date)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
});
