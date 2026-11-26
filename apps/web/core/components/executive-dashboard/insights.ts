import type { IDashboardPerson, IDashboardProjectCard, IDashboardSprint } from "@plane/types";

const DAY = 24 * 60 * 60 * 1000;

export type TPace = "ahead" | "on_pace" | "behind" | "unknown";

/** Share of the sprint's time that has passed, 0 to 100, or null without dates. */
export const sprintElapsed = (sprint: IDashboardSprint, now = Date.now()): number | null => {
  if (!sprint.start_date || !sprint.end_date) return null;
  const start = new Date(sprint.start_date).getTime();
  const end = new Date(sprint.end_date).getTime();
  if (end <= start) return null;
  return Math.max(0, Math.min(100, ((now - start) / (end - start)) * 100));
};

export const daysLeft = (sprint: IDashboardSprint, now = Date.now()): number | null =>
  sprint.end_date ? Math.ceil((new Date(sprint.end_date).getTime() - now) / DAY) : null;

/**
 * Whether a running sprint keeps up: its completion compared with the share of time used.
 * Within 15 points counts as on pace.
 */
export const sprintPace = (sprint: IDashboardSprint): TPace => {
  const elapsed = sprintElapsed(sprint);
  const done = sprint.stats.completion;
  if (elapsed === null || done === null) return "unknown";
  if (done >= elapsed + 15) return "ahead";
  if (done < elapsed - 15) return "behind";
  return "on_pace";
};

export const PACE: Record<TPace, { label: string; className: string }> = {
  ahead: { label: "Ahead", className: "bg-success-subtle text-success-primary" },
  on_pace: { label: "On pace", className: "bg-accent-subtle text-accent-primary" },
  behind: { label: "Behind", className: "bg-warning-subtle text-warning-primary" },
  unknown: { label: "No data", className: "bg-layer-1 text-tertiary" },
};

/** Where an attention item leads: straight to the work, the sprint or the person it is about. */
export type TAttentionTarget =
  | { type: "project"; projectId: string }
  | { type: "items"; projectId: string; kind: "overdue" | "blocked"; count: number }
  | { type: "sprint"; projectId: string; sprintId: string }
  | { type: "person"; memberId: string };

export type TAttention = {
  key: string;
  severity: "high" | "medium" | "low";
  title: string;
  detail: string;
  target: TAttentionTarget;
};

/** What a leader should look at first, most serious first. Everything is derived from the dashboard data. */
export const attentionItems = (
  projects: IDashboardProjectCard[],
  people: IDashboardPerson[],
  nameOf: (memberId: string) => string
): TAttention[] => {
  const items: TAttention[] = [];
  for (const project of projects) {
    const sprint = project.current_sprint;
    if (sprint && sprintPace(sprint) === "behind") {
      const elapsed = Math.round(sprintElapsed(sprint) ?? 0);
      items.push({
        key: `pace-${sprint.id}`,
        severity: "high",
        title: `${sprint.name} is behind schedule`,
        detail: `${project.name}: ${Math.round(sprint.stats.completion ?? 0)}% done with ${elapsed}% of the sprint's time used`,
        target: { type: "sprint", projectId: project.id, sprintId: sprint.id },
      });
    }
    if (project.stats.overdue)
      items.push({
        key: `overdue-${project.id}`,
        severity: "high",
        title: `${project.stats.overdue} overdue work item${project.stats.overdue === 1 ? "" : "s"}`,
        detail: project.name,
        target: { type: "items", projectId: project.id, kind: "overdue", count: project.stats.overdue },
      });
    if (project.stats.blocked)
      items.push({
        key: `blocked-${project.id}`,
        severity: "medium",
        title: `${project.stats.blocked} blocked work item${project.stats.blocked === 1 ? "" : "s"}`,
        detail: project.name,
        target: { type: "items", projectId: project.id, kind: "blocked", count: project.stats.blocked },
      });
    const left = sprint ? daysLeft(sprint) : null;
    if (sprint && left !== null && left <= 3 && sprint.stats.remaining > 0)
      items.push({
        key: `ending-${sprint.id}`,
        severity: "medium",
        title: `${sprint.name} ends in ${Math.max(0, left)} day${left === 1 ? "" : "s"}`,
        detail: `${project.name}: ${sprint.stats.remaining} item${sprint.stats.remaining === 1 ? "" : "s"} still open`,
        target: { type: "sprint", projectId: project.id, sprintId: sprint.id },
      });
  }

  const loaded = people.filter((person) => person.stats.remaining > 0);
  const average = loaded.length ? loaded.reduce((sum, person) => sum + person.stats.remaining, 0) / loaded.length : 0;
  for (const person of loaded.filter((item) => average > 0 && item.stats.remaining > average * 1.5).slice(0, 3)) {
    items.push({
      key: `load-${person.member_id}`,
      severity: "medium",
      title: `${nameOf(person.member_id)} carries a heavy load`,
      detail: `${person.stats.remaining} open items across ${person.projects.length} project${person.projects.length === 1 ? "" : "s"}, team average ${Math.round(average)}`,
      target: { type: "person", memberId: person.member_id },
    });
  }

  for (const project of projects.filter((item) => item.status === "not_started"))
    items.push({
      key: `idle-${project.id}`,
      severity: "low",
      title: `${project.name} hasn't started`,
      detail: project.stats.total ? "Nothing done or under way yet" : "No work items yet",
      target: { type: "project", projectId: project.id },
    });

  return (["high", "medium", "low"] as const).flatMap((severity) => items.filter((item) => item.severity === severity));
};
