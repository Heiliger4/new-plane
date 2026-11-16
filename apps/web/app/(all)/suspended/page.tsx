// components
import { SuspendedAccount } from "@/components/account/suspended-account";
// layouts
import DefaultLayout from "@/layouts/default-layout";
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";

function SuspendedPage() {
  return (
    <DefaultLayout>
      <AuthenticationWrapper>
        <SuspendedAccount />
      </AuthenticationWrapper>
    </DefaultLayout>
  );
}

export default SuspendedPage;
