import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TTwoFactorStatus = {
  required: boolean;
  /** the workspaces that make two-factor sign-in mandatory for this person */
  required_by: string[];
  enrolled: boolean;
  verified: boolean;
  email: string;
  display_name: string;
  recovery_codes_left: number;
};

export type TTwoFactorSetup = { secret: string; otpauth_url: string; issuer: string };

/** Two-factor authentication with an authenticator app (Google Authenticator and the like). */
export class TwoFactorService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  status(): Promise<TTwoFactorStatus> {
    return this.unwrap(this.get("/api/users/me/two-factor/"));
  }

  setup(): Promise<TTwoFactorSetup> {
    return this.unwrap(this.post("/api/users/me/two-factor/setup/"));
  }

  verify(code: string): Promise<{ verified: boolean; recovery_codes: string[] | null }> {
    return this.unwrap(this.post("/api/users/me/two-factor/verify/", { code }));
  }

  regenerateRecoveryCodes(): Promise<{ recovery_codes: string[] }> {
    return this.unwrap(this.post("/api/users/me/two-factor/recovery-codes/"));
  }

  resetMember(workspaceSlug: string, memberId: string): Promise<void> {
    return this.unwrap(this.delete(`/api/workspaces/${workspaceSlug}/members/${memberId}/two-factor/`));
  }
}

export const twoFactorService = new TwoFactorService();
