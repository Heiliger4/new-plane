import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import QRCode from "qrcode";
import { Check, Copy, Download, KeyRound, LogOut, ShieldCheck, Smartphone } from "lucide-react";
// plane imports
import { API_BASE_URL } from "@plane/constants";
import { Button } from "@plane/propel/button";
import { EaglelionSpinner } from "@plane/propel/icons";
import { cn } from "@plane/utils";
// components
import { EaglelionAuthShell } from "@/components/branding/auth-shell";
// services
import { AuthService } from "@/services/auth.service";
import type { TTwoFactorSetup, TTwoFactorStatus } from "@/services/two-factor.service";
import { twoFactorService } from "@/services/two-factor.service";

const authService = new AuthService();

/** Only same-site paths, so the redirect after confirming can't be pointed elsewhere. */
const safeNextPath = (value: string | null) =>
  value && value.startsWith("/") && !value.startsWith("//") ? value : "/";

const groupSecret = (secret: string) => secret.match(/.{1,4}/g)?.join(" ") ?? secret;

function CodeInput(props: { onSubmit: (code: string) => void; isSubmitting: boolean; allowRecovery?: boolean }) {
  const { onSubmit, isSubmitting, allowRecovery } = props;
  const [code, setCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => inputRef.current?.focus(), [useRecovery]);
  const isComplete = useRecovery ? code.replace(/[^a-z0-9]/gi, "").length >= 12 : code.length === 6;

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (isComplete) onSubmit(code);
      }}
    >
      <input
        ref={inputRef}
        value={code}
        onChange={(event) =>
          setCode(useRecovery ? event.target.value.slice(0, 20) : event.target.value.replace(/\D/g, "").slice(0, 6))
        }
        inputMode={useRecovery ? "text" : "numeric"}
        autoComplete="one-time-code"
        placeholder={useRecovery ? "xxxx-xxxx-xxxx" : "000000"}
        aria-label={useRecovery ? "Recovery code" : "6-digit code"}
        className={cn(
          "w-full rounded-xl border border-subtle bg-surface-1 px-4 py-3 text-center text-primary outline-none placeholder:text-placeholder focus:border-[rgba(160,58,67,0.8)]",
          useRecovery
            ? "tracking-wider font-code text-16"
            : "text-[1.75rem] font-semibold tracking-[0.5em] tabular-nums"
        )}
      />
      <Button
        type="submit"
        variant="primary"
        size="lg"
        className="w-full"
        loading={isSubmitting}
        disabled={!isComplete}
      >
        Confirm
      </Button>
      {allowRecovery && (
        <button
          type="button"
          onClick={() => {
            setUseRecovery((value) => !value);
            setCode("");
          }}
          className="w-full text-center text-12 text-secondary hover:text-primary"
        >
          {useRecovery ? "Use a code from your authenticator app" : "Lost your phone? Use a recovery code"}
        </button>
      )}
    </form>
  );
}

function CopyButton(props: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard?.writeText(props.value).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1600);
          return undefined;
        });
      }}
      className="flex items-center gap-1 rounded-md px-2 py-1 text-12 text-secondary hover:bg-layer-1 hover:text-primary"
    >
      {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} {copied ? "Copied" : props.label}
    </button>
  );
}

function StepHeader(props: { title: string; subtitle: string }) {
  const { title, subtitle } = props;
  return (
    <div className="space-y-1.5 text-center">
      <p className="flex items-center justify-center gap-1.5 text-11 font-semibold tracking-[0.25em] text-[rgb(160,58,67)] uppercase">
        <ShieldCheck className="h-3.5 w-3.5" /> Two-factor
      </p>
      <h1 className="text-[1.6rem] leading-tight font-bold tracking-tight text-primary">{title}</h1>
      <p className="text-14 text-secondary">{subtitle}</p>
    </div>
  );
}

/**
 * Strict two-factor authentication. People without an authenticator set one up here (add the key to Google
 * Authenticator or a similar app, then enter a code); everyone confirms each new sign-in with a 6-digit code.
 */
export function TwoFactorRoot() {
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next_path"));
  // ?setup=1: someone choosing to set it up when nothing requires it yet (e.g. an admin about to require it)
  const wantsSetup = searchParams.get("setup") === "1";
  const [status, setStatus] = useState<TTwoFactorStatus | null>(null);
  const [setup, setSetup] = useState<TTwoFactorSetup | null>(null);
  const [qrCode, setQrCode] = useState<string | null>(null);
  const [showKey, setShowKey] = useState(false);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    twoFactorService
      .status()
      .then((data) => {
        if (data.verified || (!data.required && !(wantsSetup && !data.enrolled))) {
          window.location.replace(nextPath);
          return undefined;
        }
        setStatus(data);
        if (!data.enrolled) return twoFactorService.setup().then(setSetup);
        return undefined;
      })
      .catch((err: { error?: string } | undefined) => setError(err?.error ?? "Something went wrong. Reload the page."));
  }, [nextPath, wantsSetup]);

  // the QR code is drawn here in the browser, so the secret never leaves the page
  useEffect(() => {
    if (!setup) return;
    QRCode.toDataURL(setup.otpauth_url, {
      margin: 1,
      width: 384,
      errorCorrectionLevel: "M",
      color: { dark: "#1f1416", light: "#ffffff" },
    })
      .then(setQrCode)
      .catch(() => setShowKey(true));
  }, [setup]);

  const verify = async (code: string) => {
    setIsSubmitting(true);
    setError(null);
    try {
      const result = await twoFactorService.verify(code);
      if (result.recovery_codes?.length) setRecoveryCodes(result.recovery_codes);
      else window.location.replace(nextPath);
    } catch (err) {
      setError((err as { error?: string } | undefined)?.error ?? "That code didn't work. Try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const signOut = () => void authService.signOut(API_BASE_URL);

  const downloadCodes = () => {
    if (!recoveryCodes) return;
    const blob = new Blob(
      [`Eaglelion recovery codes for ${status?.email ?? ""}\nEach code works once.\n\n${recoveryCodes.join("\n")}\n`],
      { type: "text/plain" }
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "eaglelion-recovery-codes.txt";
    link.click();
    URL.revokeObjectURL(link.href);
  };

  return (
    <EaglelionAuthShell
      topRight={
        status?.email ? (
          <span className="flex items-center gap-3">
            {status.email}
            <button type="button" onClick={signOut} className="flex items-center gap-1 hover:text-primary">
              <LogOut className="h-3.5 w-3.5" /> Sign out
            </button>
          </span>
        ) : undefined
      }
    >
      <div className="w-full max-w-[24rem] space-y-6">
        {!status && !error && (
          <div className="flex justify-center py-16">
            <EaglelionSpinner size={48} />
          </div>
        )}

        {recoveryCodes ? (
          <>
            <StepHeader
              title="Save your recovery codes"
              subtitle="If you lose your phone, each of these codes lets you in once."
            />
            <div className="grid grid-cols-2 gap-2 rounded-xl border border-subtle bg-layer-1 p-4 font-code text-14 text-primary">
              {recoveryCodes.map((code) => (
                <span key={code} className="text-center tracking-wide">
                  {code}
                </span>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <CopyButton value={recoveryCodes.join("\n")} label="Copy all" />
              <button
                type="button"
                onClick={downloadCodes}
                className="flex items-center gap-1 rounded-md px-2 py-1 text-12 text-secondary hover:bg-layer-1 hover:text-primary"
              >
                <Download className="h-3.5 w-3.5" /> Download
              </button>
            </div>
            <Button variant="primary" size="lg" className="w-full" onClick={() => window.location.replace(nextPath)}>
              I&apos;ve saved them, continue
            </Button>
          </>
        ) : status && !status.enrolled ? (
          <>
            <StepHeader
              title="Set up two-factor authentication"
              subtitle={
                status.required_by?.length
                  ? `${status.required_by.join(", ")} requires an authenticator app to sign in. It takes a minute.`
                  : status.required
                    ? "Eaglelion requires an authenticator app to sign in. It takes a minute."
                    : "Protect your account with an authenticator app. It takes a minute."
              }
            />
            <ol className="space-y-4 text-13 text-secondary">
              <li className="flex gap-3">
                <span className="grid h-6 w-6 flex-shrink-0 place-items-center rounded-full bg-layer-2 text-12 font-semibold text-primary">
                  1
                </span>
                <span>
                  Install <span className="font-medium text-primary">Google Authenticator</span> (or Microsoft
                  Authenticator, Authy, 1Password) on your phone.
                </span>
              </li>
              <li className="flex gap-3">
                <span className="grid h-6 w-6 flex-shrink-0 place-items-center rounded-full bg-layer-2 text-12 font-semibold text-primary">
                  2
                </span>
                <span className="min-w-0 flex-1 space-y-2">
                  <span className="block">
                    In the app, tap <span className="font-medium text-primary">+</span> then{" "}
                    <span className="font-medium text-primary">Scan a QR code</span>, and point your camera here:
                  </span>
                  {setup && qrCode ? (
                    <span className="flex justify-center">
                      <img
                        src={qrCode}
                        alt="QR code to add Eaglelion to your authenticator app"
                        className="h-48 w-48 rounded-xl bg-white p-2 shadow-raised-100"
                      />
                    </span>
                  ) : (
                    <span className="mx-auto block h-48 w-48 animate-pulse rounded-xl bg-layer-1" />
                  )}
                  {setup && (
                    <span className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
                      <a
                        href={setup.otpauth_url}
                        className="inline-flex items-center gap-1.5 text-12 font-medium text-[rgb(160,58,67)] hover:underline"
                      >
                        <Smartphone className="h-3.5 w-3.5" /> On this phone? Open in the app
                      </a>
                      <button
                        type="button"
                        onClick={() => setShowKey((value) => !value)}
                        className="text-12 text-tertiary hover:text-primary"
                      >
                        {showKey ? "Hide the key" : "Can't scan? Enter a key instead"}
                      </button>
                    </span>
                  )}
                  {setup && showKey && (
                    <span className="flex items-center justify-between gap-2 rounded-lg border border-subtle bg-layer-1 py-1.5 pr-1.5 pl-3">
                      <span className="tracking-wider font-code text-13 break-all text-primary">
                        {groupSecret(setup.secret)}
                      </span>
                      <CopyButton value={setup.secret} label="Copy" />
                    </span>
                  )}
                </span>
              </li>
              <li className="flex gap-3">
                <span className="grid h-6 w-6 flex-shrink-0 place-items-center rounded-full bg-layer-2 text-12 font-semibold text-primary">
                  3
                </span>
                <span>Enter the 6-digit code the app shows for Eaglelion.</span>
              </li>
            </ol>
            <CodeInput onSubmit={(code) => void verify(code)} isSubmitting={isSubmitting} />
          </>
        ) : status ? (
          <>
            <StepHeader title="Confirm it's you" subtitle="Enter the 6-digit code from your authenticator app." />
            <CodeInput onSubmit={(code) => void verify(code)} isSubmitting={isSubmitting} allowRecovery />
            <p className="flex items-start gap-2 text-12 text-tertiary">
              <KeyRound className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
              No phone and no recovery codes? Ask a workspace admin to reset your two-factor authentication.
            </p>
          </>
        ) : null}

        {error && (
          <p className="rounded-lg border border-[rgba(239,68,68,0.35)] bg-[rgba(239,68,68,0.08)] px-3 py-2 text-13 text-danger-primary">
            {error}
          </p>
        )}
      </div>
    </EaglelionAuthShell>
  );
}
