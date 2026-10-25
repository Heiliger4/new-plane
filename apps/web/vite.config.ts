import path from "node:path";
import * as dotenv from "dotenv";
import { reactRouter } from "@react-router/dev/vite";
import { defineConfig } from "vite";

dotenv.config({ path: path.resolve(__dirname, ".env") });

// Expose only vars starting with VITE_
const viteEnv = Object.keys(process.env)
  .filter((k) => k.startsWith("VITE_"))
  .reduce<Record<string, string>>((a, k) => {
    a[k] = process.env[k] ?? "";
    return a;
  }, {});

export default defineConfig(() => ({
  define: {
    "process.env": JSON.stringify(viteEnv),
  },
  build: {
    assetsInlineLimit: 0,
  },
  plugins: [reactRouter()],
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
