// components
import { ForcePasswordChangeForm } from "@/components/account/auth-forms/force-password-change";
import { AuthHeaderBase } from "@/components/auth-screens/header";
// helpers
import { EPageTypes } from "@/helpers/authentication.helper";
// layouts
import DefaultLayout from "@/layouts/default-layout";
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";

function ForcePasswordChangePage() {
  return (
    <DefaultLayout>
      <AuthenticationWrapper pageType={EPageTypes.FORCE_PASSWORD_CHANGE}>
        <div className="relative z-10 flex h-screen w-screen flex-col items-center overflow-hidden overflow-y-auto px-8 pt-6 pb-10">
          <AuthHeaderBase pageTitle="Change password" />
          <ForcePasswordChangeForm />
        </div>
      </AuthenticationWrapper>
    </DefaultLayout>
  );
}

export default ForcePasswordChangePage;
