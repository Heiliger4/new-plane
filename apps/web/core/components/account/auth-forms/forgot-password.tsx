import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
// icons
import { CircleCheck, Eye, EyeOff, MailCheck } from "lucide-react";
// plane imports
import { E_PASSWORD_STRENGTH } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Button, getButtonStyling } from "@plane/propel/button";
import { Input, PasswordStrengthIndicator } from "@plane/ui";
import { cn, checkEmailValidity, getPasswordStrength } from "@plane/utils";
// hooks
import useTimer from "@/hooks/use-timer";
// services
import { AuthService } from "@/services/auth.service";
// local components
import { AuthBanner } from "./auth-banner";
import { FormContainer } from "./common/container";
import { AuthFormHeader } from "./common/header";

type TStep = "email" | "code" | "password" | "done";
type TApiError = { error?: string; code?: string; retry_after?: number } | undefined;

const CODE_LENGTH = 6;

// services
const authService = new AuthService();

const messageOf = (error: TApiError, fallback: string) =>
  typeof error?.error === "string" && error.error ? error.error : fallback;

/**
 * Forgot password: a 6-digit code is emailed, the code is checked, then a new password is set. Each step is checked
 * by the backend (the code is single-use, expires, and allows few attempts); the new password must meet the same
 * rules as everywhere else, and every open session of the account is signed out once it is changed.
 */
export const ForgotPasswordForm = observer(function ForgotPasswordForm() {
  // search params
  const searchParams = useSearchParams();
  // an old reset link leads here: those links no longer change the password
  const linkRetired = searchParams.get("error_code") === "RESET_LINK_RETIRED";
  // plane hooks
  const { t } = useTranslation();
  // states
  const [step, setStep] = useState<TStep>("email");
  const [email, setEmail] = useState(searchParams.get("email") ?? "");
  const [code, setCode] = useState("");
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isPasswordFocused, setIsPasswordFocused] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | undefined>(undefined);
  const [notice, setNotice] = useState<string | undefined>(
    linkRetired
      ? "Password reset links are no longer used. Enter your email and we'll send you a code instead."
      : undefined
  );
  const { timer: resendIn, setTimer: setResendIn } = useTimer(0);

  const emailIsValid = checkEmailValidity(email.trim());
  const passwordIsValid = getPasswordStrength(password) === E_PASSWORD_STRENGTH.STRENGTH_VALID;
  const passwordsMatch = password === confirmPassword;

  const sendCode = async () => {
    setError(undefined);
    setIsSubmitting(true);
    try {
      const response = await authService.requestPasswordResetCode({ email: email.trim() });
      setNotice(response.message);
      setResendIn(response.resend_after ?? 60);
      setCode("");
      setStep("code");
    } catch (requestError) {
      const apiError = requestError as TApiError;
      if (apiError?.code === "RATE_LIMIT_EXCEEDED" && apiError.retry_after) setResendIn(apiError.retry_after);
      setError(messageOf(apiError, "The code couldn't be sent. Try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const verifyCode = async () => {
    setError(undefined);
    setIsSubmitting(true);
    try {
      const response = await authService.verifyPasswordResetCode({ email: email.trim(), code });
      setToken(response.token);
      setNotice(undefined);
      setStep("password");
    } catch (verifyError) {
      const apiError = verifyError as TApiError;
      // a void code can't be retried: a new one has to be asked for
      if (apiError?.code === "CODE_LOCKED" || apiError?.code === "CODE_EXPIRED") setCode("");
      setError(messageOf(apiError, "That code couldn't be checked. Try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const resetPassword = async () => {
    setError(undefined);
    setIsSubmitting(true);
    try {
      await authService.completePasswordReset({
        email: email.trim(),
        token,
        password,
        confirm_password: confirmPassword,
      });
      setStep("done");
    } catch (resetError) {
      const apiError = resetError as TApiError;
      if (apiError?.code === "RESET_EXPIRED") {
        // the 10 minutes ran out: start again
        setToken("");
        setPassword("");
        setConfirmPassword("");
        setStep("email");
      }
      setError(messageOf(apiError, "The password couldn't be changed. Try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const errorLine = error ? (
    <p role="alert" className="text-13 text-danger-primary">
      {error}
    </p>
  ) : null;

  if (step === "done") {
    return (
      <FormContainer>
        <AuthFormHeader title="Password changed" description="You can sign in with your new password now." />
        <div className="space-y-4">
          <p className="flex items-start gap-2 rounded-md border border-subtle bg-layer-1 p-3 text-13 text-secondary">
            <CircleCheck className="mt-0.5 size-4 flex-shrink-0 text-success-primary" />
            For your security, everywhere this account was signed in has been signed out. If you use two-factor
            authentication, you&apos;ll still be asked for a code from your authenticator app.
          </p>
          <Link href="/" className={cn("w-full", getButtonStyling("primary", "xl"))}>
            {t("auth.common.back_to_sign_in")}
          </Link>
        </div>
      </FormContainer>
    );
  }

  if (step === "password") {
    return (
      <FormContainer>
        <AuthFormHeader title="Choose a new password" description={`For ${email.trim()}`} />
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (passwordIsValid && passwordsMatch) void resetPassword();
          }}
        >
          <div className="space-y-1">
            <label className="text-13 font-medium text-tertiary" htmlFor="new_password">
              {t("auth.common.password.label")}
            </label>
            <div className="relative flex items-center rounded-md bg-surface-1">
              <Input
                id="new_password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder={t("auth.common.password.placeholder")}
                className="h-10 w-full border border-strong !bg-surface-1 pr-12 placeholder:text-placeholder"
                onFocus={() => setIsPasswordFocused(true)}
                onBlur={() => setIsPasswordFocused(false)}
                autoComplete="new-password"
              />
              <button
                type="button"
                className="absolute right-3"
                onClick={() => setShowPassword((value) => !value)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? (
                  <EyeOff className="h-5 w-5 stroke-placeholder" />
                ) : (
                  <Eye className="h-5 w-5 stroke-placeholder" />
                )}
              </button>
            </div>
            <PasswordStrengthIndicator password={password} isFocused={isPasswordFocused} />
          </div>
          <div className="space-y-1">
            <label className="text-13 font-medium text-tertiary" htmlFor="confirm_new_password">
              {t("auth.common.password.confirm_password.label")}
            </label>
            <Input
              id="confirm_new_password"
              type={showPassword ? "text" : "password"}
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              placeholder={t("auth.common.password.confirm_password.placeholder")}
              className="h-10 w-full border border-strong !bg-surface-1 pr-12 placeholder:text-placeholder"
              hasError={Boolean(confirmPassword) && !passwordsMatch}
              autoComplete="new-password"
            />
            {Boolean(confirmPassword) && !passwordsMatch && confirmPassword.length >= password.length && (
              <span className="text-13 text-danger-primary">{t("auth.common.password.errors.match")}</span>
            )}
          </div>
          {errorLine}
          <Button
            type="submit"
            variant="primary"
            className="w-full"
            size="xl"
            disabled={!passwordIsValid || !passwordsMatch}
            loading={isSubmitting}
          >
            Reset password
          </Button>
        </form>
      </FormContainer>
    );
  }

  if (step === "code") {
    return (
      <FormContainer>
        <AuthFormHeader title="Enter the code" description={`Enter the 6-digit code sent to ${email.trim()}.`} />
        {notice && <AuthBanner message={notice} handleBannerData={() => setNotice(undefined)} />}
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (code.length === CODE_LENGTH) void verifyCode();
          }}
        >
          <div className="space-y-1">
            <label className="text-13 font-medium text-tertiary" htmlFor="reset_code">
              Verification code
            </label>
            <Input
              id="reset_code"
              value={code}
              // no maxLength: a pasted "123 456" or "123-456" must keep all six digits
              onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH))}
              placeholder="123456"
              inputMode="numeric"
              autoComplete="one-time-code"
              hasError={Boolean(error)}
              className="font-mono h-10 w-full border border-strong !bg-surface-1 text-center text-16 tracking-[0.5em] placeholder:text-placeholder"
            />
            <p className="flex items-center gap-1 px-1 text-11 text-tertiary">
              <MailCheck className="size-3" /> The code works for 10 minutes. Check your spam folder if it doesn&apos;t
              arrive.
            </p>
          </div>
          {errorLine}
          <Button
            type="submit"
            variant="primary"
            className="w-full"
            size="xl"
            disabled={code.length !== CODE_LENGTH}
            loading={isSubmitting}
          >
            Verify code
          </Button>
          <div className="flex items-center justify-between gap-2">
            <Button
              variant="link"
              size="sm"
              onClick={() => {
                setError(undefined);
                setStep("email");
              }}
            >
              Use another email
            </Button>
            <Button variant="link" size="sm" disabled={resendIn > 0 || isSubmitting} onClick={() => void sendCode()}>
              {resendIn > 0 ? t("auth.common.resend_in", { seconds: resendIn }) : "Send a new code"}
            </Button>
          </div>
        </form>
      </FormContainer>
    );
  }

  return (
    <FormContainer>
      <AuthFormHeader title="Reset password" description="We'll email you a 6-digit code to confirm it's you." />
      {notice && <AuthBanner message={notice} handleBannerData={() => setNotice(undefined)} />}
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (emailIsValid && resendIn <= 0) void sendCode();
        }}
      >
        <div className="space-y-1">
          <label className="text-13 font-medium text-tertiary" htmlFor="email">
            {t("auth.common.email.label")}
          </label>
          <Input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            hasError={Boolean(email) && !emailIsValid}
            placeholder={t("auth.common.email.placeholder")}
            className="h-10 w-full border border-strong !bg-surface-1 pr-12 placeholder:text-placeholder"
            autoComplete="email"
          />
          {Boolean(email) && !emailIsValid && (
            <span className="text-13 text-danger-primary">{t("auth.common.email.errors.invalid")}</span>
          )}
        </div>
        {errorLine}
        <Button
          type="submit"
          variant="primary"
          className="w-full"
          size="xl"
          disabled={!emailIsValid || resendIn > 0}
          loading={isSubmitting}
        >
          {resendIn > 0 ? t("auth.common.resend_in", { seconds: resendIn }) : "Send code"}
        </Button>
        <Link href="/" className={cn("w-full", getButtonStyling("link", "lg"))}>
          {t("auth.common.back_to_sign_in")}
        </Link>
      </form>
    </FormContainer>
  );
});
