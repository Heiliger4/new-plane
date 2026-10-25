import { createContext, useContext } from "react";

/**
 * Content-Security-Policy for the server-rendered pages. Every response gets a fresh random nonce and only scripts
 * carrying it (React Router's and next-themes' inline scripts) or loaded from this origin can run.
 */

// empty in the browser: the nonce is only needed while rendering on the server
export const NonceContext = createContext<string>("");

export const useNonce = () => useContext(NonceContext);

const origin = (url: string | undefined) => {
  try {
    return url ? new URL(url).origin : "";
  } catch {
    return "";
  }
};

export function contentSecurityPolicy(nonce: string): string {
  // the API and the live server may be on other origins, even plain http in local setups
  const apiOrigin = origin(import.meta.env.VITE_API_BASE_URL);
  const liveOrigin = origin(import.meta.env.VITE_LIVE_BASE_URL);
  const connectExtra = [apiOrigin, liveOrigin, liveOrigin.replace(/^http/, "ws")].filter(Boolean).join(" ");
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}'`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    `connect-src 'self' https: wss:${connectExtra ? ` ${connectExtra}` : ""}`,
    "media-src 'self' blob: https:",
    "frame-src 'self' https:",
    "worker-src 'self' blob:",
    "manifest-src 'self'",
    `form-action 'self'${apiOrigin ? ` ${apiOrigin}` : ""}`,
    "frame-ancestors 'none'",
    "object-src 'none'",
    "base-uri 'self'",
  ].join("; ");
}
