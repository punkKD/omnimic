// Automatic checks in the translation editor: every flag shows its evidence (the box cropped from
// the page, the measurements, what matched) so a person can confirm it or call it a false alarm.
import { api } from "../core/api.js";
import { esc, $, toast, act } from "../core/ui.js";

const MEASURE_WIDTH = 720;   // pages are measured at the reader's widest layout

const loadImage = (src) => new Promise((resolve, reject) => {
  const img = new Image();
  img.onload = () => resolve(img);
  img.onerror = reject;
  img.src = src;
});

// Measures each saved box the way the reader draws it, so overflow numbers match what readers see.
export async function measureBlocks(blocks, pages) {
  const sizes = {};
  for (const p of pages) {
    const img = await loadImage(p.image_url).catch(() => null);
    if (img) sizes[p.id] = img.naturalHeight / img.naturalWidth;
  }
  const probe = document.createElement("div");
  probe.className = "block measure-probe";
  document.body.appendChild(probe);
  const out = [];
  for (const b of blocks) {
    if (!b.id || !sizes[b.page_id]) continue;
    const pageHeight = MEASURE_WIDTH * sizes[b.page_id];
    Object.assign(probe.style, { width: (b.w / 100) * MEASURE_WIDTH + "px", fontSize: b.font_size + "px" });
    probe.textContent = b.text;
    out.push({ block_id: b.id, needed_px: probe.offsetHeight, available_px: (b.h / 100) * pageHeight,
               line_px: b.font_size * 1.25, page_width_px: MEASURE_WIDTH });
  }
  probe.remove();
  return out;
}

// Wraps text into lines that fit maxWidth (by word, or by character for CJK text without spaces).
function wrapLines(ctx, text, maxWidth) {
  const tokens = /\s/.test(text.trim()) ? text.split(/(\s+)/) : [...text];
  const lines = [];
  let line = "";
  for (const tok of tokens) {
    const next = line + tok;
    if (ctx.measureText(next).width > maxWidth && line.trim()) { lines.push(line.trim()); line = tok.trimStart(); }
    else line = next;
  }
  if (line.trim()) lines.push(line.trim());
  return lines;
}

// Draws the part of the page around a box, with the box outlined, onto a canvas.
// With text, the box is painted the way readers see it, and text that doesn't fit is cut off.
async function drawCrop(canvas, src, box, text = null, fontSize = 14) {
  const img = await loadImage(src).catch(() => null);
  if (!img) return;
  const W = img.naturalWidth, H = img.naturalHeight;
  const pad = 8;   // % of the page shown around the box
  const rx = Math.max(0, box.x - pad), ry = Math.max(0, box.y - pad);
  const rw = Math.min(100 - rx, box.w + pad * 2), rh = Math.min(100 - ry, box.h + pad * 2);
  const sx = (rx / 100) * W, sy = (ry / 100) * H, sw = (rw / 100) * W, sh = (rh / 100) * H;
  const cssWidth = canvas.clientWidth || 300, dpr = window.devicePixelRatio || 1;
  canvas.width = cssWidth * dpr;
  canvas.height = (cssWidth * sh / sw) * dpr;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
  const k = canvas.width / sw;
  const bx = ((box.x / 100) * W - sx) * k, by = ((box.y / 100) * H - sy) * k;
  const bw = ((box.w / 100) * W) * k, bh = ((box.h / 100) * H) * k;
  if (text) {
    // scale the reader's font size (measured at 720px page width) to this crop
    const scale = (W * k) / 720;
    const px = fontSize * scale, lineH = px * 1.25, padX = 10 * scale, padY = 4 * scale;
    ctx.save();
    ctx.fillStyle = "#fff";
    ctx.fillRect(bx, by, bw, bh);
    ctx.beginPath(); ctx.rect(bx, by, bw, bh); ctx.clip();
    ctx.fillStyle = "#111";
    ctx.font = `${px}px "Comic Neue", "Comic Sans MS", sans-serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    const lines = wrapLines(ctx, text, bw - padX * 2);
    const total = lines.length * lineH + padY * 2;
    let y = by + Math.max(padY, (bh - total) / 2 + padY);
    for (const l of lines) { ctx.fillText(l, bx + bw / 2, y); y += lineH; }
    ctx.restore();
  }
  ctx.lineWidth = 3 * dpr;
  ctx.strokeStyle = "#f29a9a";
  ctx.setLineDash([8 * dpr, 5 * dpr]);
  ctx.strokeRect(bx, by, bw, bh);
}

const STATUS_LABEL = { open: "needs a decision", confirmed: "real problem: fix it", false_alarm: "false alarm", fixed: "fixed" };

function details(f) {
  const e = f.evidence;
  const bits = [];
  if (e.text) bits.push(`“${esc(e.text)}”`);
  if (e.needed_px) bits.push(`needs ${e.needed_px}px, box ${e.available_px}px (measured at ${e.measured_width_px || 720}px wide)`);
  if (e.english_words) bits.push(`English words: ${esc(e.english_words.join(", "))}`);
  if (e.latin_share !== undefined) bits.push(`${Math.round(e.latin_share * 100)}% Latin letters`);
  if (e.found) bits.push(`found “${esc(e.found)}”, glossary: “${esc(e.expected)}”`);
  if (e.font_size && !e.needed_px) bits.push(`${e.font_size}px text`);
  if (e.changed_share !== undefined) bits.push(`${(e.changed_share * 100).toFixed(1)}% of the art changed`);
  return bits.join(" · ");
}

function trustLine(trust) {
  if (!trust || !trust.verdicts) return "No verdicts on this check yet.";
  const right = trust.verdicts - trust.false_alarms;
  return `People agreed with this check ${right} of ${trust.verdicts} times.${trust.demoted ? " It's wrong too often, so for now it's only a warning." : ""}`;
}

// Renders the checks panel into #checks. canRun: whether this person may run checks now.
export async function renderChecks(t, { canRun, getMeasurements }) {
  const box = $("checks");
  if (!box) return;
  const report = await api(`/api/translations/${t.id}/checks`);
  const active = report.flags.filter((f) => f.status !== "fixed");
  const fixed = report.flags.filter((f) => f.status === "fixed");
  box.innerHTML = `
    <div class="row spread"><h2 style="margin:0">Automatic checks</h2>
      ${canRun ? `<button class="btn ghost small" id="runChecks">Run checks</button>` : ""}</div>
    <div class="muted">${report.checks_run_at ? `Last run ${esc(report.checks_run_at.slice(0, 16))} UTC` : "Not run yet"}
      · ${report.blocking ? `<b class="danger-text">${report.blocking} need${report.blocking === 1 ? "s" : ""} attention before QC can submit</b>` : "nothing blocking"}</div>
    ${report.stale && report.checks_run_at ? `<div class="card warn-card" style="margin-top:10px">The text changed since the last run. Run the checks again.</div>` : ""}
    <div class="stack" style="margin-top:12px">${active.map((f) => `
      <div class="card flag sev-${f.effective_severity} st-${f.status}" data-flag="${f.id}">
        <div class="row spread"><b>${esc(f.title)}</b><span class="badge flag-${f.status}">${f.effective_severity} · ${STATUS_LABEL[f.status]}</span></div>
        ${f.evidence.evidence_image ? `<a href="${esc(f.evidence.evidence_image)}" target="_blank" rel="noopener"><img class="evidence-img" src="${esc(f.evidence.evidence_image)}" alt="Changed pixels shown in red"></a>`
          : f.evidence.box ? `<canvas class="evidence" data-crop="${f.id}"></canvas>` : ""}
        <div>${esc(f.message)}</div>
        <div class="muted small">${details(f)}</div>
        <details class="small"><summary>How this check works</summary><div class="muted">${esc(f.explanation)} ${trustLine(f.trust)}</div></details>
        ${f.status === "false_alarm" || f.status === "confirmed" ? `<div class="muted small">Marked ${STATUS_LABEL[f.status]} by ${esc(f.verdict_by_name || "someone")}${f.verdict_note ? `: “${esc(f.verdict_note)}”` : ""}</div>` : ""}
        ${report.can_decide && f.status === "open" ? `
          <div class="row"><button class="btn small" data-verdict="confirmed">Real problem</button><button class="btn ghost small" data-verdict="false_alarm">False alarm</button></div>
          <div class="row verdict-note" hidden><input placeholder="Why is it a false alarm?" style="flex:1"><button class="btn ghost small" data-send-fa>Send</button></div>` : ""}
      </div>`).join("") || `<div class="muted">${report.checks_run_at ? "No problems found." : ""}</div>`}</div>
    ${fixed.length ? `<details style="margin-top:10px"><summary class="muted">${fixed.length} fixed</summary>${fixed.map((f) => `<div class="muted small">✓ ${esc(f.title)}: ${esc(f.message)}</div>`).join("")}</details>` : ""}`;

  const pageUrl = Object.fromEntries(t.pages.map((p) => [p.id, p.image_url]));
  for (const f of active) {
    const c = box.querySelector(`[data-crop="${f.id}"]`);
    if (c && pageUrl[f.page_id]) drawCrop(c, pageUrl[f.page_id], f.evidence.box, f.evidence.text, f.evidence.font_size || 14);
  }
  box.querySelectorAll("[data-flag]").forEach((card) => {
    const fid = card.dataset.flag;
    const send = (verdict, note = "") => api(`/api/checks/${fid}/verdict`, { method: "POST", body: { verdict, note } });
    card.querySelector('[data-verdict="confirmed"]')?.addEventListener("click", act(async () => {
      await send("confirmed"); toast("Marked as a real problem: fix it, then run the checks again");
      renderChecks(t, { canRun, getMeasurements });
    }));
    card.querySelector('[data-verdict="false_alarm"]')?.addEventListener("click", () => {
      card.querySelector(".verdict-note").hidden = false; card.querySelector(".verdict-note input").focus();
    });
    card.querySelector("[data-send-fa]")?.addEventListener("click", act(async () => {
      await send("false_alarm", card.querySelector(".verdict-note input").value); toast("Thanks, marked as a false alarm");
      renderChecks(t, { canRun, getMeasurements });
    }));
  });
  const run = $("runChecks");
  if (run) run.onclick = act(async () => { await runChecks(t, getMeasurements); renderChecks(t, { canRun, getMeasurements }); toast("Checks done"); });
  return report;
}

// Runs every check on the saved version, sending the browser's overflow measurements along.
export async function runChecks(t, getMeasurements) {
  const measurements = await getMeasurements();
  return api(`/api/translations/${t.id}/checks`, { method: "POST", body: { measurements } });
}
