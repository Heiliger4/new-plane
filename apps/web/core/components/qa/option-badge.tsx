import type { TQaOptionKind } from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { qaPriorityIcon } from "./icons";
import { useQaOptions } from "./result-values";

/** A severity, priority or label of the workspace: its colour dot and name. */
export function QaOptionBadge(props: {
  kind: TQaOptionKind;
  value: string | null | undefined;
  /** shown when there is no value */
  empty?: React.ReactNode;
  className?: string;
}) {
  const { byKey } = useQaOptions(props.kind);
  if (!props.value) return <>{props.empty ?? <span className="text-tertiary">—</span>}</>;
  const option = byKey[props.value];
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", props.className)}>
      {props.kind === "priority" && option ? (
        qaPriorityIcon(option.issue_priority)
      ) : (
        <span className="h-2 w-2 flex-shrink-0 rounded-full" style={{ backgroundColor: option?.color ?? "#8A8F98" }} />
      )}
      {option?.name ?? props.value}
    </span>
  );
}
