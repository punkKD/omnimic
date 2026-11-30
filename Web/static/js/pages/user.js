// A public profile
import { esc, $, render, tile } from "../core/ui.js";
import { api } from "../core/api.js";

export async function user(params, username) {
  const u = await api(`/api/users/${encodeURIComponent(username)}`);
  if (u.private) return render(`<h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)} · this profile is private.</div>`);
  render(`
    <h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)} · joined ${esc(u.created_at.slice(0, 10))}</div>
    ${u.bio ? `<p>${esc(u.bio)}</p>` : ""}
    <div class="muted">${u.translations_approved} approved translation${u.translations_approved === 1 ? "" : "s"}</div>
    ${u.teams.length ? `<div class="row" style="margin-top:10px">${u.teams.map((t) => `<a class="chip" href="#/team/${t.id}">${esc(t.name)}</a>`).join("")}</div>` : ""}
    ${u.credits.length ? `<h2 style="margin-top:22px">Works</h2><div class="grid">${u.credits.map((c) => tile({ ...c, creator: c.role })).join("")}</div>` : ""}`);
}
