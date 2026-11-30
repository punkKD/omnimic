// Blind comparison: two samples, A and B, with no names. The reader picks the one that reads better.
import { esc, langName, $, toast, act, render, refresh } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

function side(label, s) {
  const blocksFor = (pid) => s.blocks.filter((b) => b.page_id === pid);
  return `
    <div class="compare-side">
      <div class="compare-label">${label}</div>
      <div class="strip">${s.pages.map((p) => `
        <div class="page"><img src="${esc(p.image_url)}" alt="" draggable="false">
          ${blocksFor(p.id).map((b) => `<div class="block" style="left:${b.x}%;top:${b.y}%;width:${b.w}%;height:${b.h}%;font-size:${b.font_size}px">${esc(b.text)}</div>`).join("")}
        </div>`).join("")}</div>
    </div>`;
}

export async function compare(params, id) {
  if (needLogin()) return;
  const p = await api(`/api/calls/${id}/compare`);
  const back = `<a href="#/call/${id}" class="muted">← back to the call</a>`;
  if (!p.eligible || p.done) {
    return render(`${back}<div class="empty">${esc(p.reason)}</div>
      ${p.coins !== undefined ? `<div class="muted" style="text-align:center">You have ${p.coins} coin${p.coins === 1 ? "" : "s"}.</div>` : ""}`);
  }
  render(`
    ${back}
    <h1>Which reads better?</h1>
    <p class="muted">${esc(p.series_title)} → ${esc(langName(p.lang))}. Two translation samples, no names. Read both and pick the one you'd rather read.
      Coins today: ${p.coins_today}/${p.daily_cap} · you have ${p.coins}.</p>
    <div class="compare-grid">${side("A", p.a)}${side("B", p.b)}</div>
    <div class="sticky-actions"><div class="card row spread">
      <button class="btn" id="pickA">A reads better</button><button class="btn" id="pickB">B reads better</button>
    </div></div>`);
  const pick = (choice) => act(async () => {
    const r = await api(`/api/compare/${p.prompt_id}`, { method: "POST", body: { choice } });
    toast(r.coin ? `Thanks! +1 coin (${r.coins})` : "Thanks! (No coin for this one.)");
    refresh();
  });
  $("pickA").onclick = pick("left");
  $("pickB").onclick = pick("right");
}
