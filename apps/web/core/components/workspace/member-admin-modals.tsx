import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { observer } from "mobx-react";
import { Copy, Eye, EyeOff, RefreshCw } from "lucide-react";
// plane imports
import { E_PASSWORD_STRENGTH } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { TOAST_TYPE, setToast } from "@plane/propel/toast";
import type { IUser } from "@plane/types";
import { Checkbox, EModalPosition, EModalWidth, Input, ModalCore, PasswordStrengthIndicator } from "@plane/ui";
import { copyTextToClipboard, getPasswordStrength } from "@plane/utils";
// components
import { generateTemporaryPassword } from "@/components/workspace/direct-create-user-modal";
// hooks
import { useMember } from "@/hooks/store/use-member";

/** the member's account as the members table has it */
type TMember = Pick<IUser, "id"> & Partial<Pick<IUser, "first_name" | "last_name" | "display_name" | "email">>;

type ModalProps = {
  member: TMember | null;
  workspaceSlug: string;
  onClose: () => void;
};

const errorText = (err: unknown, fallback: string) => (err as { error?: string } | undefined)?.error ?? fallback;

/** An admin corrects a member's first, last and display name. */
export const EditMemberDetailsModal = observer(function EditMemberDetailsModal(props: ModalProps) {
  const { member, workspaceSlug, onClose } = props;
  const {
    workspace: { updateMemberDetails },
  } = useMember();
  const [values, setValues] = useState({ first_name: "", last_name: "", display_name: "" });
  const [error, setError] = useState<string>();
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!member) return;
    setValues({
      first_name: member.first_name ?? "",
      last_name: member.last_name ?? "",
      display_name: member.display_name ?? "",
    });
    setError(undefined);
  }, [member]);

  const change = (key: keyof typeof values, value: string) => {
    setError(undefined);
    setValues((prev) => ({ ...prev, [key]: value }));
  };

  const isSubmitDisabled = isSubmitting || !values.first_name.trim() || !values.display_name.trim();

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!member || isSubmitDisabled) return;
    setIsSubmitting(true);
    try {
      await updateMemberDetails(workspaceSlug, member.id, {
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        display_name: values.display_name.trim(),
      });
      setToast({ type: TOAST_TYPE.SUCCESS, title: "Saved", message: `${values.display_name.trim()} is updated.` });
      onClose();
    } catch (err) {
      setError(errorText(err, "The details could not be saved. Please try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const field = (key: keyof typeof values, label: string, hint?: string) => (
    <div className="space-y-1">
      <label className="text-13 font-medium text-tertiary" htmlFor={`member-${key}`}>
        {label}
      </label>
      <Input
        id={`member-${key}`}
        value={values[key]}
        onChange={(e) => change(key, e.target.value)}
        className="w-full"
        autoComplete="off"
      />
      {hint && <p className="text-11 text-tertiary">{hint}</p>}
    </div>
  );

  return (
    <ModalCore isOpen={!!member} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.LG}>
      <form className="space-y-4 p-5" onSubmit={(e) => void handleSubmit(e)}>
        <div className="space-y-1">
          <h3 className="text-h4-medium text-primary">Edit member</h3>
          <p className="text-13 text-secondary">{member?.email}. The name changes everywhere this person appears.</p>
        </div>
        {error && (
          <p className="rounded-md bg-danger-subtle px-3 py-2 text-13 text-danger-primary" role="alert">
            {error}
          </p>
        )}
        <div className="grid grid-cols-2 gap-3">
          {field("first_name", "First name")}
          {field("last_name", "Last name")}
        </div>
        {field("display_name", "Display name", "Shown in mentions and lists; no spaces.")}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" size="lg" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" size="lg" type="submit" disabled={isSubmitDisabled} loading={isSubmitting}>
            {isSubmitting ? "Saving..." : "Save"}
          </Button>
        </div>
      </form>
    </ModalCore>
  );
});

/** An admin sets a new password for a member and gives it to them. */
export const ResetMemberPasswordModal = observer(function ResetMemberPasswordModal(props: ModalProps) {
  const { member, workspaceSlug, onClose } = props;
  const {
    workspace: { resetMemberPassword },
  } = useMember();
  const [password, setPassword] = useState("");
  const [requireChange, setRequireChange] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [isPasswordFocused, setIsPasswordFocused] = useState(false);
  const [error, setError] = useState<string>();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [done, setDone] = useState<{ password: string; requireChange: boolean }>();

  useEffect(() => {
    if (!member) return;
    setPassword("");
    setRequireChange(true);
    setShowPassword(false);
    setError(undefined);
    setDone(undefined);
  }, [member]);

  const isSubmitDisabled = isSubmitting || getPasswordStrength(password) !== E_PASSWORD_STRENGTH.STRENGTH_VALID;
  const who = member?.display_name || member?.email || "";

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!member || isSubmitDisabled) return;
    setIsSubmitting(true);
    try {
      await resetMemberPassword(workspaceSlug, member.id, { password, require_change: requireChange });
      setDone({ password, requireChange });
    } catch (err) {
      setError(errorText(err, "The password could not be reset. Please try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const copyDetails = async () => {
    if (!member || !done) return;
    await copyTextToClipboard(`Email: ${member.email}\nPassword: ${done.password}`);
    setToast({ type: TOAST_TYPE.SUCCESS, title: "Copied", message: "Sign-in details copied to clipboard." });
  };

  return (
    <ModalCore isOpen={!!member} handleClose={onClose} position={EModalPosition.TOP} width={EModalWidth.XL}>
      {done ? (
        <div className="space-y-4 p-5">
          <div className="space-y-1">
            <h3 className="text-h4-medium text-primary">Password reset</h3>
            <p className="text-13 text-secondary">
              {who} was signed out everywhere. Give them these sign-in details
              {done.requireChange ? "; they choose their own password when they sign in." : "."}
            </p>
          </div>
          <div className="font-mono space-y-2 rounded-md border border-subtle bg-layer-1 p-3 text-13">
            <div>
              <span className="text-tertiary">Email: </span>
              {member?.email}
            </div>
            <div>
              <span className="text-tertiary">Password: </span>
              {done.password}
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="lg" onClick={() => void copyDetails()}>
              <Copy className="size-3.5" />
              Copy details
            </Button>
            <Button variant="primary" size="lg" onClick={onClose}>
              Done
            </Button>
          </div>
        </div>
      ) : (
        <form className="space-y-4 p-5" onSubmit={(e) => void handleSubmit(e)}>
          <div className="space-y-1">
            <h3 className="text-h4-medium text-primary">Reset password</h3>
            <p className="text-13 text-secondary">
              Set a new password for <span className="font-medium text-primary">{who}</span>. Their old password stops
              working and they are signed out everywhere.
            </p>
          </div>
          {error && (
            <p className="rounded-md bg-danger-subtle px-3 py-2 text-13 text-danger-primary" role="alert">
              {error}
            </p>
          )}
          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="text-13 font-medium text-tertiary" htmlFor="member-new-password">
                New password
              </label>
              <button
                type="button"
                className="flex items-center gap-1 text-12 text-accent-primary hover:underline"
                onClick={() => {
                  setError(undefined);
                  setPassword(generateTemporaryPassword());
                  setShowPassword(true);
                }}
              >
                <RefreshCw className="size-3" />
                Auto-generate
              </button>
            </div>
            <div className="relative flex items-center">
              <Input
                id="member-new-password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => {
                  setError(undefined);
                  setPassword(e.target.value);
                }}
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
            <PasswordStrengthIndicator password={password} isFocused={isPasswordFocused} />
          </div>
          <label
            htmlFor="member-require-change"
            className="flex cursor-pointer items-center gap-2 text-13 text-secondary"
          >
            <Checkbox
              id="member-require-change"
              checked={requireChange}
              onChange={(e) => setRequireChange(e.target.checked)}
            />
            Ask them to choose their own password when they next sign in
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" size="lg" type="button" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" size="lg" type="submit" disabled={isSubmitDisabled} loading={isSubmitting}>
              {isSubmitting ? "Resetting..." : "Reset password"}
            </Button>
          </div>
        </form>
      )}
    </ModalCore>
  );
});
