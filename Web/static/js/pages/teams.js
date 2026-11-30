// Browse and start translation teams
import { esc, $, act, render } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function teams() {
  const ts = await api("/api/teams");
  render(`
    <h1>Translation teams</h1>
    <p class="muted">Groups that clean, translate, typeset, proofread and QC together.</p>
    <div class="card">${ts.length ? `<ul class="list">${ts.map((t) => `<li><a class="item" href="#/team/${t.id}"><b>${esc(t.name)}</b><div class="muted">${esc(t.description)}</div></a><span class="muted">${t.members} members · ${t.approved} done</span></li>`).join("")}</ul>` : `<div class="muted">No teams yet.</div>`}</div>
    <form id="tf" class="card" style="margin-top:16px">
      <h2>Start a team</h2>
      <label>Name</label><input name="name" required>
      <label>Description</label><input name="description" placeholder="What do you translate?">
      <label>Website (optional)</label><input name="website" type="url">
      <div style="margin-top:14px"><button class="btn">Create team</button></div>
    </form>`);
  $("tf").onsubmit = act(async (ev) => {
    ev.preventDefault();
    if (needLogin()) return;
    const f = ev.target;
    const r = await api("/api/teams", { method: "POST", body: { name: f.name.value, description: f.description.value, website: f.website.value } });
    location.hash = `#/team/${r.id}`;
  });
}
