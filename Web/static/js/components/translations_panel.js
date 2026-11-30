import { state } from "../core/state.js";
import { MODE_LABEL } from "../core/constants.js";
import { esc, $, toast, act, on, refresh } from "../core/ui.js";
import { api } from "../core/api.js";

// Translations section on a series page: who holds each language, open calls, creator controls.
// "Next: ep 3 · Proofreading (4 of 5) · expected 2026-12-05" — what readers see about a language.
export function progressLine(p) {
  if (p.up_to_date) return `<div class="progress-line ok small">✓ Up to date${p.every_days ? ` · new episodes every ${p.every_days} days` : ""}</div>`;
  const bar = p.step ? `<span class="pbar"><span style="width:${(p.step / (p.steps + 1)) * 100}%"></span></span>` : "";
  const when = p.expected_at ? ` · ${p.late ? `<b class="danger-text">running late</b> (was due ${esc(p.expected_at)})` : `expected ${esc(p.expected_at)}`}` : p.pace_days ? ` · usually every ~${p.pace_days} days` : "";
  return `<div class="progress-line small">Next: ep ${p.next_episode} · ${esc(p.stage_label)}${p.step ? ` (${p.step} of ${p.steps})` : ""}${when} ${bar}</div>`;
}

export async function renderTranslations(id, s) {
  const tr = await api(`/api/series/${id}/translations`);
  const box = $("translations");
  const rows = tr.languages.filter((l) => l.claim || l.call || l.approved);
  const free = tr.languages.filter((l) => !l.claim && !l.call);
  box.innerHTML = `
    ${rows.length ? `<ul class="list">${rows.map((l) => `<li><div class="item"><b>${esc(l.name)}</b>
        <div class="muted">${l.claim ? `${esc(l.claim.holder)}${l.claim.status ? ` · <span class="badge cl-${l.claim.status}">${l.claim.status}${l.claim.status === "trial" ? ` · ${l.claim.trial_left} left` : ""}</span>` : ""}` : "No crew yet"} · ${l.approved} ep${l.approved === 1 ? "" : "s"} published</div>
        ${l.progress ? progressLine(l.progress) : ""}
        ${l.claim && l.claim.is_member ? `<div class="row schedule"><span class="muted small">We release every</span><input type="number" min="0" max="60" value="${l.progress?.every_days || ""}" data-sched="${l.claim.id}" placeholder="–"><span class="muted small">days</span><button class="btn ghost small" data-sched-save="${l.claim.id}">Save</button></div>` : ""}
        </div>
        <span class="row">${l.call ? `<a class="btn ghost small" href="#/call/${l.call.id}">${tr.is_creator ? "View bids" : "Bid"}</a>` : ""}
        ${l.claim && tr.is_creator && l.claim.status !== "probation" ? `<button class="btn ghost small" data-cstatus="${l.claim.id}|probation">Probation</button>` : ""}
        ${l.claim && tr.is_creator && l.claim.status === "probation" ? `<button class="btn ghost small" data-cstatus="${l.claim.id}|active">Lift probation</button>` : ""}
        ${l.claim && tr.is_creator ? `<button class="btn ghost small" data-cstatus="${l.claim.id}|released">Release</button>` : ""}
        ${l.claim && state.username && !tr.is_creator && !l.claim.is_member ? `<button class="btn ghost small" data-concern="${l.claim.id}">Raise a concern</button>` : ""}</span></li>`).join("")}</ul>`
      : `<div class="muted">${tr.is_creator ? "No translations yet. Open a call to find a crew." : "Not translated yet."}</div>`}
    <form id="concernForm" hidden style="margin-top:10px"><label>What's wrong? Moderators will look into it.</label><textarea name="body" rows="2"></textarea><div style="margin-top:8px"><button class="btn small">Send to moderators</button></div></form>
    ${tr.is_creator && tr.accept_translations && free.length ? `
    <details style="margin-top:14px"><summary><b>＋ Find translators</b></summary>
      <form id="callForm">
        <div class="row" style="align-items:flex-start">
          <div style="flex:1"><label>Language</label><select name="lang">${free.map((l) => `<option value="${l.lang}">${esc(l.name)}</option>`).join("")}</select></div>
          <div style="flex:1"><label>Who can bid</label><select name="mode">${Object.entries(MODE_LABEL).map(([k, v]) => `<option value="${k}" ${k === "either" ? "selected" : ""}>${v}</option>`).join("")}</select></div>
        </div>
        <label>Sample episode everyone should try (optional — bidders may also show past work)</label>
        <select name="sample"><option value="">Bidder's choice</option>${s.episodes.map((e) => `<option value="${e.id}">Episode ${e.number}: ${esc(e.title)}</option>`).join("")}</select>
        <label>What you're looking for</label><textarea name="description" rows="2" placeholder="Tone, schedule, anything bidders should know"></textarea>
        <div style="margin-top:12px"><button class="btn small">Open call</button></div>
      </form></details>` : ""}`;
  document.querySelectorAll("[data-sched-save]").forEach((b) => (b.onclick = act(async () => {
    const v = document.querySelector(`[data-sched="${b.dataset.schedSave}"]`).value;
    await api(`/api/claims/${b.dataset.schedSave}/schedule`, { method: "POST", body: { every_days: +v || 0 } });
    toast(+v ? `Readers will see a release every ${+v} days` : "Schedule removed"); refresh();
  })));
  document.querySelectorAll("[data-cstatus]").forEach((b) => (b.onclick = act(async () => {
    const [cid, status] = b.dataset.cstatus.split("|");
    if (status === "released" && !confirm("Release this crew? The language opens up again.")) return;
    await api(`/api/claims/${cid}/status`, { method: "POST", body: { status } });
    toast("Updated"); refresh();
  })));
  let concernId = null;
  document.querySelectorAll("[data-concern]").forEach((b) => (b.onclick = () => { concernId = b.dataset.concern; $("concernForm").hidden = false; $("concernForm").body.focus(); }));
  $("concernForm").onsubmit = act(async (ev) => {
    ev.preventDefault();
    await api(`/api/claims/${concernId}/reports`, { method: "POST", body: { body: ev.target.body.value } });
    ev.target.reset(); ev.target.hidden = true; toast("Sent to moderators");
  });
  const cf = $("callForm");
  if (cf) cf.onsubmit = act(async (ev) => {
    ev.preventDefault();
    const r = await api(`/api/series/${id}/calls`, { method: "POST", body: { lang: cf.lang.value, mode: cf.mode.value, sample_episode_id: +cf.sample.value || null, description: cf.description.value } });
    toast("Call opened"); location.hash = `#/call/${r.id}`;
  });
}
