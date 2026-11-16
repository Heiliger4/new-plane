import React, { useState } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import { EAuthModes, EAuthSteps } from "@plane/constants";
import type { IEmailCheckData } from "@plane/types";
// helpers
import type { TAuthErrorInfo } from "@/helpers/authentication.helper";
import { authErrorHandler, EAuthenticationErrorCodes, EErrorAlertType } from "@/helpers/authentication.helper";
// hooks
import { useInstance } from "@/hooks/store/use-instance";
import { useAppRouter } from "@/hooks/use-app-router";
// services
import { AuthService } from "@/services/auth.service";
// local components
import { AuthEmailForm } from "./email";
import { AuthPasswordForm } from "./password";
import { AuthUniqueCodeForm } from "./unique-code";
import { AuthVerifyEmailForm } from "./verify-email";

type TAuthFormRoot = {
  authStep: EAuthSteps;
  authMode: EAuthModes;
  email: string;
  setEmail: (email: string) => void;
  setAuthMode: (authMode: EAuthModes) => void;
  setAuthStep: (authStep: EAuthSteps) => void;
  setErrorInfo: (errorInfo: TAuthErrorInfo | undefined) => void;
  currentAuthMode: EAuthModes;
  // signing up from a workspace invitation (its link proves the address)
  invitation?: { id: string; token: string };
};

const authService = new AuthService();

export const AuthFormRoot = observer(function AuthFormRoot(props: TAuthFormRoot) {
  const { authStep, authMode, email, setEmail, setAuthMode, setAuthStep, setErrorInfo, currentAuthMode, invitation } =
    props;
  // router
  const router = useAppRouter();
  // query params
  const searchParams = useSearchParams();
  const nextPath = searchParams.get("next_path");
  // states
  // signing up: what the server said when the code was sent, and the token a correct code was exchanged for
  const [signUpNotice, setSignUpNotice] = useState<string | undefined>(undefined);
  const [resendAfter, setResendAfter] = useState(60);
  const [verificationToken, setVerificationToken] = useState<string | undefined>(undefined);
  // hooks
  const { config } = useInstance();

  const isSMTPConfigured = config?.is_smtp_configured || false;

  // submit handler- email step. The answers never tell whether the address has an account: signing in asks for the
  // password (or a code), signing up first confirms the address with an emailed code.
  const handleEmailVerification = async (data: IEmailCheckData) => {
    setEmail(data.email);
    setErrorInfo(undefined);
    setVerificationToken(undefined);
    try {
      const response = await authService.emailCheck(data);
      if (response.status === "MAGIC_CODE") {
        setAuthStep(EAuthSteps.UNIQUE_CODE);
        await generateEmailUniqueCode(data.email);
        return;
      }
      if (authMode === EAuthModes.SIGN_UP) {
        const sent = await authService.sendSignUpCode({ email: data.email });
        setSignUpNotice(sent.message);
        setResendAfter(sent.resend_after ?? 60);
        setAuthStep(EAuthSteps.VERIFY_EMAIL);
        return;
      }
      setAuthStep(EAuthSteps.PASSWORD);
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

  const handleEmailClear = () => {
    setAuthMode(currentAuthMode);
    setErrorInfo(undefined);
    setEmail("");
    setAuthStep(EAuthSteps.EMAIL);
    router.push(currentAuthMode === EAuthModes.SIGN_IN ? `/` : "/sign-up");
  };

  // generating the unique code
  const generateEmailUniqueCode = async (address: string): Promise<{ code: string } | undefined> => {
    if (!isSMTPConfigured) return;
    const payload = { email: address };
    return await authService
      .generateUniqueCode(payload)
      .then(() => ({ code: "" }))
      .catch((error) => {
        const errorhandler = authErrorHandler(error?.error_code?.toString());
        if (errorhandler?.type) setErrorInfo(errorhandler);
        throw error;
      });
  };

  if (authStep === EAuthSteps.EMAIL) {
    return <AuthEmailForm defaultEmail={email} onSubmit={handleEmailVerification} />;
  }
  if (authStep === EAuthSteps.VERIFY_EMAIL) {
    return (
      <AuthVerifyEmailForm
        email={email}
        notice={signUpNotice}
        resendAfter={resendAfter}
        handleEmailClear={handleEmailClear}
        onVerified={(token) => {
          setVerificationToken(token);
          setAuthStep(EAuthSteps.PASSWORD);
        }}
      />
    );
  }
  if (authStep === EAuthSteps.UNIQUE_CODE) {
    return (
      <AuthUniqueCodeForm
        mode={authMode}
        email={email}
        isExistingEmail={authMode === EAuthModes.SIGN_IN}
        handleEmailClear={handleEmailClear}
        generateEmailUniqueCode={generateEmailUniqueCode}
        nextPath={nextPath || undefined}
      />
    );
  }
  if (authStep === EAuthSteps.PASSWORD) {
    return (
      <AuthPasswordForm
        mode={authMode}
        invitation={invitation}
        verificationToken={verificationToken}
        isSMTPConfigured={isSMTPConfigured}
        email={email}
        handleEmailClear={handleEmailClear}
        handleAuthStep={(step: EAuthSteps) => {
          if (step === EAuthSteps.UNIQUE_CODE) generateEmailUniqueCode(email);
          setAuthStep(step);
        }}
        handleError={setErrorInfo}
        nextPath={nextPath || undefined}
      />
    );
  }

  return <></>;
});
