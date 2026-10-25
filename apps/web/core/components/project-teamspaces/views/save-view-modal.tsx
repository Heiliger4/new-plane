import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EIssuesStoreType } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useProjectTeamspace } from "@/hooks/store/use-project-teamspace";
import { useAppRouter } from "@/hooks/use-app-router";

type Props = {
  isOpen: boolean;
  onClose: () => void;
  workspaceSlug: string;
  projectId: string;
  teamspaceId: string;
};

/** Saves the teamspace work item filters and display options currently applied as a named view. */
export const SaveTeamspaceViewModal = observer(function SaveTeamspaceViewModal(props: Props) {
  const { isOpen, onClose, workspaceSlug, projectId, teamspaceId } = props;
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const router = useAppRouter();
  const { createTeamView } = useProjectTeamspace();
  const { issuesFilter } = useIssues(EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS);

  useEffect(() => {
    if (isOpen) {
      setName("");
      setDescription("");
    }
  }, [isOpen]);

  const handleSave = async () => {
    if (!name.trim()) return;
    const filters = issuesFilter.getIssueFilters(teamspaceId);
    setIsSubmitting(true);
    try {
      const view = await createTeamView(workspaceSlug, projectId, teamspaceId, {
        name: name.trim(),
        description,
        rich_filters: filters?.richFilters ?? {},
        display_filters: filters?.displayFilters,
        display_properties: filters?.displayProperties,
      });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "View saved." });
      onClose();
      router.push(`/${workspaceSlug}/projects/${projectId}/teamspaces/${teamspaceId}/views/${view.id}`);
    } catch (error) {
      const message =
        error && typeof error === "object" && "error" in error ? String(error.error) : "The view could not be saved.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ModalCore
      isOpen={isOpen}
      handleClose={() => !isSubmitting && onClose()}
      position={EModalPosition.TOP}
      width={EModalWidth.XL}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void handleSave();
        }}
      >
        <div className="space-y-4 p-5">
          <h3 className="text-18 font-medium text-secondary">Save as teamspace view</h3>
          <Input
            id="teamspace-view-name"
            name="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="View name"
            className="w-full text-14"
            maxLength={255}
            // oxlint-disable-next-line jsx_a11y/no-autofocus
            autoFocus
          />
          <TextArea
            id="teamspace-view-description"
            name="description"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Description"
            className="min-h-20 w-full resize-none text-14"
          />
          <p className="text-12 text-tertiary">The current filters, layout and display properties are saved.</p>
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-4">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={isSubmitting} disabled={!name.trim()}>
            Save view
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});
