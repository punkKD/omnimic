// One recruitment call: bidding, or picking the winner
import { state } from "../core/state.js";
import { STAGE_INFO, MODE_LABEL, STAGES_ORDER } from "../core/constants.js";
import { esc, langName, $, toast, act, on, render, refresh } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function call(params, id) {
  const c = await api(`/api/calls/${id}`);
  const mineBid = c.bids.find((b) => b.username === state.username && b.status === "pending");
  const open = c.status === "open";
  const teamAllowed = c.mode !== "individuals", soloAllowed = c.mode !== "team";
  const samples = [...c.my_samples.map((x) => ({ id: x.id, label: `Sample: episode ${x.number} (${x.status === "submitted" ? "finished" : STAGE_INFO[x.stage].label})` })),
    ...c.my_portfolio.map((x) => ({ id: x.id, label: `Past work: ${x.series_title} #${x.number} → ${langName(x.lang)}` }))];
  const sampleLink = (b) => !b.sample ? "—" : b.sample.is_sample
    ? `<a href="#/translate/${b.sample.id}">Sample: ep ${b.sample.number}</a>`
    : `<a href="#/read/${b.sample.episode_id}?lang=${b.sample.lang}">Past work: ${esc(b.sample.series_title)} #${b.sample.number} (${esc(b.sample.lang)})</a>`;
  render(`
    <a href="#/series/${c.series_id}" class="muted">← ${esc(c.series_title)}</a>
    <h1>${esc(c.series_title)} → ${esc(langName(c.lang))}</h1>
    <div class="muted">${MODE_LABEL[c.mode]} · <span class="badge ${open ? "submitted" : "draft"}">${c.status}</span>${c.sample_episode_id ? ` · sample: episode ${c.episodes.find((e) => e.id === c.sample_episode_id)?.number ?? ""}` : ""}</div>
    ${c.description ? `<p>${esc(c.description)}</p>` : ""}

    ${c.can_decide ? `
    <h2 style="margin-top:22px">Bids (${c.bids.length})</h2>
    ${c.creator_inactive ? `<div class="card warn-card">The creator has been inactive for 30+ days, so moderators can decide this call.</div>` : ""}
    <p class="muted">Pick one team, or individuals who together cover translate, typeset, proofread and QC (cleaning is optional). The winner starts on a 3-episode trial.</p>
    <div class="stack">${c.bids.map((b) => `
      <label class="card bid ${b.status}">
        <div class="row spread"><div class="row">${open && b.status === "pending" ? `<input type="checkbox" data-pick="${b.id}">` : ""}
          <div><b>${b.team_name ? `${esc(b.team_name)} <span class="badge">team</span>` : `${esc(b.display_name)} <span class="muted">@${esc(b.username)}</span>`}</b>
          <div class="muted">${esc(b.roles.split(",").map((r) => STAGE_INFO[r].label).join(" · "))}</div></div></div>
          <span class="badge bid-${b.status}">${b.status}</span></div>
        ${b.message ? `<div>${esc(b.message)}</div>` : ""}
        <div class="stats">
          <div><b>${esc(b.rate || "—")}</b><span>asking</span></div>
          <div><b>${b.track_record}</b><span>approved episodes on Omnimics</span></div>
          ${b.checks && b.checks.flagged !== null ? `<div><b>${b.checks.errors || 0}</b><span>check errors on the sample</span></div>` : ""}
          ${b.preference ? `<div><b>${Math.round(b.preference.chance_vs_average * 100)}%</b><span>readers' blind preference${b.preference.enough_votes ? "" : " (early)"} · ${b.preference.votes} vote${b.preference.votes === 1 ? "" : "s"}</span></div>
          <div><b>${b.preference.reliability === null ? "—" : Math.round(b.preference.reliability * 100) + "%"}</b><span>reliability${b.preference.self_votes ? ` · ${b.preference.self_votes} vote${b.preference.self_votes === 1 ? "" : "s"} from their own crew, not counted` : ""}</span></div>` : ""}
        </div>
        <div class="muted">${sampleLink(b)}${b.sample_note ? ` — ${esc(b.sample_note)}` : ""}</div>
      </label>`).join("") || `<div class="card muted">No bids yet.</div>`}</div>
    ${open ? `<div class="sticky-actions"><div class="card row spread"><button class="btn ghost danger-text" id="cancelCall">Cancel call</button><button class="btn" id="award">Award selected</button></div></div>` : ""}
    ` : `
    <div class="muted" style="margin-top:6px">${c.bid_count} bid${c.bid_count === 1 ? "" : "s"} so far</div>
    ${open ? (c.compare_blocked_reason
      ? `<div class="muted small" style="margin-top:8px">Blind comparison: ${esc(c.compare_blocked_reason)}</div>`
      : `<a class="card row spread call-row" href="#/compare/${c.id}" style="margin-top:14px"><div><b>Help choose the translators</b><div class="muted small">Compare two samples side by side, no names. Earn a coin for each vote.</div></div><span class="btn small">Compare</span></a>`) : ""}
    ${mineBid ? `<div class="card row spread" style="margin-top:16px"><span>Your bid is in <span class="badge bid-pending">pending</span> — you can update it below.</span><button class="btn ghost small" id="withdraw">Withdraw</button></div>` : ""}
    ${c.bids.filter((b) => b.status !== "pending").map((b) => `<div class="card" style="margin-top:12px">Your bid: <span class="badge bid-${b.status}">${b.status}</span></div>`).join("")}
    ${open ? `
    <form id="bf" class="card" style="margin-top:16px">
      <h2>${mineBid ? "Update your bid" : "Bid"}</h2>
      ${teamAllowed && c.my_owned_teams.length ? `<label>Bid as</label><select name="team">${soloAllowed ? `<option value="">Myself</option>` : ""}${c.my_owned_teams.map((t) => `<option value="${t.id}" ${mineBid && mineBid.team_id === t.id ? "selected" : ""}>${esc(t.name)} (whole team)</option>`).join("")}</select>` : ""}
      ${!soloAllowed && !c.my_owned_teams.length ? `<div class="warn-card card" style="margin-top:10px">This call is for teams. <a href="#/teams">Start a team</a> first.</div>` : ""}
      <div id="roleBox"><label>Roles you'll take (solo bids)</label>
        <div class="chips">${STAGES_ORDER.map((st) => `<label class="chip"><input type="checkbox" name="roles" value="${st}" ${mineBid && mineBid.roles.split(",").includes(st) ? "checked" : ""}> ${STAGE_INFO[st].label}</label>`).join("")}</div></div>
      <label>Sample</label>
      <select name="sample">${samples.length ? samples.map((x) => `<option value="${x.id}" ${mineBid && mineBid.sample_translation_id === x.id ? "selected" : ""}>${esc(x.label)}</option>`).join("") : `<option value="">No samples yet — make one below</option>`}</select>
      <div class="row" style="margin-top:8px"><select id="sampleEp" style="width:auto">${c.episodes.map((e) => `<option value="${e.id}" ${e.id === c.sample_episode_id ? "selected" : ""}>Episode ${e.number}${e.id === c.sample_episode_id ? " (requested)" : ""}</option>`).join("")}</select><button type="button" class="btn ghost small" id="makeSample">Make a new sample</button></div>
      <label>Why this sample? (optional)</label><input name="sample_note" value="${esc(mineBid?.sample_note || "")}">
      <div class="check" style="margin-top:12px"><input type="checkbox" name="allow_decoys" ${mineBid?.allow_decoys ? "checked" : ""}>
        <span>Let Omnimics make deliberately ruined copies of my sample, to check that readers voting in blind comparisons are paying attention. The copies are never shown as your work.</span></div>
      <label>Message to the creator</label><textarea name="message" rows="3">${esc(mineBid?.message || "")}</textarea>
      <label>Your rate (optional)</label><input name="rate" placeholder="e.g. SGD 20 / episode" value="${esc(mineBid?.rate || "")}">
      <div style="margin-top:16px"><button class="btn">${mineBid ? "Update bid" : "Submit bid"}</button></div>
    </form>` : ""}`}`);

  if (c.can_decide) {
    on("award", async () => {
      const ids = [...document.querySelectorAll("[data-pick]:checked")].map((x) => +x.dataset.pick);
      if (!ids.length) return toast("Tick the bid(s) you're choosing", true);
      await api(`/api/calls/${id}/award`, { method: "POST", body: { bid_ids: ids } });
      toast("Awarded — the crew starts on a trial"); location.hash = `#/series/${c.series_id}`;
    });
    on("cancelCall", async () => { await api(`/api/calls/${id}/cancel`, { method: "POST" }); toast("Call cancelled"); refresh(); });
    return;
  }
  on("withdraw", async () => { await api(`/api/bids/${mineBid.id}/withdraw`, { method: "POST" }); toast("Bid withdrawn"); refresh(); });
  const f = $("bf");
  if (!f) return;
  const syncRoles = () => { const t = f.team && f.team.value; $("roleBox").style.display = t ? "none" : ""; };
  if (f.team) f.team.onchange = syncRoles;
  syncRoles();
  on("makeSample", async () => {
    if (needLogin()) return;
    const r = await api(`/api/calls/${id}/samples`, { method: "POST", body: { episode_id: +$("sampleEp").value, team_id: f.team ? +f.team.value || null : null } });
    location.hash = `#/translate/${r.id}`;
  });
  f.onsubmit = act(async (ev) => {
    ev.preventDefault();
    if (needLogin()) return;
    await api(`/api/calls/${id}/bids`, { method: "POST", body: {
      team_id: f.team ? +f.team.value || null : null,
      roles: [...f.querySelectorAll("[name=roles]:checked")].map((x) => x.value),
      sample_translation_id: +f.sample.value || null, sample_note: f.sample_note.value, message: f.message.value, rate: f.rate.value, allow_decoys: f.allow_decoys.checked } });
    toast("Bid sent"); refresh();
  });
}
