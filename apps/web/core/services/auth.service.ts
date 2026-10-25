// types
import { API_BASE_URL } from "@plane/constants";
import type {
  ICsrfTokenData,
  IEmailCheckData,
  IEmailCheckResponse,
  IForcedPasswordChangePayload,
  IForcedPasswordChangeResponse,
} from "@plane/types";
// helpers
// services
import { APIService } from "@/services/api.service";

export class AuthService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async requestCSRFToken(): Promise<ICsrfTokenData> {
    return this.get("/auth/get-csrf-token/")
      .then((response) => response.data)
      .catch((error) => {
        throw error;
      });
  }

  emailCheck = async (data: IEmailCheckData): Promise<IEmailCheckResponse> =>
    this.post("/auth/email-check/", data, { headers: {} })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });

  /** Signing up, step 1: email the address a code (the answer is the same for every address) */
  async sendSignUpCode(data: { email: string }): Promise<{ message: string; resend_after: number }> {
    return this.post(`/auth/sign-up/send-code/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Step 2: a correct code is exchanged for a token that the sign-up form sends with the password */
  async verifySignUpCode(data: { email: string; code: string }): Promise<{ token: string }> {
    return this.post(`/auth/sign-up/verify-code/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Password reset, step 1: email a 6-digit code (the answer is the same whether or not the account exists) */
  async requestPasswordResetCode(data: { email: string }): Promise<{ message: string; resend_after: number }> {
    return this.post(`/auth/forgot-password/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Step 2: a correct code is used up and exchanged for a short-lived reset token */
  async verifyPasswordResetCode(data: { email: string; code: string }): Promise<{ token: string }> {
    return this.post(`/auth/forgot-password/verify/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Step 3: set the new password with the reset token; every session of the account is signed out */
  async completePasswordReset(data: {
    email: string;
    token: string;
    password: string;
    confirm_password: string;
  }): Promise<{ message: string }> {
    return this.post(`/auth/forgot-password/complete/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async completeForcedPasswordChange(
    token: string,
    data: IForcedPasswordChangePayload
  ): Promise<IForcedPasswordChangeResponse> {
    return this.post(`/auth/complete-forced-password-change/`, data, {
      headers: {
        "X-CSRFTOKEN": token,
      },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async setPassword(token: string, data: { password: string }): Promise<any> {
    return this.post(`/auth/set-password/`, data, {
      headers: {
        "X-CSRFTOKEN": token,
      },
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async generateUniqueCode(data: { email: string }): Promise<any> {
    return this.post("/auth/magic-generate/", data, { headers: {} })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async signOut(baseUrl: string): Promise<any> {
    await this.requestCSRFToken().then((data) => {
      const csrfToken = data?.csrf_token;

      if (!csrfToken) throw Error("CSRF token not found");

      const form = document.createElement("form");
      const element1 = document.createElement("input");

      form.method = "POST";
      form.action = `${baseUrl}/auth/sign-out/`;

      element1.value = csrfToken;
      element1.name = "csrfmiddlewaretoken";
      element1.type = "hidden";
      form.appendChild(element1);

      document.body.appendChild(form);

      form.submit();
      return undefined;
    });
  }
}
