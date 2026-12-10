#!/usr/bin/env node
// Serves a built single-page app (e.g. apps/web/build/client) the way the production nginx image does, for
// `run.sh --prod`: files as they are, every other address answered with index.html (the app routes it itself),
// compressed when the browser accepts it, and hashed files in assets/ cached for a year (their names change on every
// build), while index.html and the service worker are always checked again so a new build shows at once.
//
//   node docs/scripts/lib/serve-static.mjs <folder> <port> [host] [base path]
//
// The base path (e.g. /super-admin/) is the address the app was built for: requests under it are served from the
// folder, the bare path without its slash is redirected to it, and anything else is a 404.
//
// No dependencies: Node's own http and zlib.
import { createReadStream, promises as fs } from "node:fs";
import http from "node:http";
import path from "node:path";
import zlib from "node:zlib";

const [root = ".", portArg = "3000", host = "127.0.0.1", baseArg = "/"] = process.argv.slice(2);
const ROOT = path.resolve(root);
const PORT = Number(portArg);
// "/", or "/name/" with both slashes
const BASE = `/${baseArg.replace(/^\/+|\/+$/g, "")}/`.replace(/^\/\/$/, "/");

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".webmanifest": "application/manifest+json",
  ".map": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
  ".otf": "font/otf",
  ".txt": "text/plain; charset=utf-8",
  ".wasm": "application/wasm",
  ".mp3": "audio/mpeg",
  ".mp4": "video/mp4",
  ".pdf": "application/pdf",
};
// worth compressing (images and fonts are compressed already)
const COMPRESSIBLE = new Set([
  ".html",
  ".js",
  ".mjs",
  ".css",
  ".json",
  ".webmanifest",
  ".map",
  ".svg",
  ".txt",
  ".wasm",
]);
// compressed copies, made once per file and kept (a build doesn't change while it is served)
const compressed = new Map();

const cacheControl = (relative) => {
  if (relative.startsWith("assets/")) return "public, max-age=31536000, immutable";
  if (relative.endsWith(".html") || relative === "sw.js" || relative.startsWith("workbox-")) return "no-cache";
  return "public, max-age=3600";
};

/** The file inside the folder for an address, or null (never anything outside it). */
async function resolveFile(urlPath) {
  let decoded;
  try {
    decoded = decodeURIComponent(urlPath);
  } catch {
    return { status: 400 };
  }
  const full = path.resolve(ROOT, "." + path.posix.normalize("/" + decoded));
  if (full !== ROOT && !full.startsWith(ROOT + path.sep)) return { status: 400 };
  try {
    const stat = await fs.stat(full);
    if (stat.isFile()) return { file: full };
  } catch {
    // not a file: the app's own route, or a missing asset
  }
  return null;
}

async function send(req, res, file) {
  const relative = path.relative(ROOT, file).split(path.sep).join("/");
  const ext = path.extname(file).toLowerCase();
  res.setHeader("Content-Type", TYPES[ext] ?? "application/octet-stream");
  res.setHeader("Cache-Control", cacheControl(relative));
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Vary", "Accept-Encoding");

  const accepts = String(req.headers["accept-encoding"] ?? "");
  const encoding = !COMPRESSIBLE.has(ext)
    ? null
    : /\bbr\b/.test(accepts)
      ? "br"
      : /\bgzip\b/.test(accepts)
        ? "gzip"
        : null;
  if (encoding) {
    const key = `${encoding}:${file}`;
    let body = compressed.get(key);
    if (!body) {
      const raw = await fs.readFile(file);
      body =
        encoding === "br"
          ? zlib.brotliCompressSync(raw, { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 5 } })
          : zlib.gzipSync(raw, { level: 6 });
      compressed.set(key, body);
    }
    res.setHeader("Content-Encoding", encoding);
    res.setHeader("Content-Length", body.length);
    res.end(req.method === "HEAD" ? undefined : body);
    return;
  }
  const { size } = await fs.stat(file);
  res.setHeader("Content-Length", size);
  if (req.method === "HEAD") return res.end();
  createReadStream(file).pipe(res);
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.method !== "GET" && req.method !== "HEAD") {
      res.writeHead(405, { Allow: "GET, HEAD" });
      return res.end();
    }
    const requested = new URL(req.url ?? "/", "http://localhost").pathname;
    if (BASE !== "/" && requested === BASE.slice(0, -1)) {
      res.writeHead(301, { Location: BASE });
      return res.end();
    }
    if (!requested.startsWith(BASE)) {
      res.writeHead(404);
      return res.end("Not found");
    }
    const urlPath = "/" + requested.slice(BASE.length);
    const found = await resolveFile(urlPath);
    if (found?.status) {
      res.writeHead(found.status);
      return res.end("Bad request");
    }
    if (found?.file) return await send(req, res, found.file);
    // a missing built file stays a 404 (so a stale page sees it); anything else is the app's own route
    if (urlPath.startsWith("/assets/") || path.extname(urlPath).toLowerCase() in TYPES) {
      res.writeHead(404);
      return res.end("Not found");
    }
    return await send(req, res, path.join(ROOT, "index.html"));
  } catch (error) {
    console.error(error);
    if (!res.headersSent) res.writeHead(500);
    res.end();
  }
});

server.listen(PORT, host, () => console.log(`Serving ${ROOT} on http://${host}:${PORT}`));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => server.close(() => process.exit(0)));
