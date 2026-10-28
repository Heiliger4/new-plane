// Turns the Markdown guides in this folder into PDFs (guide.pdf, vps-migration.pdf, ci-cd-kubernetes-plan.pdf).
//   node docs/documentation/ci-cd/build-pdf.mjs
// Uses markdown-it from the repository's node_modules and a headless Chrome/Chromium to print.
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = join(here, "..", "..", "..");
const pnpmDir = join(repo, "node_modules", ".pnpm");
const mdItDir = readdirSync(pnpmDir)
  .filter((d) => d.startsWith("markdown-it@"))
  .toSorted()
  .pop();
const require = createRequire(join(pnpmDir, mdItDir, "node_modules", "markdown-it", "package.json"));
const MarkdownIt = require("markdown-it");
const md = new MarkdownIt({ html: false, linkify: true, typographer: false });

const chrome = ["google-chrome", "chromium", "chromium-browser"].find((bin) => {
  try {
    execFileSync("which", [bin], { stdio: "ignore" });
    return true;
  } catch {
    return false;
  }
});
if (!chrome) throw new Error("needs google-chrome or chromium to print the PDFs");

const css = `
  @page { size: A4; margin: 16mm 14mm; }
  body { font: 10.5pt/1.5 "Inter", "Segoe UI", system-ui, sans-serif; color: #1d2433; }
  h1 { font-size: 20pt; color: #0b3b6f; border-bottom: 2px solid #0b3b6f; padding-bottom: 4px; }
  h2 { font-size: 14pt; color: #0b3b6f; margin-top: 22px; page-break-after: avoid; }
  h3 { font-size: 11.5pt; margin-top: 16px; page-break-after: avoid; }
  table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9pt; page-break-inside: auto; }
  th, td { border: 1px solid #cdd5e0; padding: 4px 6px; text-align: left; vertical-align: top; }
  th { background: #eef2f7; }
  tr { page-break-inside: avoid; }
  code { font: 8.8pt "JetBrains Mono", "DejaVu Sans Mono", monospace; background: #f3f5f8; padding: 0 3px; border-radius: 3px; }
  pre { background: #f3f5f8; border: 1px solid #dde3ea; border-radius: 4px; padding: 8px 10px; white-space: pre-wrap; font-size: 7.6pt;
        word-break: break-word; page-break-inside: avoid; }
  pre code { background: none; padding: 0; font-size: 7.6pt; }
  hr { border: 0; border-top: 1px solid #dde3ea; margin: 18px 0; }
  blockquote { border-left: 3px solid #0b3b6f; margin: 8px 0; padding: 2px 10px; color: #3a4558; }
`;

for (const name of ["guide", "vps-migration", "ci-cd-kubernetes-plan"]) {
  const src = join(here, `${name}.md`);
  if (!existsSync(src)) continue;
  const body = md.render(readFileSync(src, "utf8"));
  const html = join(here, `.${name}.html`);
  writeFileSync(
    html,
    `<!doctype html><html><head><meta charset="utf-8"><title>${name}</title><style>${css}</style></head><body>${body}</body></html>`
  );
  execFileSync(
    chrome,
    [
      "--headless",
      "--disable-gpu",
      "--no-pdf-header-footer",
      `--print-to-pdf=${join(here, `${name}.pdf`)}`,
      `file://${html}`,
    ],
    { stdio: "ignore" }
  );
  execFileSync("rm", ["-f", html]);
  console.log(`wrote docs/documentation/ci-cd/${name}.pdf`);
}
