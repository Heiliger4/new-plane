import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { observer } from "mobx-react";
import { Eye, EyeOff } from "lucide-react";
// plane imports
import { E_PASSWORD_STRENGTH } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { Input, PasswordStrengthIndicator } from "@plane/ui";
import { getPasswordStrength } from "@plane/utils";
// hooks
import { useUser } from "@/hooks/store/user";
// services
import { AuthService } from "@/services/auth.service";
// local imports
import { AuthBanner } from "./auth-banner";
import { FormContainer } from "./common/container";
import { AuthFormHeader } from "./common/header";

type TPasswordField = "current_password" | "new_password" | "confirm_password";

const authService = new AuthService();

type TPasswordInputProps = {
  id: TPasswordField;
  label: string;
  value: string;
  placeholder: string;
  autoComplete: string;
  onChange: (value: string) => void;
  onFocus?: () => void;
  onBlur?: () => void;
};

function PasswordInput(props: TPasswordInputProps) {
  const { id, label, value, placeholder, autoComplete, onChange, onFocus, onBlur } = props;
  const [isVisible, setIsVisible] = useState(false);
  const Icon = isVisible ? EyeOff : Eye;

  return (
    <div className="space-y-1">
      <label className="text-13 font-medium text-tertiary" htmlFor={id}>
        {label}
      </label>
      <div className="relative flex items-center rounded-md bg-surface-1">
        <Input
          id={id}
          name={id}
          type={isVisible ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onFocus={onFocus}
          onBlur={onBlur}
          placeholder={placeholder}
          className="h-10 w-full border border-strong !bg-surface-1 pr-12 placeholder:text-placeholder"
          autoComplete={autoComplete}
        />
        <button
          type="button"
          className="absolute right-3"
          onClick={() => setIsVisible((prev) => !prev)}
          aria-label={isVisible ? "Hide password" : "Show password"}
        >
          <Icon className="h-5 w-5 stroke-placeholder" />
        </button>
      </div>
    </div>
  );
}

export const ForcePasswordChangeForm = observer(function ForcePasswordChangeForm() {
  // store hooks
  const { data: currentUser, signOut } = useUser();
  // states
  const [formData, setFormData] = useState<Record<TPasswordField, string>>({
    current_password: "",
    new_password: "",
    confirm_password: "",
  });
  const [csrfToken, setCsrfToken] = useState<string | undefined>(undefined);
  const [isNewPasswordFocused, setIsNewPasswordFocused] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | undefined>(undefined);
  // derived values
  const needsCurrentPassword = !currentUser?.is_password_autoset;

  useEffect(() => {
    if (csrfToken === undefined)
      void authService.requestCSRFToken().then((data) => data?.csrf_token && setCsrfToken(data.csrf_token));
  }, [csrfToken]);

  const handleChange = (key: TPasswordField, value: string) => {
    setError(undefined);
    setFormData((prev) => ({ ...prev, [key]: value }));
  };

  const passwordsMismatch = !!formData.confirm_password && formData.new_password !== formData.confirm_password;
  const isSubmitDisabled = useMemo(
    () =>
      isSubmitting ||
      !csrfToken ||
      (needsCurrentPassword && !formData.current_password) ||
      getPasswordStrength(formData.new_password) !== E_PASSWORD_STRENGTH.STRENGTH_VALID ||
      formData.new_password !== formData.confirm_password,
    [isSubmitting, csrfToken, needsCurrentPassword, formData]
  );

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isSubmitDisabled || !csrfToken) return;
    setIsSubmitting(true);
    try {
      const response = await authService.completeForcedPasswordChange(csrfToken, {
        current_password: needsCurrentPassword ? formData.current_password : undefined,
        new_password: formData.new_password,
        confirm_password: formData.confirm_password,
      });
      // Full reload so every store loads with the now unrestricted session
      window.location.replace(response?.redirect_url || "/");
    } catch (err: unknown) {
      const message = (err as { error?: string; detail?: string } | undefined)?.error;
      const detail = (err as { detail?: string } | undefined)?.detail;
      setError(message ?? detail ?? "Something went wrong. Please try again.");
      setIsSubmitting(false);
    }
  };

  return (
    <FormContainer>
      <AuthFormHeader
        title="Change your password"
        description="Your administrator requires you to set a new password before you continue."
      />
      {currentUser?.email && (
        <p className="text-center text-13 text-tertiary">
          Signed in as <span className="font-medium text-primary">{currentUser.email}</span>
        </p>
      )}
      {error && <AuthBanner message={error} handleBannerData={() => setError(undefined)} />}
      <form className="space-y-4" onSubmit={(e) => void handleSubmit(e)}>
        {needsCurrentPassword && (
          <PasswordInput
            id="current_password"
            label="Current or temporary password"
            value={formData.current_password}
            placeholder="Enter the password you signed in with"
            autoComplete="current-password"
            onChange={(value) => handleChange("current_password", value)}
          />
        )}
        <div className="space-y-1">
          <PasswordInput
            id="new_password"
            label="New password"
            value={formData.new_password}
            placeholder="Enter a new password"
            autoComplete="new-password"
            onChange={(value) => handleChange("new_password", value)}
            onFocus={() => setIsNewPasswordFocused(true)}
            onBlur={() => setIsNewPasswordFocused(false)}
          />
          <PasswordStrengthIndicator password={formData.new_password} isFocused={isNewPasswordFocused} />
        </div>
        <div className="space-y-1">
          <PasswordInput
            id="confirm_password"
            label="Confirm new password"
            value={formData.confirm_password}
            placeholder="Re-enter the new password"
            autoComplete="new-password"
            onChange={(value) => handleChange("confirm_password", value)}
          />
          {passwordsMismatch && <span className="text-13 text-danger-primary">Passwords don&apos;t match.</span>}
        </div>
        <Button type="submit" variant="primary" className="w-full" size="xl" disabled={isSubmitDisabled}>
          {isSubmitting ? "Updating password..." : "Update password and continue"}
        </Button>
        <button
          type="button"
          className="w-full text-center text-13 text-tertiary hover:text-primary"
          onClick={() => void signOut()}
        >
          Sign out
        </button>
      </form>
    </FormContainer>
  );
});
