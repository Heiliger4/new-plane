#!/usr/bin/env node
/**
 * Smoke test: opens every main page of the web app in headless Chrome, signed in, and reports pages that stay blank,
 * crash, log errors or get failing API answers.
 *
 *   SESSION=<session-id cookie> WORKSPACE=<slug> PROJECT=<project id> node docs/scripts/qa/smoke-routes.mjs
 *
 * TRACE=<path> [TRACE_STEPS=<json>] [SCREENSHOT=<file.png>]: instead, list the screens shown while that page loads (spots pages flashing by).
 * Optional: BASE (default http://localhost:3000), WAIT_MS per page (default 7000), LATENCY_MS (simulated network delay), CHROME (browser binary).
 * Exit code 1 when a page fails. Uses only Node 22 built-ins and Chrome's DevTools protocol.
 */
/* oxlint-disable no-await-in-loop -- pages are visited one after another, on purpose */
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BASE = process.env.BASE ?? "http://localhost:3000";
const SESSION = process.env.SESSION;
const WS = process.env.WORKSPACE;
const PROJECT = process.env.PROJECT;
const WAIT_MS = Number(process.env.WAIT_MS ?? 7000);
const CHROME = process.env.CHROME ?? "google-chrome";
if (!SESSION || !WS) {
  console.error("Set SESSION (a session-id cookie value) and WORKSPACE (a workspace slug).");
  process.exit(2);
}

const only = process.env.ONLY;
const allRoutes = [
  `/${WS}/`,
  `/${WS}/projects/`,
  `/${WS}/assistant/`,
  `/${WS}/analytics/`,
  `/${WS}/drafts/`,
  `/${WS}/stickies/`,
  `/${WS}/notifications/`,
  `/${WS}/projects/archives/`,
  `/${WS}/settings/`,
  `/${WS}/settings/members/`,
  `/${WS}/settings/security/`,
  `/${WS}/settings/notifications/`,
  `/${WS}/settings/exports/`,
  `/${WS}/settings/activity-log/`,
  `/settings/profile/general/`,
  `/settings/profile/notifications/`,
  `/settings/profile/teamspaces/`,
  `/settings/profile/leaderboard/`,
  `/settings/profile/security/`,
  ...(PROJECT
    ? [
        `/${WS}/projects/${PROJECT}/issues/`,
        `/${WS}/projects/${PROJECT}/cycles/`,
        `/${WS}/projects/${PROJECT}/modules/`,
        `/${WS}/projects/${PROJECT}/pages/`,
        `/${WS}/projects/${PROJECT}/views/`,
        `/${WS}/projects/${PROJECT}/settings/`,
      ]
    : []),
];
// ONLY=<text>: just the routes containing it
const routes = only ? allRoutes.filter((route) => route.includes(only)) : allRoutes;

const profile = mkdtempSync(join(tmpdir(), "smoke-chrome-"));
const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(
  CHROME,
  [
    "--headless=new",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profile}`,
    "--no-first-run",
    "--window-size=1440,900",
    "about:blank",
  ],
  { stdio: "ignore" }
);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function connect() {
  for (let attempt = 0; attempt < 50; attempt++) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = targets.find((target) => target.type === "page");
      if (page) return new WebSocket(page.webSocketDebuggerUrl);
    } catch {
      // not up yet
    }
    await sleep(200);
  }
  throw new Error("Chrome didn't start");
}

const socket = await connect();
await new Promise((resolve) => socket.addEventListener("open", resolve, { once: true }));
let nextId = 0;
const pending = new Map();
const events = [];
socket.addEventListener("message", (message) => {
  const data = JSON.parse(message.data);
  if (data.id && pending.has(data.id)) {
    pending.get(data.id)(data);
    pending.delete(data.id);
  } else if (data.method) events.push(data);
});
const send = (method, params = {}) =>
  new Promise((resolve) => {
    const id = ++nextId;
    pending.set(id, resolve);
    socket.send(JSON.stringify({ id, method, params }));
  });

await send("Network.enable");
await send("Runtime.enable");
await send("Log.enable");
await send("Page.enable");
// async stacks, so a rejection shows where it started
await send("Debugger.enable");
await send("Debugger.setAsyncCallStackDepth", { maxDepth: 16 });
const { hostname } = new URL(BASE);
// LATENCY_MS: add that delay to every request, as over a tunnel or a slow connection
if (process.env.LATENCY_MS)
  await send("Network.emulateNetworkConditions", {
    offline: false,
    latency: Number(process.env.LATENCY_MS),
    downloadThroughput: -1,
    uploadThroughput: -1,
  });
await send("Network.setCookie", { name: "session-id", value: SESSION, domain: hostname, path: "/" });

// TRACE=<path>: record what is on screen while that page loads (every 150 ms), to spot pages that flash by
if (process.env.TRACE) {
  const evaluate = (expression) =>
    Promise.race([
      send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }),
      sleep(4000).then(() => ({})),
    ]);
  void send("Page.navigate", { url: BASE + process.env.TRACE });
  const started = Date.now();
  const screens = [];
  // TRACE_STEPS='[{"at":4000,"js":"…"}]': run page scripts at those times (e.g. open a menu, click "Sign out")
  const steps = JSON.parse(process.env.TRACE_STEPS ?? "[]");
  while (Date.now() - started < WAIT_MS) {
    while (steps.length && Date.now() - started >= steps[0].at) {
      const step = steps.shift();
      // {"at":…,"latency":400}: slow the network from then on, as over a tunnel
      if (step.latency !== undefined) {
        await send("Network.emulateNetworkConditions", {
          offline: false,
          latency: step.latency,
          downloadThroughput: -1,
          uploadThroughput: -1,
        });
        continue;
      }
      // {"at":…,"type":"text"} types into the focused field like a person; {"at":…,"press":"Backspace"} presses a key
      if (step.type !== undefined) {
        await send("Input.insertText", { text: step.type });
        continue;
      }
      if (step.press !== undefined) {
        for (const type of ["keyDown", "keyUp"])
          await send("Input.dispatchKeyEvent", {
            type,
            key: step.press,
            code: step.press,
            windowsVirtualKeyCode: step.press === "Backspace" ? 8 : 0,
          });
        continue;
      }
      const ran = await evaluate(step.js);
      screens.push({
        at: Date.now() - started,
        key: `step: ${ran.result?.result?.value ?? ran.result?.exceptionDetails?.exception?.description?.split("\n")[0] ?? ran.result?.exceptionDetails?.text}`,
        short: "",
      });
    }
    const result = await evaluate(
      `JSON.stringify({ p: location.pathname, t: document.title, n: document.body ? document.body.innerText.trim().length : 0 })`
    );
    try {
      const value = JSON.parse(result.result.result.value);
      const key = `${value.p} | ${value.t} | ${value.n < 20 ? "blank" : `${value.n} chars`}`;
      const short = key.replace(/\d+ chars/, "content");
      if (!screens.length || screens.at(-1).short !== short) screens.push({ at: Date.now() - started, key, short });
    } catch {
      // between pages
    }
    await sleep(150);
  }
  for (const screen of screens) console.log(`${String(screen.at).padStart(5)} ms  ${screen.key}`);
  for (const event of events.filter((item) => item.method === "Runtime.exceptionThrown"))
    console.log(
      `  exception: ${event.params.exceptionDetails.exception?.description?.split("\n").slice(0, 3).join(" / ")} ${JSON.stringify(event.params.exceptionDetails.exception?.preview?.properties ?? "").slice(0, 400)}`
    );
  for (const event of events.filter(
    (item) => item.method === "Runtime.consoleAPICalled" && item.params.type === "error"
  ))
    console.log(
      `  console: ${String(event.params.args?.map((arg) => arg.value ?? arg.description).join(" ")).slice(0, 400)}`
    );
  // SCREENSHOT=<file.png>: what is on screen at the end
  if (process.env.SCREENSHOT) {
    const shot = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(process.env.SCREENSHOT, Buffer.from(shot.result.data, "base64"));
  }
  socket.close();
  chrome.kill();
  process.exit(0);
}

const failures = [];
for (const route of routes) {
  events.length = 0;
  const started = Date.now();
  await send("Page.navigate", { url: BASE + route });
  await sleep(WAIT_MS);
  const evaluated = await send("Runtime.evaluate", {
    expression: `JSON.stringify({ path: location.pathname, text: document.body.innerText.replace(/\\s+/g, " ").trim() })`,
    returnByValue: true,
  });
  const { path, text } = JSON.parse(evaluated.result?.result?.value ?? '{"path":"","text":""}');
  const exceptions = events
    .filter((event) => event.method === "Runtime.exceptionThrown")
    .map((event) => {
      const details = event.params.exceptionDetails;
      const what =
        details.exception?.description?.split("\n")[0] ??
        JSON.stringify(details.exception?.value ?? details.exception?.preview ?? "");
      const frames = [];
      for (let trace = details.stackTrace; trace; trace = trace.parent) frames.push(...(trace.callFrames ?? []));
      const frame = frames.find((call) => call.url && !call.url.includes("node_modules"));
      const where = frame
        ? ` at ${frame.functionName || "(anonymous)"} ${frame.url.replace(BASE, "")}:${frame.lineNumber + 1}`
        : details.url
          ? ` at ${details.url.replace(BASE, "")}:${details.lineNumber}`
          : "";
      return `${details.text} ${what}${where}`.slice(0, 300);
    });
  const consoleErrors = events
    .filter((event) => event.method === "Runtime.consoleAPICalled" && event.params.type === "error")
    .map((event) => String(event.params.args?.[0]?.value ?? event.params.args?.[0]?.description ?? "").slice(0, 140))
    .filter((line) => !line.startsWith("Warning: ")); // React development warnings
  const apiFailures = events
    .filter(
      (event) =>
        event.method === "Network.responseReceived" &&
        event.params.response.status >= (process.env.SHOW_4XX ? 400 : 500) &&
        event.params.response.url.includes("/api/")
    )
    .map((event) => `${event.params.response.status} ${new URL(event.params.response.url).pathname}`);
  const requestUrls = new Map(
    events
      .filter((event) => event.method === "Network.requestWillBeSent")
      .map((event) => [event.params.requestId, event.params.request.url])
  );
  const networkFailures = events
    .filter(
      (event) => event.method === "Network.loadingFailed" && (process.env.SHOW_CANCELED || !event.params.canceled)
    )
    .map((event) =>
      `${event.params.canceled ? "canceled" : event.params.errorText} ${requestUrls.get(event.params.requestId) ?? ""}`.replace(
        BASE,
        ""
      )
    )
    .filter((line) => line.includes("/api/"));
  const rebundled = events.some(
    (event) => event.method === "Network.responseReceived" && event.params.response.status === 504
  );
  const blank = text.length < 40;
  const problems = [
    ...(blank ? ["blank page"] : []),
    ...(rebundled ? ["dev server re-bundled (504 Outdated Optimize Dep)"] : []),
    ...exceptions.map((line) => `exception: ${line}`),
    ...apiFailures.map((line) => `API ${line}`),
    ...networkFailures.map((line) => `request failed: ${line}`),
    ...consoleErrors.map((line) => `console: ${line}`),
  ];
  const redirected = path !== route ? ` → ${path}` : "";
  console.log(`${problems.length ? "✗" : "✓"} ${route}${redirected}  (${Date.now() - started} ms)`);
  for (const problem of problems) console.log(`    ${problem}`);
  if (blank || rebundled || exceptions.length || apiFailures.length) failures.push(route);
}

socket.close();
chrome.kill();
await new Promise((resolve) => chrome.once("exit", resolve));
try {
  rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
} catch {
  // Chrome's helpers may still hold the temporary profile; it's in the system temp folder
}
console.log(`\n${routes.length - failures.length}/${routes.length} pages OK`);
process.exit(failures.length ? 1 : 0);
