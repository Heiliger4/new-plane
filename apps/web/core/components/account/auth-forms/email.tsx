import type { FormEvent } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import { observer } from "mobx-react";
// icons
import { CircleAlert, History, Mail, X, XCircle } from "lucide-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import { Button } from "@plane/propel/button";
import type { IEmailCheckData } from "@plane/types";
import { Input, Spinner } from "@plane/ui";
import { cn, checkEmailValidity } from "@plane/utils";
import { adoptAutofill } from "@/helpers/autofill.helper";
import { forgetEmail, getRecentEmails, suggestEmails } from "@/helpers/recent-emails.helper";
// helpers
type TAuthEmailForm = {
  defaultEmail: string;
  onSubmit: (data: IEmailCheckData) => Promise<void>;
};

export const AuthEmailForm = observer(function AuthEmailForm(props: TAuthEmailForm) {
  const { onSubmit, defaultEmail } = props;
  // states
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [email, setEmail] = useState(defaultEmail);
  // plane hooks
  const { t } = useTranslation();
  const emailError = useMemo(
    () => (email && !checkEmailValidity(email) ? { email: "auth.common.email.errors.invalid" } : undefined),
    [email]
  );

  // the emails that signed in on this browser before: picking one continues with it
  const [recentEmails, setRecentEmails] = useState<string[]>([]);
  // they show in a list under the field once it's clicked or typed in
  const [isListOpen, setIsListOpen] = useState(false);
  useEffect(() => setRecentEmails(getRecentEmails()), []);
  const suggestions = useMemo(() => suggestEmails(recentEmails, email), [recentEmails, email]);

  const submitEmail = async (value: string) => {
    setIsSubmitting(true);
    const payload: IEmailCheckData = {
      email: value,
    };
    await onSubmit(payload);
    setIsSubmitting(false);
  };

  const handleFormSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    await submitEmail(email);
  };

  // the list stays as it is until the next step replaces the form: closing it first (or filling the field, which
  // filters the picked email out of it) shrinks the card and the next step grows it again, a visible jump
  const handlePickEmail = async (value: string) => {
    await submitEmail(value);
    setEmail(value);
    setIsListOpen(false);
  };

  const handleForgetEmail = (value: string) => {
    forgetEmail(value);
    setRecentEmails(getRecentEmails());
    inputRef.current?.focus();
  };

  const isButtonDisabled = email.length === 0 || Boolean(emailError?.email) || isSubmitting;

  const [isFocused, setIsFocused] = useState(true);
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <form onSubmit={handleFormSubmit} className="space-y-4">
      <div className="space-y-1">
        <label htmlFor="email" className="text-13 font-medium text-tertiary">
          {t("auth.common.email.label")}
        </label>
        <div
          className={cn(
            `relative flex items-center rounded-md border bg-surface-1`,
            !isFocused && Boolean(emailError?.email) ? `border-danger-strong` : `border-strong`
          )}
          onFocus={() => {
            setIsFocused(true);
          }}
          onBlur={() => {
            setIsFocused(false);
          }}
        >
          {/* the dark sign-in card shows a mail icon in the field */}
          <Mail aria-hidden className="pointer-events-none absolute left-3 hidden size-4 text-placeholder dark:block" />
          <Input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              setIsListOpen(true);
            }}
            onClick={() => setIsListOpen(true)}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") setIsListOpen(true);
              if (e.key === "Escape") setIsListOpen(false);
            }}
            onBlur={() => setIsListOpen(false)}
            onFocus={(e) => adoptAutofill(e, email, setEmail)}
            onAnimationStart={(e) => adoptAutofill(e, email, setEmail)}
            placeholder={t("auth.common.email.placeholder")}
            className={`h-10 w-full disable-autofill-style border-0 placeholder:text-placeholder autofill:bg-danger-primary focus:bg-none active:bg-transparent dark:pl-9`}
            autoComplete="off"
            // oxlint-disable-next-line jsx-a11y/no-autofocus -- the one field this step is for
            autoFocus
            ref={inputRef}
          />
          {email.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setEmail("");
                inputRef.current?.focus();
              }}
              className="absolute right-3 grid size-5 place-items-center"
              aria-label={t("aria_labels.auth_forms.clear_email")}
              tabIndex={-1}
            >
              <XCircle className="size-5 stroke-placeholder" />
            </button>
          )}
        </div>
        {emailError?.email && !isFocused && (
          <p className="flex items-center gap-1 px-0.5 text-11 text-danger-primary">
            <CircleAlert height={12} width={12} />
            {t(emailError.email)}
          </p>
        )}
        {isListOpen && suggestions.length > 0 && (
          // mouse down keeps the field focused, so the list is still there when the click lands
          <div
            role="presentation"
            onMouseDown={(e) => e.preventDefault()}
            className="overflow-hidden rounded-md border border-subtle bg-surface-1 shadow-raised-100"
          >
            <p className="px-3 pt-2 pb-1 text-11 font-medium text-tertiary">Recently used on this device</p>
            <ul>
              {suggestions.map((recent) => (
                <li key={recent} className="flex items-center">
                  <button
                    type="button"
                    onClick={() => void handlePickEmail(recent)}
                    disabled={isSubmitting}
                    className="flex min-w-0 flex-1 items-center gap-2 px-3 py-2 text-left text-13 text-secondary hover:bg-layer-1-hover"
                  >
                    <History className="size-3.5 shrink-0 text-placeholder" />
                    <span className="truncate">{recent}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleForgetEmail(recent)}
                    className="mr-1 grid size-7 shrink-0 place-items-center rounded-sm text-placeholder hover:bg-layer-1-hover hover:text-secondary"
                    aria-label={`Forget ${recent} on this device`}
                    title="Forget on this device"
                  >
                    <X className="size-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <Button type="submit" variant="primary" className="w-full" size="xl" disabled={isButtonDisabled}>
        {isSubmitting ? <Spinner height="20px" width="20px" /> : t("common.continue")}
      </Button>
    </form>
  );
});
