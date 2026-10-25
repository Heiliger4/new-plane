export enum EAuthModes {
  SIGN_IN = "SIGN_IN",
  SIGN_UP = "SIGN_UP",
}

export enum EAuthSteps {
  EMAIL = "EMAIL",
  // signing up: confirming the address with an emailed code
  VERIFY_EMAIL = "VERIFY_EMAIL",
  PASSWORD = "PASSWORD",
  UNIQUE_CODE = "UNIQUE_CODE",
}

export interface ICsrfTokenData {
  csrf_token: string;
}

// email check types starts
export interface IEmailCheckData {
  email: string;
}

export interface IEmailCheckResponse {
  // how this instance signs people in; the same for every address (it never tells whether an account exists)
  status: "MAGIC_CODE" | "CREDENTIAL";
}
// email check types ends
