/* eslint-disable @typescript-eslint/no-explicit-any */
import type { AxiosInstance, AxiosRequestConfig } from "axios";
import { create } from "axios";

export abstract class APIService {
  protected baseURL: string;
  private axiosInstance: AxiosInstance;

  constructor(baseURL: string) {
    this.baseURL = baseURL;
    this.axiosInstance = create({
      baseURL,
      withCredentials: true,
    });

    this.setupInterceptors();
  }

  private setupInterceptors() {
    this.axiosInstance.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response && error.response.status === 401) {
          const currentPath = window.location.pathname;
          window.location.replace(`/${currentPath ? `?next_path=${currentPath}` : ``}`);
        }
        // The account is locked until the user picks a new password
        if (
          error.response?.status === 403 &&
          error.response?.data?.code === "FORCED_PASSWORD_CHANGE_REQUIRED" &&
          window.location.pathname !== "/force-password-change"
        ) {
          window.location.replace("/force-password-change");
        }
        // Strict two-factor authentication: the session must be confirmed with the authenticator app first
        if (
          error.response?.status === 403 &&
          error.response?.data?.code === "TWO_FACTOR_REQUIRED" &&
          window.location.pathname !== "/two-factor"
        ) {
          const next = window.location.pathname + window.location.search;
          window.location.replace(`/two-factor${next && next !== "/" ? `?next_path=${encodeURIComponent(next)}` : ""}`);
        }
        return Promise.reject(error);
      }
    );
  }

  get(url: string, params = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.get(url, {
      ...params,
      ...config,
    });
  }

  post(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.post(url, data, config);
  }

  put(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.put(url, data, config);
  }

  patch(url: string, data = {}, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.patch(url, data, config);
  }

  delete(url: string, data?: any, config: AxiosRequestConfig = {}) {
    return this.axiosInstance.delete(url, { data, ...config });
  }

  request(config = {}) {
    return this.axiosInstance(config);
  }
}
