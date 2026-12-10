import { useEffect, useState } from "react";
import type { LucideIcon } from "lucide-react";
import { Copy } from "lucide-react";
// plane imports
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import { EModalPosition, EModalWidth, ModalCore } from "@plane/ui";
import { cn, copyTextToClipboard } from "@plane/utils";
// components
import { MemberDropdown } from "@/components/dropdowns/member/dropdown";

export type TPageShareOption<T extends string> = {
  key: T;
  label: string;
  description: string;
  icon: LucideIcon;
};

/** Current sharing as returned by a share endpoint. */
export type TPageShareState<T extends string> = {
  access_level: T;
  shared_user_ids: string[];
  /** only present while the page is shared through a public link */
  publicUrl: string | null;
  /** whether the people it's shared with may edit it (otherwise view only) */
  canEdit: boolean;
};

type Props<T extends string> = {
  isOpen: boolean;
  onClose: () => void;
  projectId: string;
  options: TPageShareOption<T>[];
  /** the tier used before the share settings have loaded */
  defaultLevel: T;
  specificUsersLevel: T;
  publicLevel: T;
  /** the tier nobody but the owner sees, where edit or view doesn't apply */
  privateLevel: T;
  current: TPageShareState<T> | undefined;
  onSave: (accessLevel: T, sharedUserIds: string[] | undefined, canEdit: boolean) => Promise<void>;
  /** the people "Specific people" can pick (the project's members when not given) */
  memberIds?: string[];
};

/** Shared "Share page" dialog used by teamspace pages and project pages. */
export function PageShareModalBase<T extends string>(props: Props<T>) {
  const {
    isOpen,
    onClose,
    projectId,
    options,
    defaultLevel,
    specificUsersLevel,
    publicLevel,
    privateLevel,
    current,
    onSave,
  } = props;
  const [accessLevel, setAccessLevel] = useState<T>(defaultLevel);
  const [sharedUserIds, setSharedUserIds] = useState<string[]>([]);
  const [canEdit, setCanEdit] = useState(true);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!current) return;
    setAccessLevel(current.access_level);
    setSharedUserIds(current.shared_user_ids);
    setCanEdit(current.canEdit);
  }, [current]);

  const handleSave = async () => {
    if (accessLevel === specificUsersLevel && sharedUserIds.length === 0) {
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message: "Pick at least one person to share with." });
      return;
    }
    setIsSaving(true);
    try {
      await onSave(accessLevel, accessLevel === specificUsersLevel ? sharedUserIds : undefined, canEdit);
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Success!", message: "Sharing updated." });
      // stay open on the public tier so the freshly issued link can be copied
      if (accessLevel !== publicLevel) onClose();
    } catch (error) {
      const message =
        error && typeof error === "object" && "error" in error ? String(error.error) : "Sharing could not be updated.";
      setToast({ type: TOAST_TYPE.ERROR, title: "Error!", message });
    } finally {
      setIsSaving(false);
    }
  };

  const publicUrl = current?.access_level === publicLevel ? current.publicUrl : null;

  return (
    <ModalCore
      isOpen={isOpen}
      handleClose={() => !isSaving && onClose()}
      position={EModalPosition.TOP}
      width={EModalWidth.XL}
    >
      <div className="space-y-4 p-5">
        <h3 className="text-18 font-medium text-secondary">Share page</h3>
        <div className="space-y-2" role="radiogroup" aria-label="Who can access this page">
          {options.map((option) => (
            <button
              key={option.key}
              type="button"
              role="radio"
              aria-checked={accessLevel === option.key}
              onClick={() => setAccessLevel(option.key)}
              className={cn(
                "flex w-full items-start gap-3 rounded-md border border-subtle p-3 text-left hover:bg-layer-1",
                { "border-accent-primary bg-accent-primary/5": accessLevel === option.key }
              )}
            >
              <option.icon className="mt-0.5 h-4 w-4 flex-shrink-0 text-secondary" />
              <span>
                <span className="block text-13 font-medium text-primary">{option.label}</span>
                <span className="block text-12 text-tertiary">{option.description}</span>
              </span>
            </button>
          ))}
        </div>
        {accessLevel !== privateLevel && (
          <div className="space-y-1">
            <p className="text-12 text-secondary">
              {accessLevel === publicLevel ? "People in the project can" : "The people it's shared with can"}
            </p>
            <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="What they can do">
              {[
                { value: true, label: "Edit", description: "Read and change it." },
                { value: false, label: "View only", description: "Read it; no changes." },
              ].map((choice) => (
                <button
                  key={choice.label}
                  type="button"
                  role="radio"
                  aria-checked={canEdit === choice.value}
                  onClick={() => setCanEdit(choice.value)}
                  className={cn("rounded-md border border-subtle p-2 text-left hover:bg-layer-1", {
                    "border-accent-primary bg-accent-primary/5": canEdit === choice.value,
                  })}
                >
                  <span className="block text-13 font-medium text-primary">{choice.label}</span>
                  <span className="block text-12 text-tertiary">{choice.description}</span>
                </button>
              ))}
            </div>
            <p className="text-11 text-tertiary">
              You
              {accessLevel === publicLevel
                ? " and admins can always edit; the public link is always read only."
                : " and admins can always edit."}
            </p>
          </div>
        )}
        {accessLevel === specificUsersLevel && (
          <div className="space-y-1">
            <p className="text-12 text-secondary">People</p>
            <div className="h-8">
              <MemberDropdown
                projectId={projectId}
                memberIds={props.memberIds}
                value={sharedUserIds}
                onChange={setSharedUserIds}
                multiple
                buttonVariant="border-with-text"
                placeholder="Pick people"
                showUserDetails
              />
            </div>
          </div>
        )}
        {accessLevel === publicLevel && publicUrl && (
          <div className="flex items-center gap-2 rounded-md border border-subtle p-2">
            <span className="flex-1 truncate text-12 text-secondary">{publicUrl}</span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() =>
                void copyTextToClipboard(publicUrl).then(() =>
                  setToast({ type: TOAST_TYPE.SUCCESS, title: "Copied", message: "Public link copied." })
                )
              }
            >
              <Copy className="h-3 w-3" /> Copy link
            </Button>
          </div>
        )}
        {accessLevel === publicLevel && !publicUrl && (
          <p className="text-12 text-tertiary">Save to generate the public link.</p>
        )}
      </div>
      <div className="flex justify-end gap-2 border-t border-subtle px-5 py-4">
        <Button variant="secondary" type="button" onClick={onClose}>
          Close
        </Button>
        <Button variant="primary" loading={isSaving} onClick={() => void handleSave()}>
          Save
        </Button>
      </div>
    </ModalCore>
  );
}
