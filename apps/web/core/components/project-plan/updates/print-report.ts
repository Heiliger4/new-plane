import type { TPlanDeliverableStatus, TPlanHealth, TPlanStatusUpdate, TPlanUpdateRow } from "@plane/types";

/**
 * The weekly status update as a print-ready A4 report (its own document, so none of the app around it is printed):
 * header with health, the numbers and their change, what moved, risks, then every deliverable by phase.
 */

const HEALTH: Record<TPlanHealth, { label: string; fg: string; bg: string }> = {
  on_track: { label: "On track", fg: "#1d5c36", bg: "#e3f3e8" },
  at_risk: { label: "At risk", fg: "#7a5200", bg: "#fff4db" },
  off_track: { label: "Off track", fg: "#9a2b12", bg: "#fde7e2" },
};
const STATUS: Record<TPlanDeliverableStatus, { label: string; fg: string; bg: string; bar: string }> = {
  completed: { label: "Completed", fg: "#1d5c36", bg: "#e3f3e8", bar: "#2e7d4f" },
  in_progress: { label: "In progress", fg: "#7a5200", bg: "#fff4db", bar: "#c98a12" },
  not_started: { label: "Not started", fg: "#4a4244", bg: "#edeae8", bar: "#b5acae" },
  pending: { label: "Pending", fg: "#1e3a8a", bg: "#e6eefc", bar: "#3b6fd8" },
};

const esc = (value: unknown) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch] as string
  );

const fmt = (value: string | null | undefined, year = false) => {
  if (!value) return "";
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  return date.toLocaleDateString("en-US", { month: "short", day: "numeric", ...(year ? { year: "numeric" } : {}) });
};

const delta = (now: number, before: number | undefined, unit = "", goodWhenUp = true) => {
  if (before === undefined || now === before) return "";
  const diff = now - before;
  const good = diff > 0 === goodWhenUp;
  return `<span class="delta ${good ? "good" : "bad"}">${diff > 0 ? "+" : "−"}${Math.abs(diff)}${unit} vs last week</span>`;
};

const list = (title: string, items: string[]) =>
  `<div class="change"><h4>${esc(title)} <span>${items.length}</span></h4>${
    items.length ? `<ul>${items.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : `<p class="muted">None</p>`
  }</div>`;

/** "Waiting: …", unless the reason already says so. */
export const waitingNote = (reason: string) => (/^waiting\b/i.test(reason) ? reason : `Waiting: ${reason}`);

const row = (item: TPlanUpdateRow, index: number) => {
  const status = STATUS[item.status];
  const late = item.overdue_days > 0;
  const note = item.pending_reason ? waitingNote(item.pending_reason) : (item.latest_remark ?? "");
  return `<tr>
    <td class="num">${index + 1}</td>
    <td><div class="name">${esc(item.deliverable)}</div>${
      item.added_after_baseline ? `<span class="tag">New requirement</span>` : ""
    }</td>
    <td>${esc(item.owner_name ?? "") || '<span class="muted">—</span>'}</td>
    <td><span class="chip" style="color:${status.fg};background:${status.bg}">${status.label}</span></td>
    <td class="progress"><div class="bar"><i style="width:${item.progress}%;background:${status.bar}"></i></div><b>${item.progress}%</b></td>
    <td class="${late ? "late" : ""}">${item.due_date ? fmt(item.due_date) : '<span class="muted">No date</span>'}${
      late
        ? `<div class="small">+${item.overdue_days} days late</div>`
        : item.slip_days > 0
          ? `<div class="small">slipped ${item.slip_days}d</div>`
          : ""
    }</td>
    <td class="note">${esc(note)}</td>
  </tr>`;
};

export function buildStatusReport(
  update: TPlanStatusUpdate,
  options: { projectName: string; week: number; publishedBy: string }
) {
  const { summary, previous, changes, rows } = update.data;
  const health = HEALTH[(update.health || update.suggested_health) as TPlanHealth];
  const weekEnd = new Date(`${update.week_start}T00:00:00`);
  weekEnd.setDate(weekEnd.getDate() + 6);
  const range = `${fmt(update.week_start)} – ${fmt(weekEnd.toISOString().slice(0, 10), true)}`;
  const stateLine =
    update.status === "draft"
      ? "Draft, not yet published"
      : `Published ${fmt(update.published_at, true)}${
          update.auto_published ? " (saved as drafted)" : options.publishedBy ? ` by ${esc(options.publishedBy)}` : ""
        }`;

  const phases: { name: string; order: number; rows: TPlanUpdateRow[] }[] = [];
  for (const item of rows) {
    let phase = phases.find((p) => p.name === item.phase_name);
    if (!phase) phases.push((phase = { name: item.phase_name, order: item.phase_order, rows: [] }));
    phase.rows.push(item);
  }
  // oxlint-disable-next-line unicorn/no-array-sort
  phases.sort((a, b) => a.order - b.order);

  const phaseBlocks = phases
    .map((phase) => {
      const done = phase.rows.filter((r) => r.status === "completed").length;
      const avg = Math.round(phase.rows.reduce((sum, r) => sum + r.progress, 0) / phase.rows.length);
      const late = phase.rows.filter((r) => r.overdue_days > 0).length;
      return `<section class="phase">
        <div class="phase-head"><h3>${esc(phase.name)}</h3><span>${done} of ${phase.rows.length} completed · ${avg}%${
          late ? ` · <b class="late">${late} overdue</b>` : ""
        }</span></div>
        <table>
          <thead><tr><th class="num">#</th><th>Deliverable</th><th>Owner</th><th>Status</th><th>Progress</th><th>Due</th><th>Latest update</th></tr></thead>
          <tbody>${phase.rows.map(row).join("")}</tbody>
        </table>
      </section>`;
    })
    .join("");

  return `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${esc(options.projectName)} – Status update week ${options.week}</title>
<style>
  @page { size: A4; margin: 14mm 12mm 16mm; @bottom-left { content: "${esc(options.projectName)} · Week ${options.week}"; font: 8pt Arial, sans-serif; color: #8a8183; } @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 8pt Arial, sans-serif; color: #8a8183; } }
  * { box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { margin: 0; font: 9.5pt/1.4 Arial, Helvetica, sans-serif; color: #1f1a1b; }
  .muted { color: #8a8183; }
  header { display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #9d2a2f; padding-bottom: 10px; }
  .eyebrow { font-size: 8pt; letter-spacing: .12em; text-transform: uppercase; color: #9d2a2f; font-weight: bold; }
  h1 { font-size: 20pt; margin: 2px 0 2px; }
  .sub { color: #5c5456; }
  .health { text-align: right; }
  .health .badge { display: inline-block; padding: 5px 12px; border-radius: 999px; font-weight: bold; font-size: 11pt; }
  .health .note { margin-top: 4px; font-size: 8pt; color: #5c5456; }
  .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 12px 0; }
  .kpi { border: 1px solid #e2dcdd; border-radius: 6px; padding: 8px 10px; }
  .kpi label { display: block; font-size: 8pt; color: #5c5456; text-transform: uppercase; letter-spacing: .04em; }
  .kpi strong { font-size: 17pt; }
  .delta { display: block; font-size: 8pt; }
  .delta.good { color: #1d5c36; } .delta.bad { color: #9a2b12; }
  h2 { font-size: 11pt; margin: 14px 0 6px; padding-bottom: 3px; border-bottom: 1px solid #e2dcdd; }
  .changes { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
  .change h4 { margin: 0 0 3px; font-size: 9pt; } .change h4 span { color: #8a8183; font-weight: normal; }
  .change ul { margin: 0; padding-left: 14px; } .change li { margin-bottom: 2px; } .change p { margin: 0; }
  .risks { border-left: 3px solid #9d2a2f; background: #faf6f6; padding: 8px 12px; white-space: pre-line; }
  .phase { margin-top: 12px; break-inside: auto; }
  .phase-head { display: flex; justify-content: space-between; align-items: baseline; break-after: avoid; }
  .phase-head h3 { margin: 0 0 4px; font-size: 10.5pt; } .phase-head span { font-size: 8.5pt; color: #5c5456; }
  table { width: 100%; border-collapse: collapse; table-layout: fixed; }
  thead { display: table-header-group; }
  th { text-align: left; font-size: 7.5pt; text-transform: uppercase; letter-spacing: .04em; color: #5c5456; background: #f4f1f1; padding: 4px 6px; }
  td { overflow-wrap: anywhere; padding: 5px 6px; border-bottom: 1px solid #eee9ea; vertical-align: top; }
  tr { break-inside: avoid; }
  th:nth-child(1), td.num { width: 22px; color: #8a8183; }
  th:nth-child(2) { width: 27%; } th:nth-child(3) { width: 13%; } th:nth-child(4) { width: 12%; }
  th:nth-child(5) { width: 13%; } th:nth-child(6) { width: 11%; }
  .name { font-weight: bold; }
  .tag { display: inline-block; margin-top: 2px; font-size: 7pt; color: #1e3a8a; background: #e6eefc; padding: 0 4px; border-radius: 3px; }
  .chip { display: inline-block; font-size: 7.5pt; font-weight: bold; padding: 1px 6px; border-radius: 3px; white-space: nowrap; }
  .progress { white-space: nowrap; } .progress b { font-size: 8.5pt; }
  .bar { display: inline-block; vertical-align: middle; width: 46px; height: 5px; background: #edeae8; border-radius: 3px; overflow: hidden; margin-right: 5px; }
  .bar i { display: block; height: 100%; }
  .late { color: #9a2b12; } .small { font-size: 7.5pt; }
  .note { color: #5c5456; font-size: 8.5pt; }
</style></head><body>
  <header>
    <div>
      <div class="eyebrow">Weekly status update · Week ${options.week}</div>
      <h1>${esc(options.projectName)}</h1>
      <div class="sub">${range} · ${stateLine}</div>
    </div>
    <div class="health">
      <span class="badge" style="color:${health.fg};background:${health.bg}">${health.label}</span>
      ${
        update.health && update.health !== update.suggested_health
          ? `<div class="note">Suggested by the numbers: ${HEALTH[update.suggested_health].label}</div>`
          : ""
      }
    </div>
  </header>

  <div class="kpis">
    <div class="kpi"><label>Overall progress</label><strong>${summary.progress}%</strong>${delta(summary.progress, previous?.progress, " pts")}</div>
    <div class="kpi"><label>Completed</label><strong>${summary.completed}</strong> <span class="muted">of ${summary.deliverables}</span>${delta(summary.completed, previous?.completed)}</div>
    <div class="kpi"><label>In progress</label><strong>${summary.in_progress}</strong>${summary.pending ? `<span class="delta muted">${summary.pending} waiting outside</span>` : ""}</div>
    <div class="kpi"><label>Overdue</label><strong class="${summary.overdue ? "late" : ""}">${summary.overdue}</strong>${
      summary.overdue ? `<span class="delta muted">longest +${summary.longest_overdue_days} days</span>` : ""
    }${delta(summary.overdue, previous?.overdue, "", false)}</div>
  </div>

  <h2>Risks and decisions needed</h2>
  <div class="risks">${esc(update.risks) || '<span class="muted">None reported.</span>'}</div>

  ${
    previous
      ? `<h2>Since ${fmt(previous.week_start)}</h2><div class="changes">${list("Completed", changes.completed)}${list("Slipped", changes.slipped)}${list("New", changes.added)}${list("Waiting outside", changes.pending)}</div>`
      : ""
  }

  <h2>Deliverables by phase</h2>
  ${phaseBlocks || '<p class="muted">No deliverables.</p>'}
</body></html>`;
}

/** Print the report from a hidden frame; the browser's dialog offers "Save as PDF". */
export function printStatusReport(html: string) {
  const frame = document.createElement("iframe");
  frame.setAttribute("aria-hidden", "true");
  Object.assign(frame.style, { position: "fixed", right: "0", bottom: "0", width: "0", height: "0", border: "0" });
  document.body.appendChild(frame);
  const doc = frame.contentDocument;
  if (!doc || !frame.contentWindow) return;
  doc.open();
  doc.write(html);
  doc.close();
  const win = frame.contentWindow;
  const cleanup = () => setTimeout(() => frame.remove(), 1000);
  win.addEventListener("afterprint", cleanup);
  setTimeout(() => {
    win.focus();
    win.print();
  }, 250);
}
