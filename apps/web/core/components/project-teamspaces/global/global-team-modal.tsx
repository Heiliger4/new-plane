import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IGlobalTeam, TGlobalTeamFormData } from "@plane/types";
import { EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
// hooks
import { useAppRouter } from "@/hooks/use-app-router";

type Props = {
  isOpen: boolean;
  workspaceSlug: string;
  /** set when editing */
  team: IGlobalTeam | null;
  onClose: () => void;
  onSubmit: (data: TGlobalTeamFormData) => Promise<boolean>;
};

/**
 * Create or rename a global teamspace: its name and description. What its people may do (and its other switches)
 * lives on its own Permissions page.
 */
export function GlobalTeamModal(props: Props) {
  const { isOpen, workspaceSlug, team, onClose, onSubmit } = props;
  const router = useAppRouter();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setName(team?.name ?? "");
    setDescription(team?.description ?? "");
  }, [isOpen, team]);

  const submit = async () => {
    setIsSubmitting(true);
    const saved = await onSubmit({ name: name.trim(), description });
    setIsSubmitting(false);
    if (saved) onClose();
  };

  const openPermissions = () => {
    if (!team) return;
    onClose();
    router.push(`/${workspaceSlug}/settings/teamspaces/${team.id}/permissions`);
  };

  return (
    <ModalCore
      isOpen={isOpen}
      handleClose={() => !isSubmitting && onClose()}
      position={EModalPosition.TOP}
      width={EModalWidth.LG}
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
          {!team && (
            <p className="text-12 text-tertiary">
              New teamspaces can create and edit work items. Change it on its Permissions page after creating it.
            </p>
          )}
        </div>
        <div className="flex items-center justify-between gap-2 border-t border-subtle px-5 py-4">
          {team ? (
            <Button
              variant="secondary"
              type="button"
              onClick={openPermissions}
              prependIcon={<ShieldCheck className="size-3.5" />}
            >
              Permissions
            </Button>
          ) : (
            <span />
          )}
          <span className="flex gap-2">
            <Button variant="secondary" onClick={onClose} type="button">
              Cancel
            </Button>
            <Button variant="primary" type="submit" loading={isSubmitting} disabled={!name.trim()}>
              {team ? "Save" : "Create"}
            </Button>
          </span>
        </div>
      </form>
    </ModalCore>
  );
}
