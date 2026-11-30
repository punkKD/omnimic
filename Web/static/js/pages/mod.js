// Moderation: users, translation claims, activity
import { RATING_TAGS } from "../core/constants.js";
import { esc, langName, $, toast, act, render, refresh } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function mod(params) {
  if (needLogin()) return;
  const me = (await api("/api/me")).user;
  const q = params.get("q") || "";
  const [users, logs, cl, checks] = await Promise.all([api(`/api/mod/users?q=${encodeURIComponent(q)}`), api("/api/mod/logs"), api("/api/mod/claims"), api("/api/mod/checks")]);
  const isAdmin = me.site_role === "admin";
  const statuses = ["active", "suspended", ...(isAdmin ? ["banned"] : [])];
  render(`
    <h1>Moderation</h1>
    <form id="us"><input name="q" placeholder="Search username or email…" value="${esc(q)}"></form>
    <div class="card" style="margin-top:12px"><ul class="list">${users.map((u) => `
      <li><a class="item" href="#/user/${esc(u.username)}">${esc(u.display_name)} <span class="muted">@${esc(u.username)}</span></a>
        ${u.id === me.id ? `<span class="badge">you</span>` : `<span class="row">
          ${isAdmin ? `<select class="mini" data-role="${u.id}">${["reader", "moderator", "admin"].map((r) => `<option ${r === u.site_role ? "selected" : ""}>${r}</option>`).join("")}</select>` : `<span class="badge">${u.site_role}</span>`}
          <select class="mini" data-status="${u.id}">${[...new Set([u.account_status, ...statuses])].map((s) => `<option ${s === u.account_status ? "selected" : ""}>${s}</option>`).join("")}</select></span>`}</li>`).join("")}</ul></div>
    <h2 style="margin-top:22px">Translation claims</h2>
    ${cl.stale_calls.length ? `<div class="card warn-card">Creator inactive ${cl.inactive_days}+ days — you can decide: ${cl.stale_calls.map((c) => `<a href="#/call/${c.id}">${esc(c.series_title)} → ${esc(langName(c.lang))}</a>`).join(", ")}</div>` : ""}
    <div class="stack" style="margin-top:12px">${cl.claims.map((c) => `
      <div class="card stack">
        <div class="row spread"><div><b><a href="#/series/${c.series_id}">${esc(c.series_title)}</a> → ${esc(c.lang_name)}</b><div class="muted">${esc(c.holder)}${c.team_id ? " (team)" : ""}</div></div>
          <select class="mini" data-claim="${c.id}">${["trial", "active", "probation", "released", "revoked"].map((x) => `<option ${x === c.status ? "selected" : ""}>${x}</option>`).join("")}</select></div>
        <div class="stats">
          <div><b>${c.ratings.score}</b><span>score${c.ratings.enough_votes ? "" : ` · needs ${cl.min_votes} votes`}</span></div>
          <div><b>${c.ratings.votes}</b><span>reader votes</span></div>
          <div><b>${c.ratings.crew_votes}</b><span>crew votes (not counted)</span></div>
          <div><b>${c.days_inactive ?? "—"}d</b><span>since crew activity</span></div>
          <div><b>${c.creator_days_inactive ?? "—"}d</b><span>creator inactive</span></div>
          ${c.status === "trial" ? `<div><b>${c.trial_left}</b><span>trial eps left</span></div>` : ""}
        </div>
        ${Object.keys(c.ratings.tags).length ? `<div class="badges">${Object.entries(c.ratings.tags).map(([k, n]) => `<span class="badge">${esc(RATING_TAGS[k] || k)} × ${n}</span>`).join("")}</div>` : ""}
        ${c.status_note ? `<div class="muted">Note: ${esc(c.status_note)}</div>` : ""}
        ${c.reports.map((r) => `<div class="report"><span><b>@${esc(r.username)}</b> ${esc(r.body)}</span><button class="btn ghost small" data-resolve="${r.id}">Resolve</button></div>`).join("")}
      </div>`).join("") || `<div class="card muted">No claims yet.</div>`}</div>
    <h2 style="margin-top:22px">Automatic checks: track record</h2>
    <div class="card"><ul class="list">${checks.map((c) => `<li><div class="item"><b>${esc(c.title)}</b> <span class="badge">${c.demoted ? "demoted to warning" : c.severity}</span>
      <div class="muted small">${c.verdicts ? `${c.verdicts - c.false_alarms} of ${c.verdicts} confirmed · ${Math.round((c.false_alarm_rate || 0) * 100)}% false alarms` : "no verdicts yet"}</div></div></li>`).join("")}</ul>
      <div class="muted small" style="margin-top:8px">A check with 30%+ false alarms over 10+ verdicts stops blocking submissions until it's improved.</div></div>
    <h2 style="margin-top:22px">Recent activity</h2>
    <div class="card log">${logs.map((l) => `<div><span class="muted">${esc(l.created_at)}</span> <b>${esc(l.event_type)}</b> ${esc(l.username || "—")} <span class="muted">${esc(l.details)}</span></div>`).join("")}</div>`);
  $("us").onsubmit = (ev) => { ev.preventDefault(); location.hash = `#/mod?q=${encodeURIComponent(ev.target.q.value)}`; };
  document.querySelectorAll("[data-status]").forEach((s) => (s.onchange = act(async () => { await api(`/api/mod/users/${s.dataset.status}`, { method: "POST", body: { account_status: s.value } }); toast("Updated"); refresh(); })));
  document.querySelectorAll("[data-claim]").forEach((sel) => (sel.onchange = act(async () => {
    const note = sel.value === "active" || sel.value === "trial" ? "" : (window.prompt?.("Reason (shown to the crew and creator):") || "");
    await api(`/api/claims/${sel.dataset.claim}/status`, { method: "POST", body: { status: sel.value, note } });
    toast("Claim updated"); refresh();
  })));
  document.querySelectorAll("[data-resolve]").forEach((b) => (b.onclick = act(async () => { await api(`/api/mod/reports/${b.dataset.resolve}/resolve`, { method: "POST" }); refresh(); })));
  document.querySelectorAll("[data-role]").forEach((s) => (s.onchange = act(async () => { await api(`/api/mod/users/${s.dataset.role}`, { method: "POST", body: { site_role: s.value } }); toast("Role changed"); refresh(); })));
}
