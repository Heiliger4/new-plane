import { observer } from "mobx-react";
import { useParams } from "react-router";
import { CloseIcon } from "@plane/propel/icons";
// hooks
import { useLabel } from "@/hooks/store/use-label";

type Props = {
  handleRemove: (val: string) => void;
  values: string[];
  editable: boolean | undefined;
};

/** The chosen labels, as chips above the modules list. */
export const AppliedLabelsFilters = observer(function AppliedLabelsFilters(props: Props) {
  const { handleRemove, values, editable } = props;
  const { projectId } = useParams();
  const { getProjectLabels } = useLabel();
  const labels = getProjectLabels(projectId?.toString()) ?? [];

  return (
    <>
      {values.map((labelId) => {
        const label = labels.find((l) => l.id === labelId);
        if (!label) return null;
        return (
          <div key={labelId} className="flex items-center gap-1 rounded-sm bg-layer-1 p-1 text-11">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: label.color }} />
            {label.name}
            {editable && (
              <button
                type="button"
                className="grid place-items-center text-tertiary hover:text-secondary"
                onClick={() => handleRemove(labelId)}
              >
                <CloseIcon height={10} width={10} strokeWidth={2} />
              </button>
            )}
          </div>
        );
      })}
    </>
  );
});
