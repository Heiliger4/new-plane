import React from "react";
import { AuthRoot } from "@/components/account/auth-forms/auth-root";
import { EaglelionAuthShell } from "@/components/branding/auth-shell";
import type { EAuthModes } from "@/helpers/authentication.helper";
import { AuthFooter } from "./footer";
import { AuthHeader } from "./header";

type AuthBaseProps = {
  authType: EAuthModes;
};

export function AuthBase({ authType }: AuthBaseProps) {
  return (
    <EaglelionAuthShell>
      <AuthHeader type={authType} />
      <AuthRoot authMode={authType} />
      <AuthFooter />
    </EaglelionAuthShell>
  );
}
