import { useEffect, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@plane/propel/button";
import type { IFeaturePermission, IWorkspaceRole, TWorkspaceBaseRole, TWorkspaceRoleFormData } from "@plane/types";
import { Checkbox, EModalPosition, EModalWidth, Input, ModalCore, TextArea } from "@plane/ui";
import { cn } from "@plane/utils";

const BASE_ROLES: { value: TWorkspaceBaseRole; label: string; description: string }[] = [
  { value: 20, label: "Admin", description: "Full access; every permission is included." },
  { value: 15, label: "Member", description: "Works in the projects they join." },
  { value: 5, label: "Guest", description: "Limited access to projects they are invited to." },
];

type Props = {
  isOpen: boolean;
  /** set when editing a custom role */
  role: IWorkspaceRole | null;
  permissions: IFeaturePermission[];
  onClose: () => void;
  onSubmit: (data: TWorkspaceRoleFormData) => Promise<boolean>;
};

/** Create or edit a custom role: name, base role and permission checkboxes. */
export const WorkspaceRoleModal = observer(function WorkspaceRoleModal(props: Props) {
  const { isOpen, role, permissions, onClose, onSubmit } = props;
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [baseRole, setBaseRole] = useState<TWorkspaceBaseRole>(15);
  const [selected, setSelected] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setName(role?.name ?? "");
    setDescription(role?.description ?? "");
    setBaseRole(role?.base_role ?? 15);
    setSelected(role?.permissions ?? []);
  }, [isOpen, role]);

  const allowed = (permission: IFeaturePermission) => baseRole !== 5 || permission.allow_guest;
  // a permission reserved for one built-in role (the C-Suite's assistant) can't be given to another role
  const offered = permissions.filter((permission) => !permission.exclusive_to || permission.exclusive_to === role?.key);
  const groups = offered.reduce<Record<string, IFeaturePermission[]>>((acc, permission) => {
    (acc[permission.group] ??= []).push(permission);
    return acc;
  }, {});

  const toggle = (key: string) =>
    setSelected((prev) => (prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]));

  const handleSubmit = async () => {
    setIsSubmitting(true);
    const saved = await onSubmit({
      name: name.trim(),
      description: description.trim(),
      base_role: baseRole,
      permissions: selected.filter((key) => {
        const permission = offered.find((item) => item.key === key);
        return !!permission && allowed(permission);
      }),
    });
    setIsSubmitting(false);
    if (saved) onClose();
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XXL}>
      <div className="max-h-[80vh] space-y-5 overflow-y-auto p-5">
        <h3 className="text-16 font-medium text-primary">{role ? "Edit role" : "Create role"}</h3>
        <div className="grid grid-cols-1 gap-3">
          <div className="space-y-1">
            <span className="block text-12 font-medium text-secondary">Role name *</span>
            <Input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. QA Manager"
              className="w-full"
            />
          </div>
          <div className="space-y-1">
            <span className="block text-12 font-medium text-secondary">Description</span>
            <TextArea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="What people with this role do"
              className="min-h-14 w-full text-13"
            />
          </div>
        </div>

        <div className="space-y-2">
          <span className="block text-12 font-medium text-secondary">Base role *</span>
          <p className="text-11 text-tertiary">
            The role inherits everything its base role can already do. The permissions below are added on top.
          </p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {BASE_ROLES.map((item) => (
              <button
                key={item.value}
                type="button"
                disabled={!!role}
                onClick={() => {
                  // a new Admin-based role starts with the permissions an admin has; untick what it shouldn't
                  if (item.value === 20 && baseRole !== 20 && selected.length === 0)
                    setSelected(
                      offered.filter((permission) => !permission.explicit).map((permission) => permission.key)
                    );
                  setBaseRole(item.value);
                }}
                className={cn(
                  "rounded-md border px-3 py-2 text-left transition-colors disabled:cursor-not-allowed",
                  baseRole === item.value
                    ? "border-accent-strong bg-accent-subtle"
                    : "border-subtle hover:bg-layer-1 disabled:opacity-60"
                )}
              >
                <span className="block text-13 font-medium text-primary">{item.label}</span>
                <span className="block text-11 text-tertiary">{item.description}</span>
              </button>
            ))}
          </div>
          {role && <p className="text-11 text-tertiary">The base role can't change after the role is created.</p>}
        </div>

        <div className="space-y-3">
          <span className="block text-12 font-medium text-secondary">Additional permissions</span>
          {Object.entries(groups).map(([group, items]) => (
            <div key={group} className="space-y-1.5">
              <p className="text-11 font-medium tracking-wide text-tertiary uppercase">{group}</p>
              {items.map((permission) => {
                const disabled = !allowed(permission);
                return (
                  <label
                    key={permission.key}
                    htmlFor={`role-permission-${permission.key}`}
                    className={cn(
                      "flex cursor-pointer items-start gap-2.5 rounded-md border border-subtle px-3 py-2 hover:bg-layer-1",
                      { "cursor-not-allowed opacity-50": disabled }
                    )}
                  >
                    <Checkbox
                      id={`role-permission-${permission.key}`}
                      checked={selected.includes(permission.key) && !disabled}
                      disabled={disabled}
                      onChange={() => toggle(permission.key)}
                      className="mt-0.5"
                    />
                    <span>
                      <span className="block text-13 text-primary">{permission.label}</span>
                      <span className="block text-11 text-tertiary">
                        {disabled ? "Not available to Guest-based roles." : permission.description}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="flex justify-end gap-2 border-t border-subtle px-5 py-3">
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
        <Button variant="primary" onClick={() => void handleSubmit()} loading={isSubmitting} disabled={!name.trim()}>
          {role ? "Save role" : "Create role"}
        </Button>
      </div>
    </ModalCore>
  );
});
