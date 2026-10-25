import { useMemo, useState } from "react";
import Link from "next/link";
import { PriorityIcon, StateGroupIcon } from "@plane/propel/icons";
import type { TProjectTeamRelationNode, TProjectTeamRelations } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";

type Props = {
  relations: TProjectTeamRelations;
  projectIdentifier: string;
  workItemHref: (issueId: string) => string;
};

type TTab = "blocking" | "blocked";

/**
 * Blocking: team work items that block other work. Blocked: team work items waiting on other work.
 * Work items outside the team are shown so the dependency is visible, marked with a dashed outline.
 */
export function TeamspaceRelationsWidget(props: Props) {
  const { relations, projectIdentifier, workItemHref } = props;
  const [tab, setTab] = useState<TTab>("blocking");
  const nodes = useMemo(
    () =>
      Object.fromEntries(relations.nodes.map((node) => [node.id, node])) as Record<string, TProjectTeamRelationNode>,
    [relations.nodes]
  );
  const edges = relations.edges.filter((edge) =>
    tab === "blocking" ? nodes[edge.blocking_id]?.is_team_work_item : nodes[edge.blocked_id]?.is_team_work_item
  );

  const identifier = (node: TProjectTeamRelationNode | undefined) =>
    node ? `${projectIdentifier}-${node.sequence_id}` : "";

  return (
    <div className="space-y-3">
      <div className="inline-flex rounded-md bg-layer-1 p-0.5">
        {(["blocking", "blocked"] as TTab[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={cn("rounded px-2.5 py-1 text-13 text-secondary capitalize", {
              "bg-surface-1 text-primary shadow-raised-100": tab === key,
            })}
          >
            {key}
          </button>
        ))}
      </div>
      {edges.length === 0 ? (
        <p className="py-6 text-center text-13 text-tertiary">
          {tab === "blocking" ? "No team work item is blocking other work." : "No team work item is blocked."}
        </p>
      ) : (
        <ul className="divide-y divide-subtle">
          {edges.map((edge) => {
            const subject = nodes[tab === "blocking" ? edge.blocking_id : edge.blocked_id];
            const other = nodes[tab === "blocking" ? edge.blocked_id : edge.blocking_id];
            if (!subject || !other) return null;
            return (
              <li key={edge.id} className="flex items-center gap-3 py-2.5 text-13">
                <PriorityIcon priority={subject.priority} size={14} />
                {subject.state_group && <StateGroupIcon stateGroup={subject.state_group} />}
                <span className="flex-shrink-0 text-tertiary">{identifier(subject)}</span>
                <Link href={workItemHref(subject.id)} className="min-w-0 flex-1 truncate text-primary hover:underline">
                  {subject.name}
                </Link>
                <span className="flex-shrink-0 text-tertiary">
                  {tab === "blocking" ? "is blocking" : "is blocked by"}
                </span>
                <Link
                  href={workItemHref(other.id)}
                  className={cn("flex-shrink-0 font-medium text-primary hover:underline", {
                    "rounded-sm border border-dashed border-subtle px-1": !other.is_team_work_item,
                  })}
                  title={other.is_team_work_item ? other.name : `${other.name} (outside this team)`}
                >
                  {identifier(other)}
                </Link>
                <span className="flex-shrink-0 text-tertiary">assigned to</span>
                <span className="flex-shrink-0">
                  <ButtonAvatars showTooltip={false} userIds={other.assignee_ids} />
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
