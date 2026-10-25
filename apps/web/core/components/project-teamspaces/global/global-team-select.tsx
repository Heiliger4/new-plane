import { observer } from "mobx-react";
// plane imports
import { CustomSelect } from "@plane/ui";
import { cn } from "@plane/utils";
// local imports
import { useGlobalTeams } from "./use-global-teams";

type Props = {
  workspaceSlug: string;
  value: string | null | undefined;
  onChange: (globalTeamId: string) => void;
  hasError?: boolean;
  className?: string;
  buttonClassName?: string;
};

/** Pick the global teamspace (Frontend, Backend...) a new person starts in. */
export const GlobalTeamSelect = observer(function GlobalTeamSelect(props: Props) {
  const { workspaceSlug, value, onChange, hasError, className, buttonClassName } = props;
  const { teams, getTeam } = useGlobalTeams(workspaceSlug);
  const selected = getTeam(value);
  return (
    <CustomSelect
      value={value ?? null}
      onChange={(next: string) => onChange(next)}
      label={<span className={selected ? "" : "text-placeholder"}>{selected?.name ?? "Teamspace"}</span>}
      className={className}
      buttonClassName={cn(buttonClassName, hasError && "border-danger-strong")}
      maxHeight="lg"
      input
    >
      {teams.map((team) => (
        <CustomSelect.Option key={team.id} value={team.id}>
          {team.name}
        </CustomSelect.Option>
      ))}
    </CustomSelect>
  );
});
