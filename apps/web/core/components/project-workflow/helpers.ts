import type { TWorkflowStep, TWorkflowTeam } from "@plane/types";
// services
import { ProjectWorkflowService } from "@/services/project-workflow.service";

export const workflowService = new ProjectWorkflowService();

export const workflowSettingsKey = (projectId: string) => `PROJECT_WORKFLOW_${projectId}`;
export const featureWorkflowKey = (issueId: string) => `ISSUE_WORKFLOW_${issueId}`;

export const newStepId = () => `new-${Math.random().toString(36).slice(2, 10)}`;

const step = (
  id: string,
  name: string,
  team_ids: string[],
  after: string[],
  back: string[],
  bug = false
): TWorkflowStep => ({ id, name, team_ids, after, send_back_to: back, send_back_needs_bug: bug });

/** The common chain, with each step given the teamspaces whose names match it. */
export function standardSteps(teams: TWorkflowTeam[]): TWorkflowStep[] {
  const find = (...words: string[]) =>
    teams.filter((team) => words.some((word) => team.name.toLowerCase().includes(word))).map((team) => team.id);
  const ids = {
    prd: newStepId(),
    ui: newStepId(),
    arch: newStepId(),
    build: newStepId(),
    qa: newStepId(),
    security: newStepId(),
    deploy: newStepId(),
  };
  const backend = find("backend");
  return [
    step(ids.prd, "PRD", find("product"), [], []),
    step(ids.ui, "UI design", find("ui", "ux", "design"), [ids.prd], [ids.prd]),
    step(ids.arch, "Architecture", backend, [ids.prd], [ids.prd]),
    step(ids.build, "Build", [...find("frontend", "mobile"), ...backend], [ids.ui, ids.arch], [ids.ui, ids.arch]),
    step(ids.qa, "QA", find("qa", "quality", "test"), [ids.build], [ids.build], true),
    step(ids.security, "Security", find("security"), [ids.qa], [ids.build], true),
    step(ids.deploy, "Deploy", find("infra", "devops", "ops"), [ids.security], [ids.build]),
  ];
}
