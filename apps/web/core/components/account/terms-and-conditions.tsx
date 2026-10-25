import { EAuthModes } from "@plane/constants";

interface TermsAndConditionsProps {
  authType?: EAuthModes;
}

// No outside terms are shown on the Eaglelion sign-in.
export function TermsAndConditions(_props: TermsAndConditionsProps) {
  return null;
}
