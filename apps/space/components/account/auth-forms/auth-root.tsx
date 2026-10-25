import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
// plane imports
import { AuthService, SitesAuthService } from "@plane/services";
import type { IEmailCheckData } from "@plane/types";
import { OAuthOptions } from "@plane/ui";
// helpers
import type { TAuthErrorInfo } from "@/helpers/authentication.helper";
import { EErrorAlertType, authErrorHandler, EAuthenticationErrorCodes } from "@/helpers/authentication.helper";
// hooks
import { useOAuthConfig } from "@/hooks/oauth";
import { useInstance } from "@/hooks/store/use-instance";
// types
import { EAuthModes, EAuthSteps } from "@/types/auth";
// local imports
import { TermsAndConditions } from "../terms-and-conditions";
import { AuthBanner } from "./auth-banner";
import { AuthHeader } from "./auth-header";
import { AuthEmailForm } from "./email";
import { AuthPasswordForm } from "./password";
import { AuthUniqueCodeForm } from "./unique-code";
import { AuthVerifyEmailForm } from "./verify-email";

const authService = new SitesAuthService();
const accountService = new AuthService();

export const AuthRoot = observer(function AuthRoot() {
  // router params
  const searchParams = useSearchParams();
  const emailParam = searchParams.get("email") || undefined;
  const error_code = searchParams.get("error_code") || undefined;
  const nextPath = searchParams.get("next_path") || undefined;
  // states
  const [authMode, setAuthMode] = useState<EAuthModes>(EAuthModes.SIGN_IN);
  const [authStep, setAuthStep] = useState<EAuthSteps>(EAuthSteps.EMAIL);
  const [email, setEmail] = useState(emailParam ? emailParam.toString() : "");
  const [errorInfo, setErrorInfo] = useState<TAuthErrorInfo | undefined>(undefined);
  const [isPasswordAutoset, setIsPasswordAutoset] = useState(true);
  // signing up: what the server said when the code was sent, and the token a correct code was exchanged for
  const [signUpNotice, setSignUpNotice] = useState<string | undefined>(undefined);
  const [resendAfter, setResendAfter] = useState(60);
  const [verificationToken, setVerificationToken] = useState<string | undefined>(undefined);
  // hooks
  const { config } = useInstance();

  useEffect(() => {
    if (error_code) {
      const errorhandler = authErrorHandler(error_code?.toString() as EAuthenticationErrorCodes);
      if (errorhandler) {
        if (errorhandler.code === EAuthenticationErrorCodes.AUTHENTICATION_FAILED_SIGN_IN) {
          setAuthMode(EAuthModes.SIGN_IN);
          setAuthStep(EAuthSteps.PASSWORD);
        }
        // a failed sign-up starts again from the email (the confirmed-address token was for one try)
        if (
          [
            EAuthenticationErrorCodes.AUTHENTICATION_FAILED_SIGN_UP,
            EAuthenticationErrorCodes.EMAIL_VERIFICATION_REQUIRED,
          ].includes(errorhandler.code)
        ) {
          setAuthMode(EAuthModes.SIGN_UP);
          setAuthStep(EAuthSteps.EMAIL);
        }
        if (
          [
            EAuthenticationErrorCodes.INVALID_MAGIC_CODE_SIGN_IN,
            EAuthenticationErrorCodes.EXPIRED_MAGIC_CODE_SIGN_IN,
            EAuthenticationErrorCodes.EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_IN,
          ].includes(errorhandler.code)
        ) {
          setAuthMode(EAuthModes.SIGN_IN);
          setAuthStep(EAuthSteps.UNIQUE_CODE);
        }
        if (
          [
            EAuthenticationErrorCodes.INVALID_MAGIC_CODE_SIGN_UP,
            EAuthenticationErrorCodes.EXPIRED_MAGIC_CODE_SIGN_UP,
            EAuthenticationErrorCodes.EMAIL_CODE_ATTEMPT_EXHAUSTED_SIGN_UP,
          ].includes(errorhandler.code)
        ) {
          setAuthMode(EAuthModes.SIGN_UP);
          setAuthStep(EAuthSteps.UNIQUE_CODE);
        }
        setErrorInfo(errorhandler);
      }
    }
  }, [error_code]);

  const isSMTPConfigured = config?.is_smtp_configured || false;
  const isMagicLoginEnabled = config?.is_magic_login_enabled || false;
  const isEmailPasswordEnabled = config?.is_email_password_enabled || false;
  const oAuthActionText = authMode === EAuthModes.SIGN_UP ? "Sign up" : "Sign in";
  const { isOAuthEnabled, oAuthOptions } = useOAuthConfig(oAuthActionText);

  // submit handler- email step. The answers never tell whether the address has an account: signing in asks for the
  // password (or a code), signing up first confirms the address with an emailed code.
  const handleEmailVerification = async (data: IEmailCheckData) => {
    setEmail(data.email);
    setErrorInfo(undefined);
    setVerificationToken(undefined);
    try {
      const response = await authService.emailCheck(data);
      if (isSMTPConfigured && isMagicLoginEnabled && response.status === "MAGIC_CODE") {
        setAuthStep(EAuthSteps.UNIQUE_CODE);
        await generateEmailUniqueCode(data.email);
      } else if (!isEmailPasswordEnabled) {
        setErrorInfo(authErrorHandler("5005" as EAuthenticationErrorCodes));
      } else if (authMode === EAuthModes.SIGN_UP) {
        const sent = await accountService.sendSignUpCode({ email: data.email });
        setSignUpNotice(sent.message);
        setResendAfter(sent.resend_after ?? 60);
        setAuthStep(EAuthSteps.VERIFY_EMAIL);
      } else {
        setIsPasswordAutoset(false);
        setAuthStep(EAuthSteps.PASSWORD);
      }
    } catch (error) {
      const apiError = error as { error_code?: string | number; code?: string; error?: string } | undefined;
      // sending the sign-up code answers with a readable message and a named code (e.g. RATE_LIMIT_EXCEEDED)
      const named = apiError?.code
        ? EAuthenticationErrorCodes[apiError.code as keyof typeof EAuthenticationErrorCodes]
        : undefined;
      if (named && apiError?.error) {
        setErrorInfo({ type: EErrorAlertType.BANNER_ALERT, code: named, title: "Error", message: apiError.error });
        return;
      }
      const errorhandler = authErrorHandler(apiError?.error_code?.toString() as EAuthenticationErrorCodes, data.email);
      if (errorhandler?.type) setErrorInfo(errorhandler);
    }
  };

  const backToEmail = () => {
    setEmail("");
    setVerificationToken(undefined);
    setAuthStep(EAuthSteps.EMAIL);
  };

  const switchMode = () => {
    setErrorInfo(undefined);
    setAuthMode(authMode === EAuthModes.SIGN_IN ? EAuthModes.SIGN_UP : EAuthModes.SIGN_IN);
    backToEmail();
  };

  // generating the unique code
  const generateEmailUniqueCode = async (address: string): Promise<{ code: string } | undefined> => {
    const payload = { email: address };
    return await authService
      .generateUniqueCode(payload)
      .then(() => ({ code: "" }))
      .catch((error) => {
        const errorhandler = authErrorHandler(error?.error_code.toString());
        if (errorhandler?.type) setErrorInfo(errorhandler);
        throw error;
      });
  };

  return (
    <div className="mt-10 flex w-full flex-grow flex-col items-center justify-center py-6">
      <div className="relative flex w-full max-w-[22.5rem] flex-col gap-6">
        {errorInfo && errorInfo?.type === EErrorAlertType.BANNER_ALERT && (
          <AuthBanner bannerData={errorInfo} handleBannerData={(value) => setErrorInfo(value)} />
        )}
        <AuthHeader authMode={authMode} />
        {isOAuthEnabled && <OAuthOptions options={oAuthOptions} compact={authStep === EAuthSteps.PASSWORD} />}

        {authStep === EAuthSteps.EMAIL && <AuthEmailForm defaultEmail={email} onSubmit={handleEmailVerification} />}
        {authStep === EAuthSteps.UNIQUE_CODE && (
          <AuthUniqueCodeForm
            mode={authMode}
            email={email}
            nextPath={nextPath}
            handleEmailClear={backToEmail}
            generateEmailUniqueCode={generateEmailUniqueCode}
          />
        )}
        {authStep === EAuthSteps.VERIFY_EMAIL && (
          <AuthVerifyEmailForm
            email={email}
            notice={signUpNotice}
            resendAfter={resendAfter}
            handleEmailClear={backToEmail}
            onVerified={(token) => {
              setVerificationToken(token);
              setAuthStep(EAuthSteps.PASSWORD);
            }}
          />
        )}
        {authStep === EAuthSteps.PASSWORD && (
          <AuthPasswordForm
            mode={authMode}
            verificationToken={verificationToken}
            isPasswordAutoset={isPasswordAutoset}
            isSMTPConfigured={isSMTPConfigured}
            email={email}
            nextPath={nextPath}
            handleEmailClear={backToEmail}
            handleAuthStep={(step: EAuthSteps) => {
              if (step === EAuthSteps.UNIQUE_CODE) generateEmailUniqueCode(email);
              setAuthStep(step);
            }}
          />
        )}
        {authStep === EAuthSteps.EMAIL && (
          <p className="text-center text-13 text-secondary">
            {authMode === EAuthModes.SIGN_IN ? "New here?" : "Already have an account?"}{" "}
            <button type="button" className="font-medium text-accent-primary hover:underline" onClick={switchMode}>
              {authMode === EAuthModes.SIGN_IN ? "Create an account" : "Sign in"}
            </button>
          </p>
        )}
        <TermsAndConditions isSignUp={authMode === EAuthModes.SIGN_UP} />
      </div>
    </div>
  );
});
