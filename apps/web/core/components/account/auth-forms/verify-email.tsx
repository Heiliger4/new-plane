import { useState } from "react";
import { CircleCheck, XCircle } from "lucide-react";
import { useTranslation } from "@plane/i18n";
import { Button } from "@plane/propel/button";
import { Input, Spinner } from "@plane/ui";
// hooks
import useTimer from "@/hooks/use-timer";
// services
import { AuthService } from "@/services/auth.service";

const authService = new AuthService();

type TApiError = { error?: string; resend_after?: number } | undefined;

const messageOf = (error: TApiError, fallback: string) =>
  typeof error?.error === "string" && error.error ? error.error : fallback;

type Props = {
  email: string;
  // what the server said when the code was sent (the same for every address)
  notice: string | undefined;
  resendAfter: number;
  handleEmailClear: () => void;
  onVerified: (token: string) => void;
};

/** Signing up: the address is confirmed with the 6-digit code we emailed before a password can be set. */
export function AuthVerifyEmailForm(props: Props) {
  const { email, notice, resendAfter, handleEmailClear, onVerified } = props;
  const { t } = useTranslation();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | undefined>(undefined);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isResending, setIsResending] = useState(false);
  const { timer: resendIn, setTimer: setResendIn } = useTimer(resendAfter);

  const verify = async () => {
    setError(undefined);
    setIsSubmitting(true);
    try {
      const { token } = await authService.verifySignUpCode({ email, code });
      onVerified(token);
    } catch (verifyError) {
      setError(messageOf(verifyError as TApiError, "That code couldn't be checked. Try again."));
    } finally {
      setIsSubmitting(false);
    }
  };

  const resend = async () => {
    setError(undefined);
    setIsResending(true);
    try {
      const response = await authService.sendSignUpCode({ email });
      setResendIn(response.resend_after ?? 60);
      setCode("");
    } catch (sendError) {
      const apiError = sendError as TApiError;
      if (apiError?.resend_after) setResendIn(apiError.resend_after);
      setError(messageOf(apiError, "The code couldn't be sent. Try again."));
    } finally {
      setIsResending(false);
    }
  };

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void verify();
      }}
    >
      {notice && <p className="text-13 text-secondary">{notice}</p>}
      <div className="space-y-1">
        <label htmlFor="email" className="text-13 font-medium text-tertiary">
          {t("auth.common.email.label")}
        </label>
        <div className="relative flex items-center rounded-md border border-strong bg-surface-1">
          <Input
            id="email"
            type="email"
            value={email}
            className="h-10 w-full disable-autofill-style border-0 placeholder:text-placeholder"
            disabled
          />
          <button
            type="button"
            className="absolute right-3 grid size-5 place-items-center"
            aria-label={t("aria_labels.auth_forms.clear_email")}
            onClick={handleEmailClear}
          >
            <XCircle className="size-5 stroke-placeholder" />
          </button>
        </div>
      </div>

      <div className="space-y-1">
        <label htmlFor="sign-up-code" className="text-13 font-medium text-tertiary">
          {t("auth.common.unique_code.label")}
        </label>
        <Input
          id="sign-up-code"
          value={code}
          onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
          placeholder={t("auth.common.unique_code.placeholder")}
          className="h-10 w-full disable-autofill-style border border-strong !bg-surface-1 placeholder:text-placeholder"
          inputMode="numeric"
          autoComplete="one-time-code"
          // oxlint-disable-next-line jsx-a11y/no-autofocus -- the one field this step is for
          autoFocus
        />
        <div className="flex w-full items-center justify-between px-1 pt-1 text-11">
          <p className="flex items-center gap-1 font-medium text-success-primary">
            <CircleCheck height={12} width={12} />
            {t("auth.common.unique_code.paste_code")}
          </p>
          <button
            type="button"
            onClick={() => void resend()}
            className={
              isResending || resendIn > 0
                ? "text-placeholder"
                : "font-medium text-accent-secondary hover:text-accent-secondary"
            }
            disabled={isResending || resendIn > 0}
          >
            {resendIn > 0
              ? t("auth.common.resend_in", { seconds: resendIn })
              : isResending
                ? t("auth.common.unique_code.requesting_new_code")
                : t("common.resend")}
          </button>
        </div>
        {error && <p className="text-13 text-danger-primary">{error}</p>}
      </div>

      <Button type="submit" variant="primary" className="w-full" size="xl" disabled={code.length !== 6 || isSubmitting}>
        {isSubmitting ? <Spinner height="20px" width="20px" /> : t("common.continue")}
      </Button>
    </form>
  );
}
