import { useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "react-router";
// components
import { FilterHeader, FilterOption } from "@/components/issues/issue-layouts/filters";
// hooks
import { useLabel } from "@/hooks/store/use-label";

type Props = {
  appliedFilters: string[] | null;
  handleUpdate: (val: string) => void;
  searchQuery: string;
};

/** The Filters menu's Labels section: the project's labels, a module with any chosen one shows. */
export const FilterLabels = observer(function FilterLabels(props: Props) {
  const { appliedFilters, handleUpdate, searchQuery } = props;
  const { projectId } = useParams();
  const { getProjectLabels } = useLabel();
  const [previewEnabled, setPreviewEnabled] = useState(true);

  const labels = (getProjectLabels(projectId?.toString()) ?? []).filter((label) =>
    label.name.toLowerCase().includes(searchQuery.toLowerCase())
  );
  const appliedFiltersCount = appliedFilters?.length ?? 0;

  return (
    <>
      <FilterHeader
        title={`Labels${appliedFiltersCount > 0 ? ` (${appliedFiltersCount})` : ""}`}
        isPreviewEnabled={previewEnabled}
        handleIsPreviewEnabled={() => setPreviewEnabled(!previewEnabled)}
      />
      {previewEnabled && (
        <div>
          {labels.length > 0 ? (
            labels.map((label) => (
              <FilterOption
                key={label.id}
                isChecked={appliedFilters?.includes(label.id) ?? false}
                onClick={() => handleUpdate(label.id)}
                icon={<span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: label.color }} />}
                title={label.name}
              />
            ))
          ) : (
            <p className="text-11 text-placeholder italic">{searchQuery ? "No matches found" : "No labels"}</p>
          )}
        </div>
      )}
    </>
  );
});
