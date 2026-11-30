// Your dashboard: tasks, reviews, series, crews, bids, teams
import { STAGE_INFO } from "../core/constants.js";
import { esc, langName, $, on, render, tile } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function me() {
  if (needLogin()) return;
  const m = await api("/api/me");
  const u = m.user;
  const tr = (t, extra = "") => `<li><a class="item" href="#/translate/${t.id}">${esc(t.series_title)} #${t.number} → ${esc(langName(t.lang))}${extra}</a><span class="row">${["draft", "rejected"].includes(t.status) ? `<span class="badge">${STAGE_INFO[t.stage].label}</span>` : ""}<span class="badge ${t.status}">${t.status}</span></span></li>`;
  render(`
    <div class="row spread"><div><h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)} · ${u.coins} coin${u.coins === 1 ? "" : "s"}${u.site_role !== "reader" ? ` · <span class="badge">${u.site_role}</span>` : ""}</div></div>
      <div class="row"><a class="btn ghost small" href="#/settings">Settings</a>${u.site_role !== "reader" ? `<a class="btn ghost small" href="#/mod">Moderation</a>` : ""}</div></div>

    <h2 style="margin-top:20px">Your turn</h2>
    <div class="card">${m.my_tasks.length ? `<ul class="list">${m.my_tasks.map((t) => tr(t)).join("")}</ul>` : `<div class="muted">No translation stages waiting on you.</div>`}</div>
    <h2 style="margin-top:20px">Waiting for your review</h2>
    <div class="card">${m.to_review.length ? `<ul class="list">${m.to_review.map((t) => tr(t, ` <span class="muted">by ${esc(t.translator)}</span>`)).join("")}</ul>` : `<div class="muted">No translations waiting.</div>`}</div>
    <h2 style="margin-top:20px">My series</h2>
    ${m.my_series.length ? `<div class="grid">${m.my_series.map(tile).join("")}</div>` : `<div class="card muted">You haven't started a series. <a href="#/create">Start one</a>.</div>`}
    <h2 style="margin-top:20px">Translations</h2>
    <div class="card">${m.my_translations.length ? `<ul class="list">${m.my_translations.map((t) => tr(t, t.team_name ? ` <span class="muted">· ${esc(t.team_name)}</span>` : "")).join("")}</ul>` : `<div class="muted">Open any episode and tap Translate.</div>`}</div>
    <h2 style="margin-top:20px">Crews you're on</h2>
    <div class="card">${m.my_claims.length ? `<ul class="list">${m.my_claims.map((c) => `<li><a class="item" href="#/series/${c.series_id}">${esc(c.series_title)} → ${esc(langName(c.lang))}</a><span class="badge cl-${c.status}">${c.status}${c.status === "trial" ? ` · ${c.trial_left} left` : ""}</span></li>`).join("")}</ul>` : `<div class="muted">Win a bid to join a crew. <a href="#/calls">See open calls</a>.</div>`}</div>
    <h2 style="margin-top:20px">Your bids</h2>
    <div class="card">${m.my_bids.length ? `<ul class="list">${m.my_bids.map((b) => `<li><a class="item" href="#/call/${b.call_id}">${esc(b.series_title)} → ${esc(langName(b.lang))} <span class="muted">· ${esc(b.roles.replaceAll(",", ", "))}</span></a><span class="badge bid-${b.status}">${b.status}</span></li>`).join("")}</ul>` : `<div class="muted">No bids yet.</div>`}</div>
    <h2 style="margin-top:20px">Teams</h2>
    <div class="card">${m.teams.length ? `<ul class="list">${m.teams.map((t) => `<li><a class="item" href="#/team/${t.id}">${esc(t.name)}</a><span class="badge">${t.role}</span></li>`).join("")}</ul>` : `<div class="muted">Not in a team yet.</div>`}
      <div style="margin-top:10px"><a class="btn ghost small" href="#/teams">Browse or start a team</a></div></div>`);
}
