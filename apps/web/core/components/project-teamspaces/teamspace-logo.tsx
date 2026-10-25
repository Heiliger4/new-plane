import { Logo } from "@plane/propel/emoji-icon-picker";
import type { IProjectTeam, TLogoProps } from "@plane/types";
import { cn } from "@plane/utils";

type Props = {
  teamspace: Pick<IProjectTeam, "name" | "logo_props">;
  size?: number;
  className?: string;
};

export function ProjectTeamspaceLogo(props: Props) {
  const { teamspace, size = 16, className } = props;
  const logo = teamspace.logo_props as TLogoProps | undefined;

  return (
    <span
      className={cn(
        "grid flex-shrink-0 place-items-center rounded-md bg-layer-1 text-11 font-medium text-secondary uppercase",
        className
      )}
      style={{ width: size + 8, height: size + 8 }}
    >
      {logo?.in_use ? <Logo logo={logo} size={size} type="lucide" /> : teamspace.name.trim().charAt(0) || "T"}
    </span>
  );
}
