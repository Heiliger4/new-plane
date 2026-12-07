import { useState } from "react";
import useSWR from "swr";
// plane imports
import { StateGroupIcon } from "@plane/propel/icons";
// services
import { ProjectService } from "@/services/project";
// local imports
import { QaSelect } from "./select";

const projectService = new ProjectService();

export type TQaWorkItemRef = { id: string; key: string; name: string };

/** One work item of the project, searched by key or title. */
export function QaWorkItemSelect(props: {
  workspaceSlug: string;
  projectId: string;
  value: TQaWorkItemRef | null;
  onChange: (value: TQaWorkItemRef | null) => void;
  placeholder?: string;
  /** a "None" row to clear it */
  optional?: boolean;
}) {
  const { workspaceSlug, projectId, value, onChange, placeholder = "Choose a work item", optional } = props;
  const [query, setQuery] = useState("");
  const { data: found = [] } = useSWR(["QA_WORK_ITEM_SEARCH", projectId, query], () =>
    projectService.projectIssuesSearch(workspaceSlug, projectId, { search: query, workspace_search: false })
  );
  const refs = found.map((item) => ({
    ref: { id: item.id, key: `${item.project__identifier}-${item.sequence_id}`, name: item.name },
    group: item.state__group,
  }));
  // the chosen one stays a choice when the search no longer finds it
  const options = [
    ...(optional ? [{ value: "", label: "None" }] : []),
    ...(value && !refs.some((r) => r.ref.id === value.id)
      ? [{ value: value.id, label: `${value.key} ${value.name}` }]
      : []),
    ...refs.map((r) => ({
      value: r.ref.id,
      label: `${r.ref.key} ${r.ref.name}`,
      icon: <StateGroupIcon stateGroup={r.group} className="size-3.5" />,
    })),
  ];
  return (
    <QaSelect
      ariaLabel="Work item"
      value={value?.id ?? ""}
      placeholder={placeholder}
      options={options}
      onSearch={setQuery}
      onChange={(id) => {
        if (!id) return onChange(null);
        if (id === value?.id) return;
        const picked = refs.find((r) => r.ref.id === id);
        if (picked) onChange(picked.ref);
      }}
    />
  );
}
