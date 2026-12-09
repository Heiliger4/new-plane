import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { TeamsIcon } from "@plane/propel/icons";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IState } from "@plane/types";
import { CustomSearchSelect } from "@plane/ui";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";

/** The project teamspaces whose people work in a state (none: everyone). On hold states are everyone's. */
export const StateTeamspaces = observer(function StateTeamspaces(props: { state: IState; disabled: boolean }) {
  const { disabled } = props;
  const { workspaceSlug } = useParams();
  const { updateState, getStateById } = useProjectState();
  // the live state from the store (the row may hold an older copy), so a pick shows at once
  const state = getStateById(props.state.id) ?? props.state;
  const { fetchTeamspaces, getProjectTeamspaceIds, getTeamspaceById } = useProjectTeamspace();
  useSWR(
    workspaceSlug && state.project_id ? `PROJECT_TEAMSPACES_${state.project_id}` : null,
    () => fetchTeamspaces(workspaceSlug.toString(), state.project_id),
    { revalidateOnFocus: false }
  );

  if (state.group === "on_hold") return null;
  const teams = (getProjectTeamspaceIds(state.project_id) ?? [])
    .map((id) => getTeamspaceById(id))
    .filter((team) => !!team);
  if (teams.length === 0) return null;

  const value = state.team_ids ?? [];
  const names = teams.filter((team) => value.includes(team.id)).map((team) => team.name);
  const label = names.length === 0 ? "Everyone" : names.length <= 2 ? names.join(", ") : `${names.length} teamspaces`;

  const save = async (next: string[]) => {
    try {
      await updateState(workspaceSlug.toString(), state.project_id, state.id, { team_ids: next });
    } catch (error) {
      setToast({
        type: TOAST_TYPE.ERROR,
        title: "Not saved",
        message: (error as { error?: string } | undefined)?.error ?? "Try again.",
      });
    }
  };

  const content = (
    <span className="flex items-center gap-1.5">
      <TeamsIcon className="h-3 w-3 flex-shrink-0" />
      <span className={names.length ? "text-primary" : "text-placeholder"}>{label}</span>
    </span>
  );
  if (disabled) return <span className="flex-shrink-0 text-11 text-secondary">{content}</span>;

  return (
    <div className="h-6 flex-shrink-0">
      <CustomSearchSelect
        value={value}
        onChange={(next: string[]) => void save(next)}
        multiple
        options={teams.map((team) => ({ value: team.id, query: team.name, content: team.name }))}
        label={content}
        className="h-full"
        buttonClassName="h-full rounded-sm border-[0.5px] border-strong px-2 text-11"
        optionsClassName="w-56"
        placement="bottom-end"
        noChevron
      />
    </div>
  );
});
