import { useEffect, useState } from "react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IGlobalTeam, TGlobalTeamFormData, TWorkItemPermissions } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore, TextArea, ToggleSwitch } from "@plane/ui";
// local
import { WORK_ITEM_PERMISSION_PRESETS, teamWorkItemPermissions } from "./work-item-access";
import { WorkItemPermissionsGrid } from "./work-item-permissions-grid";

const NEW_TEAM_PERMISSIONS = WORK_ITEM_PERMISSION_PRESETS[0].permissions;

type Props = {
  isOpen: boolean;
  /** set when editing */
  team: IGlobalTeam | null;
  onClose: () => void;
  onSubmit: (data: TGlobalTeamFormData) => Promise<boolean>;
};

/** Create or rename a global teamspace. */
export function GlobalTeamModal(props: Props) {
  const { isOpen, team, onClose, onSubmit } = props;
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [isDefault, setIsDefault] = useState(false);
  const [permissions, setPermissions] = useState<TWorkItemPermissions>({ ...NEW_TEAM_PERMISSIONS });
  const [decidesIntake, setDecidesIntake] = useState(false);
  const [appearsOnDashboard, setAppearsOnDashboard] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setName(team?.name ?? "");
    setDescription(team?.description ?? "");
    setIsDefault(team?.is_default ?? false);
    setPermissions(team ? teamWorkItemPermissions(team) : { ...NEW_TEAM_PERMISSIONS });
    setDecidesIntake(team?.can_decide_intake ?? false);
    setAppearsOnDashboard(team?.appear_on_dashboard ?? false);
  }, [isOpen, team]);

  const submit = async () => {
    setIsSubmitting(true);
    const saved = await onSubmit({
      name: name.trim(),
      description,
      is_default: isDefault,
      // the server keeps the old create / move flags in step with the grid
      work_item_permissions: permissions,
      can_decide_intake: decidesIntake,
      appear_on_dashboard: appearsOnDashboard,
    });
    setIsSubmitting(false);
    if (saved) onClose();
  };

  return (
    <ModalCore
      isOpen={isOpen}
      handleClose={() => !isSubmitting && onClose()}
      position={EModalPosition.TOP}
      width={EModalWidth.XXL}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="space-y-4 p-5">
          <h3 className="text-18 font-medium text-primary">{team ? "Edit teamspace" : "New teamspace"}</h3>
          <Input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Frontend"
            className="w-full"
            // oxlint-disable-next-line jsx_a11y/no-autofocus
            autoFocus
          />
          <TextArea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="What this team does (optional)"
            className="min-h-20 w-full resize-none"
          />
          <div className="flex items-center justify-between gap-4 rounded-lg border border-subtle px-3 py-2.5">
            <span>
              <span className="block text-13 font-medium text-primary">Default teamspace</span>
              <span className="block text-12 text-tertiary">New people join it when they join the workspace.</span>
            </span>
            <ToggleSwitch value={isDefault} onChange={() => setIsDefault((prev) => !prev)} size="sm" />
          </div>
          <fieldset className="space-y-2 rounded-lg border border-subtle px-3 py-2.5">
            <legend className="px-1 text-13 font-medium text-primary">Work items</legend>
            <p className="text-12 text-tertiary">
              What its people can do with work items. Admins always can do everything.
            </p>
            <WorkItemPermissionsGrid value={permissions} onChange={setPermissions} />
          </fieldset>
          <div className="flex items-center justify-between gap-4 rounded-lg border border-subtle px-3 py-2.5">
            <span>
              <span className="block text-13 font-medium text-primary">Decides intake</span>
              <span className="block text-12 text-tertiary">
                Its people accept or decline intake work items in the projects this teamspace works on. Admins always
                can.
              </span>
            </span>
            <ToggleSwitch value={decidesIntake} onChange={() => setDecidesIntake((prev) => !prev)} size="sm" />
          </div>
          <div className="flex items-center justify-between gap-4 rounded-lg border border-subtle px-3 py-2.5">
            <span>
              <span className="block text-13 font-medium text-primary">Appear on dashboard</span>
              <span className="block text-12 text-tertiary">Show this teamspace on the dashboard.</span>
            </span>
            <ToggleSwitch
              value={appearsOnDashboard}
              onChange={() => setAppearsOnDashboard((prev) => !prev)}
              size="sm"
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 border-t border-subtle px-5 py-4">
          <Button variant="secondary" onClick={onClose} type="button">
            Cancel
          </Button>
          <Button variant="primary" type="submit" loading={isSubmitting} disabled={!name.trim()}>
            {team ? "Save" : "Create"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
}
