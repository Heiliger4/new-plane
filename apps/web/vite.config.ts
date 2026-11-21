import path from "node:path";
import * as dotenv from "dotenv";
import { reactRouter } from "@react-router/dev/vite";
import { defineConfig } from "vite";
import type { Plugin } from "vite";

dotenv.config({ path: path.resolve(__dirname, ".env") });

// Expose only vars starting with VITE_
const viteEnv = Object.keys(process.env)
  .filter((k) => k.startsWith("VITE_"))
  .reduce<Record<string, string>>((a, k) => {
    a[k] = process.env[k] ?? "";
    return a;
  }, {});

/**
 * Turn away an address with a broken "%" (e.g. "/%c0", which bots probing a public server send) with a plain 400
 * before the app sees it. Otherwise the dev server fails to decode it ("URI malformed") and, as it does with every
 * error, shows that over the page in every open tab, the deployed site's included.
 */
const rejectMalformedUrls = (): Plugin => ({
  name: "eaglelion:reject-malformed-urls",
  configureServer(server) {
    server.middlewares.use((req, res, next) => {
      try {
        decodeURI(req.url ?? "");
      } catch {
        res.statusCode = 400;
        res.end("Bad request");
        return;
      }
      next();
    });
  },
});

export default defineConfig(() => ({
  define: {
    "process.env": JSON.stringify(viteEnv),
  },
  build: {
    assetsInlineLimit: 0,
  },
  plugins: [rejectMalformedUrls(), reactRouter()],
  resolve: {
    // the "@/..." paths from tsconfig.json, which Vite now reads itself
    tsconfigPaths: true,
    alias: {
      // Next.js compatibility shims used within web
      "next/link": path.resolve(__dirname, "app/compat/next/link.tsx"),
      "next/navigation": path.resolve(__dirname, "app/compat/next/navigation.ts"),
      "next/script": path.resolve(__dirname, "app/compat/next/script.tsx"),
    },
    dedupe: ["react", "react-dom", "@headlessui/react"],
  },
  server: {
    host: "127.0.0.1",
    // compile the app shell before the first request, so the first page loads quickly
    warmup: { clientFiles: ["./app/root.tsx", "./app/entry.client.tsx"] },
  },
  // Find every dependency at startup, from all routes. Otherwise the dev server re-bundles dependencies the first
  // time a route needs a new one, which invalidates the open page: it goes blank or reloads ("Outdated Optimize Dep"),
  // e.g. right after signing in or opening the assistant.
  optimizeDeps: {
    entries: ["app/**/*.{ts,tsx}", "core/**/*.{ts,tsx}", "helpers/**/*.{ts,tsx}"],
    holdUntilCrawlEnd: true,
  },
  // No SSR-specific overrides needed; alias resolves to ESM build
}));
