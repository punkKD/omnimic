// One team: members and work
import { state } from "../core/state.js";
import { STAGE_INFO } from "../core/constants.js";
import { esc, langName, $, toast, act, on, render, refresh } from "../core/ui.js";
import { api } from "../core/api.js";

export async function team(params, id) {
  const t = await api(`/api/teams/${id}`);
  render(`
    <a href="#/teams" class="muted">← teams</a>
    <h1>${esc(t.name)}</h1>
    <div class="muted">${esc(t.description)}${t.website ? ` · <a href="${esc(t.website)}" target="_blank" rel="noopener">website</a>` : ""}</div>
    <h2 style="margin-top:22px">Members</h2>
    <div class="card"><ul class="list">${t.members.map((m) => `<li><a class="item" href="#/user/${esc(m.username)}">${esc(m.display_name)} <span class="muted">@${esc(m.username)}</span></a>
      <span class="row"><span class="badge">${m.role}</span>${m.role !== "owner" && (t.my_role === "owner" || m.username === state.username) ? `<button class="btn ghost small" data-rm="${m.id}">${m.username === state.username ? "Leave" : "Remove"}</button>` : ""}</span></li>`).join("")}</ul>
      ${t.my_role === "owner" ? `<div class="row" style="margin-top:10px"><input id="newMember" placeholder="username to add" style="flex:1"><button class="btn small" id="addMember">Add</button></div>` : ""}
    </div>
    <h2 style="margin-top:22px">Work</h2>
    <div class="card">${t.translations.length ? `<ul class="list">${t.translations.map((x) => `<li><a class="item" href="${t.my_role ? `#/translate/${x.id}` : `#/read/${x.episode_id}?lang=${x.lang}`}">${esc(x.series_title)} #${x.number} → ${esc(langName(x.lang))}</a><span class="row">${["draft", "rejected"].includes(x.status) ? `<span class="badge">${STAGE_INFO[x.stage].label}</span>` : ""}<span class="badge ${x.status}">${x.status}</span></span></li>`).join("")}</ul>` : `<div class="muted">No translations yet.</div>`}</div>`);
  on("addMember", async () => { await api(`/api/teams/${id}/members`, { method: "POST", body: { username: $("newMember").value } }); toast("Added"); refresh(); });
  document.querySelectorAll("[data-rm]").forEach((b) => (b.onclick = act(async () => { await api(`/api/teams/${id}/members/${b.dataset.rm}`, { method: "DELETE" }); refresh(); })));
}
