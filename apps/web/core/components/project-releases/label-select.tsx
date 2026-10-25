import { observer } from "mobx-react";
import useSWR from "swr";
import { CustomSearchSelect } from "@plane/ui";
import { cn } from "@plane/utils";
// hooks
import { useLabel } from "@/hooks/store/use-label";

type Props = {
  workspaceSlug: string;
  projectId: string;
  value: string[];
  onChange: (labelIds: string[]) => void;
  disabled?: boolean;
  buttonClassName?: string;
};

/** Multi-select of the project's labels, shown as colored chips. */
export const ReleaseLabelSelect = observer(function ReleaseLabelSelect(props: Props) {
  const { workspaceSlug, projectId, value, onChange, disabled = false, buttonClassName } = props;
  const { getProjectLabels, fetchProjectLabels } = useLabel();
  useSWR(`PROJECT_LABELS_${projectId}`, () => fetchProjectLabels(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });
  const labels = getProjectLabels(projectId) ?? [];
  const selected = labels.filter((label) => value.includes(label.id));

  const options = labels.map((label) => ({
    value: label.id,
    query: label.name,
    content: (
      <div className="flex items-center gap-2">
        <span className="h-2 w-2 flex-shrink-0 rounded-full" style={{ backgroundColor: label.color }} />
        <span className="truncate">{label.name}</span>
      </div>
    ),
  }));

  return (
    <CustomSearchSelect
      value={value}
      onChange={(labelIds: string[]) => onChange(labelIds)}
      options={options}
      multiple
      disabled={disabled}
      noChevron
      customButtonClassName={cn("w-full", buttonClassName)}
      customButton={
        <div className="flex min-h-7 w-full flex-wrap items-center gap-1 text-left text-13">
          {selected.length > 0 ? (
            selected.map((label) => (
              <span
                key={label.id}
                className="flex items-center gap-1 rounded-md border border-subtle px-1.5 py-0.5 text-11 text-secondary"
              >
                <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: label.color }} />
                {label.name}
              </span>
            ))
          ) : (
            <span className="text-placeholder">Add labels</span>
          )}
        </div>
      }
      noResultsMessage="No labels in this project"
    />
  );
});
