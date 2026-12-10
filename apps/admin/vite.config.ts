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

const basePath = joinUrlPath(process.env.VITE_ADMIN_BASE_PATH ?? "", "/") ?? "/";

// The admin app used to live at /god-mode: old links and bookmarks, and the bare server address, are sent to its
// address now, as the proxy does in production (infrastructure/docker/proxy). Vite answers any address outside its base path with a 404 before
// plugin middleware runs, so the old address is first rewritten (on the HTTP server, ahead of Vite) to a marker
// inside the base path, which the middleware below answers with the redirect.
const OLD_ADDRESS = /^\/god-mode(\/|$|\?)/;
// the base path without its trailing slash (e.g. /super-admin): Vite would answer with a "did you mean" page
const isBasePathWithoutSlash = (url: string) => basePath !== "/" && url.split("?")[0] === basePath.slice(0, -1);
const BARE_ADDRESS = /^\/(\?|$)/;
const REDIRECT_MARKER = "__old-admin-address";

const oldAddressRedirect: Plugin = {
  name: "old-admin-address",
  configureServer(server) {
    if (basePath === "/god-mode/") return;
    server.httpServer?.prependListener("request", (request: IncomingMessage) => {
      const url = request.url ?? "";
      if (isBasePathWithoutSlash(url)) {
        const query = url.slice(basePath.length - 1);
        request.url = `${basePath}${REDIRECT_MARKER}?to=${encodeURIComponent(basePath + query)}`;
      } else if (OLD_ADDRESS.test(url) || BARE_ADDRESS.test(url)) {
        const target = url.replace(/^\/(god-mode\/?)?/, basePath);
        request.url = `${basePath}${REDIRECT_MARKER}?to=${encodeURIComponent(target)}`;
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
  plugins: [oldAddressRedirect, reactRouter()],
  resolve: {
    // the "@/..." paths from tsconfig.json, which Vite now reads itself
    tsconfigPaths: true,
    alias: {
      // Next.js compatibility shims used within admin
      "next/link": path.resolve(__dirname, "app/compat/next/link.tsx"),
      "next/navigation": path.resolve(__dirname, "app/compat/next/navigation.ts"),
    },
    dedupe: ["react", "react-dom"],
  },
  server: {
    // this PC only: a development server runs code sent to it, so it never listens on a network
    host: "127.0.0.1",
    port: 13001,
    strictPort: true,
    allowedHosts: ["tracker.eaglelionsystems.com"],
    // compile the app shell before the first request
    warmup: {
      clientFiles: ["./app/root.tsx", "./app/entry.client.tsx"],
    },
  },
  // Find every dependency at startup, from all routes. Otherwise the dev server re-bundles dependencies the first
  // time a route needs a new one, which invalidates the open page: it goes blank or reloads ("Outdated Optimize Dep"),
  // e.g. right after signing in or opening the assistant.
  optimizeDeps: {
    entries: ["app/**/*.{ts,tsx}", "core/**/*.{ts,tsx}"],
    holdUntilCrawlEnd: true,
  },
  // No SSR-specific overrides needed; alias resolves to ESM build
}));
