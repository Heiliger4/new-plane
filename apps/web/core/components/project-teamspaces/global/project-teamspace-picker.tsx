import { observer } from "mobx-react";
// plane imports
import { TeamsIcon } from "@plane/propel/icons";
import { CustomSearchSelect } from "@plane/ui";
// local imports
import { useGlobalTeams } from "./use-global-teams";

type Props = {
  workspaceSlug: string;
  value: string[];
  onChange: (globalTeamIds: string[]) => void;
  /** shown when none is chosen */
  placeholder?: string;
  disabled?: boolean;
};

/** Choose global teamspaces (Frontend, Backend...): which a new project uses, who works a tracker ... */
export const ProjectTeamspacePicker = observer(function ProjectTeamspacePicker(props: Props) {
  const { workspaceSlug, value, onChange, placeholder = "Teamspaces", disabled } = props;
  const { teams } = useGlobalTeams(workspaceSlug);
  if (teams.length === 0) return null;

  const names = teams.filter((team) => value.includes(team.id)).map((team) => team.name);
  return (
    <div className="h-7 flex-shrink-0">
      <CustomSearchSelect
        value={value}
        onChange={(next: string[]) => onChange(next)}
        multiple
        disabled={disabled}
        options={teams.map((team) => ({
          value: team.id,
          query: team.name,
          content: (
            <span className="flex w-full items-center justify-between gap-3">
              <span className="truncate">{team.name}</span>
              <span className="text-11 text-tertiary">{team.member_ids.length}</span>
            </span>
          ),
        }))}
        label={
          <span className="flex items-center gap-1.5">
            <TeamsIcon className="h-3 w-3 flex-shrink-0" />
            <span className={names.length ? "text-primary" : "text-placeholder"}>
              {names.length === 0 ? placeholder : names.length <= 2 ? names.join(", ") : `${names.length} teamspaces`}
            </span>
          </span>
        }
        className="h-full"
        buttonClassName="h-full rounded-sm border-[0.5px] border-strong px-2 text-11"
        optionsClassName="w-56"
        noChevron
      />
    </div>
  );
});
