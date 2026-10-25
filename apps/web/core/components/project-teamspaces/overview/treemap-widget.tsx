import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import { STATE_GROUPS } from "@plane/constants";
import { TreeMapChart } from "@plane/propel/charts/tree-map";
import type { TProjectTeamProgress, TreeMapItem } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { BRAND_SERIES, rgb } from "@/components/branding/eaglelion";
import { useMember } from "@/hooks/store/use-member";

type Props = { progress: TProjectTeamProgress };

const MEMBER_COLORS = BRAND_SERIES.map((triple) => rgb(triple));

/** White labels on dark tiles, near-black on light ones, so every name stays readable. */
const labelClassFor = (color: string) => {
  const hex = color.match(/^#([0-9a-f]{6})$/i)?.[1];
  const channels = hex
    ? [0, 2, 4].map((offset) => parseInt(hex.slice(offset, offset + 2), 16))
    : (color.match(/\d+/g) ?? []).slice(0, 3).map(Number);
  if (channels.length < 3) return "text-white font-medium";
  const [r, g, b] = channels;
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.62 ? "text-[#1f1416] font-medium" : "text-white font-medium";
};

/** Work item distribution by teamspace member or by state. */
export const TeamspaceTreemapWidget = observer(function TeamspaceTreemapWidget(props: Props) {
  const { progress } = props;
  const [groupBy, setGroupBy] = useState<"members" | "states">("members");
  const { getUserDetails } = useMember();

  const data: TreeMapItem[] = useMemo(() => {
    if (groupBy === "members")
      return progress.by_member
        .filter((member) => member.total > 0)
        .map((member, index) => ({
          name: getUserDetails(member.member_id)?.display_name ?? "Member",
          value: member.total,
          label: `items · ${member.completed} done`,
          fillColor: MEMBER_COLORS[index % MEMBER_COLORS.length],
          textClassName: labelClassFor(MEMBER_COLORS[index % MEMBER_COLORS.length]),
        }));
    return progress.by_state
      .filter((state) => state.count > 0)
      .map((state) => ({
        name: state.name ?? "State",
        value: state.count,
        label: state.group ? STATE_GROUPS[state.group].label : undefined,
        fillColor: state.color ?? "#d9d9d9",
        textClassName: labelClassFor(state.color ?? "#d9d9d9"),
      }));
  }, [groupBy, progress, getUserDetails]);

  return (
    <div>
      <div className="mb-4 flex items-center justify-end">
        <div className="flex items-center gap-1">
          {(["members", "states"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setGroupBy(key)}
              className={cn("rounded-md px-2 py-0.5 text-12 text-secondary capitalize hover:bg-layer-1", {
                "bg-layer-1 text-primary": groupBy === key,
              })}
            >
              {key}
            </button>
          ))}
        </div>
      </div>
      {data.length > 0 ? (
        <TreeMapChart data={data} className="h-72 w-full" />
      ) : (
        <p className="py-10 text-center text-13 text-tertiary">No work items assigned to this team yet.</p>
      )}
    </div>
  );
});
