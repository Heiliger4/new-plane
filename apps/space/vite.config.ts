import type { IncomingMessage, ServerResponse } from "node:http";
import path from "node:path";
import * as dotenv from "dotenv";
import { reactRouter } from "@react-router/dev/vite";
import { defineConfig, type Plugin } from "vite";
import { joinUrlPath } from "@plane/utils";

dotenv.config({ path: path.resolve(__dirname, ".env") });

// Expose only vars starting with VITE_
const viteEnv = Object.keys(process.env)
  .filter((k) => k.startsWith("VITE_"))
  .reduce<Record<string, string>>((a, k) => {
    a[k] = process.env[k] ?? "";
    return a;
  }, {});

const basePath = joinUrlPath(process.env.VITE_SPACE_BASE_PATH ?? "", "/") ?? "/";

// The base path without its trailing slash (/spaces) and the bare server address are sent to the base path, as the
// proxy does in production (infrastructure/docker/proxy): Vite would answer them with a "did you mean /spaces/" page.
// Vite answers addresses outside its base path before plugin middleware runs, so they are first rewritten (on the HTTP
// server, ahead of Vite) to a marker inside the base path, which the middleware below answers with the redirect.
// The same as apps/admin/vite.config.ts.
const isBasePathWithoutSlash = (url: string) => basePath !== "/" && url.split("?")[0] === basePath.slice(0, -1);
const BARE_ADDRESS = /^\/(\?|$)/;
const REDIRECT_MARKER = "__base-address";

const baseAddressRedirect: Plugin = {
  name: "base-address-redirect",
  configureServer(server) {
    if (basePath === "/") return;
    server.httpServer?.prependListener("request", (request: IncomingMessage) => {
      const url = request.url ?? "";
      if (isBasePathWithoutSlash(url)) {
        const query = url.slice(basePath.length - 1);
        request.url = `${basePath}${REDIRECT_MARKER}?to=${encodeURIComponent(basePath + query)}`;
      } else if (BARE_ADDRESS.test(url)) {
        request.url = `${basePath}${REDIRECT_MARKER}?to=${encodeURIComponent(basePath + url.slice(1))}`;
      }
    });
    server.middlewares.use((request: IncomingMessage, response: ServerResponse, next: () => void) => {
      const url = new URL(request.url ?? "/", "http://localhost");
      // Vite strips the base path before middleware sees the address; accept it either way
      if (url.pathname.replace(basePath, "/") !== `/${REDIRECT_MARKER}`) return next();
      const target = url.searchParams.get("to") ?? basePath;
      response.statusCode = 301;
      // only ever an address inside this app
      response.setHeader("Location", target.startsWith(basePath) ? target : basePath);
      response.end();
    });
  },
};

export default defineConfig(() => ({
  base: basePath,
  define: {
    "process.env": JSON.stringify(viteEnv),
  },
  build: {
    assetsInlineLimit: 0,
  },
  plugins: [baseAddressRedirect, reactRouter()],
  resolve: {
    // the "@/..." paths from tsconfig.json, which Vite now reads itself
    tsconfigPaths: true,
    alias: {
      // Next.js compatibility shims used within space
      "next/navigation": path.resolve(__dirname, "app/compat/next/navigation.ts"),
    },
    dedupe: ["react", "react-dom"],
  },
  server: {
    host: "127.0.0.1",
    // compile the app shell before the first request, so the first page loads quickly
    warmup: { clientFiles: ["./app/root.tsx", "./app/entry.client.tsx"] },
  },
  // Find every dependency at startup, from all routes. Otherwise the dev server re-bundles dependencies the first
  // time a page needs a new one and reloads the open page (a long spinner on the first visit of a published board).
  optimizeDeps: {
    entries: ["app/**/*.{ts,tsx}", "components/**/*.{ts,tsx}", "store/**/*.{ts,tsx}", "hooks/**/*.{ts,tsx}"],
    holdUntilCrawlEnd: true,
  },
}));
