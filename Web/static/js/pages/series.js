// A series page: info, episodes, translations, creator tools
import { esc, langName, $, toast, act, on, render, statusBadge, langBadges, userLink, tile, creditLine, refresh } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";
import { renderTranslations } from "../components/translations_panel.js";

export async function series(params, id) {
  const s = await api(`/api/series/${id}`);
  render(`
    ${s.status === "removed" ? `<div class="card warn-card">This series was removed by a moderator and is hidden from readers.</div>` : ""}
    <div class="hero">
      <div class="cover" style="background-image:url('${esc(s.cover_url || "")}')"></div>
      <div class="stack">
        <div>
          <h1>${esc(s.title)} ${statusBadge(s.status)}</h1>
          <div class="muted">${creditLine(s.credits) || `by ${userLink(s.creator_username, s.creator)}`}</div>
          <div class="muted">${esc(s.genre)} · original in ${esc(langName(s.original_lang))}</div>
          ${s.parent ? `<div class="muted">Fan work of <a href="#/series/${s.parent.id}">${esc(s.parent.title)}</a></div>` : ""}
        </div>
        <p>${esc(s.synopsis)}</p>
        <div class="row">
          ${s.episodes.length ? `<a class="btn" href="#/read/${s.episodes[0].id}">Read ep 1</a>` : ""}
          <button class="btn ghost" id="follow">${s.following ? "✓ Following" : "Follow"}</button>
          ${s.is_mine && s.status !== "removed" ? `<a class="btn ghost" href="#/create?series=${s.id}">＋ Episode</a>` : ""}
          ${!s.is_mine && s.allow_fan_works && !s.parent_series_id ? `<a class="btn ghost" href="#/create?fan_of=${s.id}">Make a fan work</a>` : ""}
        </div>
        <div class="muted">${s.followers} followers</div>
      </div>
    </div>

    ${s.is_mine && s.status !== "removed" ? `
    <details class="card" style="margin-top:20px"><summary><b>Manage series</b></summary>
      <label>Status</label>
      <select id="status">${["ongoing", "completed", "hiatus", "dropped"].map((x) => `<option ${x === s.status ? "selected" : ""}>${x}</option>`).join("")}</select>
      <div class="check" style="margin-top:12px"><input type="checkbox" id="acc" ${s.accept_translations ? "checked" : ""}> Accept community translations</div>
      ${s.parent_series_id ? "" : `<div class="check" style="margin-top:8px"><input type="checkbox" id="fan" ${s.allow_fan_works ? "checked" : ""}> Allow fan works</div>`}
      <div style="margin-top:12px"><button class="btn small" id="saveSeries">Save</button></div>
      <label style="margin-top:20px">Credits</label>
      <ul class="list">${s.credits.map((c) => `<li><span>${esc(c.display_name)} <span class="muted">@${esc(c.username)}</span></span><span class="row"><span class="badge">${c.role}</span><button class="btn ghost small" data-uncredit="${c.user_id}|${c.role}">Remove</button></span></li>`).join("")}</ul>
      <div class="row" style="margin-top:8px"><input id="cuser" placeholder="username" style="flex:1"><select id="crole" style="width:auto"><option>author</option><option>artist</option><option>publisher</option></select><button class="btn small" id="addCredit">Add</button></div>
    </details>` : ""}
    ${s.can_moderate ? `<div class="card row spread" style="margin-top:14px"><span class="muted">Moderator</span>
      <button class="btn ${s.status === "removed" ? "" : "danger"} small" id="modSeries">${s.status === "removed" ? "Restore series" : "Remove series"}</button></div>` : ""}

    <h2 style="margin-top:28px">Translations</h2>
    <div class="card" id="translations"><div class="muted">Loading…</div></div>

    <h2 style="margin-top:28px">Episodes</h2>
    <div class="card">
      ${s.episodes.length ? `<ul class="list">${s.episodes.map((e) => `
        <li><a class="item" href="#/read/${e.id}">#${e.number} · ${esc(e.title)}</a>
          <span class="badges">${langBadges(e.langs)}</span><span class="muted">♥ ${e.likes}</span></li>`).join("")}</ul>` : `<div class="empty">No episodes yet.</div>`}
    </div>
    ${s.fan_works.length ? `<h2 style="margin-top:28px">Fan works</h2><div class="grid">${s.fan_works.map(tile).join("")}</div>` : ""}`);

  on("follow", async (ev) => {
    if (needLogin()) return;
    const r = await api(`/api/series/${id}/follow`, { method: "POST" });
    ev.target.textContent = r.following ? "✓ Following" : "Follow";
  });
  on("saveSeries", async () => {
    await api(`/api/series/${id}`, { method: "PUT", body: { status: $("status").value, accept_translations: $("acc").checked ? 1 : 0, ...($("fan") ? { allow_fan_works: $("fan").checked ? 1 : 0 } : {}) } });
    toast("Saved"); refresh();
  });
  on("addCredit", async () => {
    await api(`/api/series/${id}/credits`, { method: "POST", body: { username: $("cuser").value, role: $("crole").value } });
    toast("Credit added"); refresh();
  });
  document.querySelectorAll("[data-uncredit]").forEach((b) => (b.onclick = act(async () => {
    const [user_id, role] = b.dataset.uncredit.split("|");
    await api(`/api/series/${id}/credits`, { method: "DELETE", body: { user_id: +user_id, role } });
    refresh();
  })));
  on("modSeries", async () => {
    await api(`/api/mod/series/${id}`, { method: "POST", body: { remove: s.status !== "removed" } });
    toast(s.status === "removed" ? "Restored" : "Removed"); refresh();
  });
  await renderTranslations(id, s);
}
