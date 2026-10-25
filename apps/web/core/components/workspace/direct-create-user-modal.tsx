import { useState } from "react";
import type { FormEvent } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { Copy, Eye, EyeOff, RefreshCw } from "lucide-react";
// plane imports
import { E_PASSWORD_STRENGTH, EUserPermissions, ROLE } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IDirectUserCreatePayload, IWorkspaceRole } from "@plane/types";
import {
  Checkbox,
  CustomSelect,
  EModalPosition,
  EModalWidth,
  Input,
  ModalCore,
  PasswordStrengthIndicator,
} from "@plane/ui";
import { copyTextToClipboard, getPasswordStrength } from "@plane/utils";
// components
import { GlobalTeamSelect } from "@/components/project-teamspaces/global/global-team-select";
// hooks
import { useMember } from "@/hooks/store/use-member";
import { workspaceRoleService } from "@/services/workspace-role.service";

type Props = {
  isOpen: boolean;
  workspaceSlug: string;
  onClose: () => void;
  onCreated?: () => void;
};

type TFormValues = Omit<IDirectUserCreatePayload, "role"> & { role: EUserPermissions };

const defaultValues: TFormValues = {
  email: "",
  first_name: "",
  last_name: "",
  role: EUserPermissions.MEMBER,
  global_team_id: "",
  password: "",
  send_welcome_email: false,
};

const PASSWORD_CHARSETS = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnopqrstuvwxyz", "23456789", "!@#$%^&*"];

const pickRandomChar = (charset: string) => charset[crypto.getRandomValues(new Uint32Array(1))[0] % charset.length];

/** Random 14 character password containing every class the policy requires. */
export const generateTemporaryPassword = (length = 14): string => {
  const all = PASSWORD_CHARSETS.join("");
  const chars = PASSWORD_CHARSETS.map(pickRandomChar);
  while (chars.length < length) chars.push(pickRandomChar(all));
  // Fisher-Yates so the required classes aren't always in the first slots
  for (let i = chars.length - 1; i > 0; i--) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join("");
};

export const DirectCreateUserModal = observer(function DirectCreateUserModal(props: Props) {
  const { isOpen, workspaceSlug, onClose, onCreated } = props;
  // store hooks
  const {
    workspace: { createMemberDirectly },
  } = useMember();
  // states
  const [formData, setFormData] = useState<TFormValues>(defaultValues);
  // every role of the workspace (Admin, Member, Guest, C-Suite, Director, custom roles); the built-in three if the list
  // can't be loaded
  const { data: rolesData } = useSWR(workspaceSlug ? `WORKSPACE_ROLES_${workspaceSlug}` : null, () =>
    workspaceRoleService.list(workspaceSlug)
  );
  const roles: IWorkspaceRole[] = rolesData?.roles ?? [];
  const selectedRole = roles.find((role) => role.id === formData.role_id);
  const [showPassword, setShowPassword] = useState(false);
  const [isPasswordFocused, setIsPasswordFocused] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | undefined>(undefined);
  const [created, setCreated] = useState<{ email: string; password: string } | undefined>(undefined);

  const handleChange = <K extends keyof TFormValues>(key: K, value: TFormValues[K]) => {
    setError(undefined);
    setFormData((prev) => ({ ...prev, [key]: value }));
  };

  const handleClose = () => {
    onClose();
    // wait for the close transition before clearing the form
    setTimeout(() => {
      setFormData(defaultValues);
      setShowPassword(false);
      setError(undefined);
      setCreated(undefined);
    }, 300);
  };

  const isSubmitDisabled =
    isSubmitting ||
    !formData.email.trim() ||
    !formData.first_name.trim() ||
    !formData.last_name.trim() ||
    // everyone except guests starts in a teamspace
    (formData.role !== EUserPermissions.GUEST && !formData.global_team_id) ||
    getPasswordStrength(formData.password) !== E_PASSWORD_STRENGTH.STRENGTH_VALID;

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isSubmitDisabled) return;
    setIsSubmitting(true);
    try {
      await createMemberDirectly(workspaceSlug, {
        ...formData,
        email: formData.email.trim(),
        first_name: formData.first_name.trim(),
        last_name: formData.last_name.trim(),
        global_team_id: formData.role === EUserPermissions.GUEST ? undefined : formData.global_team_id || undefined,
      });
      onCreated?.();
      setCreated({ email: formData.email.trim().toLowerCase(), password: formData.password });
    } catch (err: unknown) {
      setError((err as { error?: string } | undefined)?.error ?? "Couldn't create the account. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCopyCredentials = async () => {
    if (!created) return;
    await copyTextToClipboard(`Email: ${created.email}\nTemporary password: ${created.password}`);
    setToast({ type: TOAST_TYPE.SUCCESS, title: "Copied", message: "Sign-in details copied to clipboard." });
  };

  return (
    <ModalCore isOpen={isOpen} handleClose={handleClose} position={EModalPosition.TOP} width={EModalWidth.XL}>
      {created ? (
        <div className="space-y-4 p-5">
          <div className="space-y-1">
            <h3 className="text-h4-medium text-primary">Account created</h3>
            <p className="text-13 text-secondary">
              Share these sign-in details with the new member. They will be asked to choose a new password the first
              time they sign in.
            </p>
          </div>
          <div className="font-mono space-y-2 rounded-md border border-subtle bg-layer-1 p-3 text-13">
            <div>
              <span className="text-tertiary">Email: </span>
              {created.email}
            </div>
            <div>
              <span className="text-tertiary">Temporary password: </span>
              {created.password}
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="lg" onClick={() => void handleCopyCredentials()}>
              <Copy className="size-3.5" />
              Copy details
            </Button>
            <Button variant="primary" size="lg" onClick={handleClose}>
              Done
            </Button>
          </div>
        </div>
      ) : (
        <form className="space-y-4 p-5" onSubmit={(e) => void handleSubmit(e)}>
          <div className="space-y-1">
            <h3 className="text-h4-medium text-primary">Create account directly</h3>
            <p className="text-13 text-secondary">
              Set up an account with a temporary password. The member must change it on first sign-in.
            </p>
          </div>
          {error && (
            <p className="rounded-md bg-danger-subtle px-3 py-2 text-13 text-danger-primary" role="alert">
              {error}
            </p>
          )}
          <div className="space-y-1">
            <label className="text-13 font-medium text-tertiary" htmlFor="direct-user-email">
              Email address
            </label>
            <Input
              id="direct-user-email"
              type="email"
              value={formData.email}
              onChange={(e) => handleChange("email", e.target.value)}
              placeholder="name@company.com"
              className="w-full"
              autoComplete="off"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-13 font-medium text-tertiary" htmlFor="direct-user-first-name">
                First name
              </label>
              <Input
                id="direct-user-first-name"
                value={formData.first_name}
                onChange={(e) => handleChange("first_name", e.target.value)}
                className="w-full"
                autoComplete="off"
              />
            </div>
            <div className="space-y-1">
              <label className="text-13 font-medium text-tertiary" htmlFor="direct-user-last-name">
                Last name
              </label>
              <Input
                id="direct-user-last-name"
                value={formData.last_name}
                onChange={(e) => handleChange("last_name", e.target.value)}
                className="w-full"
                autoComplete="off"
              />
            </div>
          </div>
          <div className="space-y-1">
            <span className="text-13 font-medium text-tertiary">Workspace role</span>
            {roles.length > 0 ? (
              <CustomSelect
                value={formData.role_id ?? ""}
                onChange={(roleId: string) => {
                  const role = roles.find((item) => item.id === roleId);
                  if (!role) return;
                  setFormData((prev) => ({ ...prev, role_id: role.id, role: role.base_role as EUserPermissions }));
                }}
                label={<span>{selectedRole?.name ?? ROLE[formData.role as unknown as keyof typeof ROLE]}</span>}
                buttonClassName="w-full justify-between"
                className="w-full"
                input
              >
                {roles.map((role) => (
                  <CustomSelect.Option key={role.id} value={role.id}>
                    <span className="flex flex-col">
                      <span>{role.name}</span>
                      {!role.is_system && <span className="text-11 text-tertiary">{role.base_role_label} access</span>}
                    </span>
                  </CustomSelect.Option>
                ))}
              </CustomSelect>
            ) : (
              <CustomSelect
                value={formData.role}
                onChange={(value: EUserPermissions) => handleChange("role", Number(value) as EUserPermissions)}
                label={<span>{ROLE[formData.role as unknown as keyof typeof ROLE]}</span>}
                buttonClassName="w-full justify-between"
                className="w-full"
                input
              >
                {Object.keys(ROLE).map((item) => (
                  <CustomSelect.Option key={item} value={Number(item) as EUserPermissions}>
                    {ROLE[item as unknown as keyof typeof ROLE]}
                  </CustomSelect.Option>
                ))}
              </CustomSelect>
            )}
          </div>
          {formData.role !== EUserPermissions.GUEST && (
            <div className="space-y-1">
              <span className="text-13 font-medium text-tertiary">Teamspace</span>
              <GlobalTeamSelect
                workspaceSlug={workspaceSlug}
                value={formData.global_team_id}
                onChange={(value) => handleChange("global_team_id", value)}
                className="w-full"
                buttonClassName="w-full justify-between"
              />
            </div>
          )}
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="text-13 font-medium text-tertiary" htmlFor="direct-user-password">
                Temporary password
              </label>
              <button
                type="button"
                className="flex items-center gap-1 text-12 text-accent-primary hover:underline"
                onClick={() => {
                  handleChange("password", generateTemporaryPassword());
                  setShowPassword(true);
                }}
              >
                <RefreshCw className="size-3" />
                Auto-generate
              </button>
            </div>
            <div className="relative flex items-center">
              <Input
                id="direct-user-password"
                type={showPassword ? "text" : "password"}
                value={formData.password}
                onChange={(e) => handleChange("password", e.target.value)}
                onFocus={() => setIsPasswordFocused(true)}
                onBlur={() => setIsPasswordFocused(false)}
                className="w-full pr-10"
                autoComplete="new-password"
              />
              <button
                type="button"
                className="absolute right-3"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? (
                  <EyeOff className="size-4 stroke-placeholder" />
                ) : (
                  <Eye className="size-4 stroke-placeholder" />
                )}
              </button>
            </div>
            <PasswordStrengthIndicator password={formData.password} isFocused={isPasswordFocused} />
          </div>
          <label
            htmlFor="direct-user-welcome-email"
            className="flex cursor-pointer items-center gap-2 text-13 text-secondary"
          >
            <Checkbox
              id="direct-user-welcome-email"
              checked={formData.send_welcome_email}
              onChange={(e) => handleChange("send_welcome_email", e.target.checked)}
            />
            Send a welcome email with sign-in instructions (the password is not included)
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="lg" type="button" onClick={handleClose}>
              Cancel
            </Button>
            <Button variant="primary" size="lg" type="submit" disabled={isSubmitDisabled} loading={isSubmitting}>
              {isSubmitting ? "Creating account..." : "Create account"}
            </Button>
          </div>
        </form>
      )}
    </ModalCore>
  );
});
