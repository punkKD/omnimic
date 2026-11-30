// Start a series, a fan work, or upload an episode
import { state } from "../core/state.js";
import { GENRES } from "../core/constants.js";
import { esc, $, toast, act, on, render } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function create(params) {
  if (needLogin()) return;
  const sid = params.get("series");
  const fanOf = params.get("fan_of");
  if (sid) {
    const s = await api(`/api/series/${sid}`);
    render(`
      <h1>New episode</h1><div class="muted">for ${esc(s.title)} · will be #${s.episodes.length + 1}</div>
      <form id="ep" class="card" style="margin-top:16px">
        <label>Episode title</label><input name="title" placeholder="Episode ${s.episodes.length + 1}">
        <label>Pages (in order, top to bottom)</label><input name="pages" type="file" accept="image/*" multiple required>
        <div class="muted" style="margin-top:8px">Tip: name files 01.png, 02.png… so they sort correctly.</div>
        <div style="margin-top:18px"><button class="btn">Publish episode</button></div>
      </form>`);
    $("ep").onsubmit = act(async (ev) => {
      ev.preventDefault();
      const fd = new FormData();
      fd.append("title", ev.target.title.value);
      [...ev.target.pages.files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })).forEach((f) => fd.append("pages", f));
      const r = await api(`/api/series/${sid}/episodes`, { method: "POST", body: fd });
      toast("Published!"); location.hash = `#/read/${r.id}`;
    });
    return;
  }
  const parent = fanOf ? await api(`/api/series/${fanOf}`) : null;
  render(`
    <h1>${parent ? "New fan work" : "Start a series"}</h1>
    ${parent ? `<div class="muted">Inspired by <a href="#/series/${parent.id}">${esc(parent.title)}</a> — it'll be linked back to the original.</div>` : ""}
    <form id="sf" class="card" style="margin-top:16px">
      <label>Title</label><input name="title" required>
      <label>Synopsis</label><textarea name="synopsis" rows="3"></textarea>
      <div class="row" style="align-items:flex-start">
        <div style="flex:1"><label>Genre</label><select name="genre">${GENRES.map((g) => `<option ${parent && parent.genre === g ? "selected" : ""}>${g}</option>`).join("")}</select></div>
        <div style="flex:1"><label>Written in</label><select name="original_lang">${state.langs.map((l) => `<option value="${l.code}">${esc(l.name)}</option>`).join("")}</select></div>
      </div>
      <label>Cover image</label><input name="cover" type="file" accept="image/*">
      <label>Permissions</label>
      <div class="check"><input type="checkbox" name="accept_translations" checked> Let the community translate it (you approve each one)</div>
      ${parent ? "" : `<div class="check" style="margin-top:8px"><input type="checkbox" name="allow_fan_works" checked> Allow fan works based on it</div>`}
      <div class="muted" style="margin-top:12px">You'll be credited as author. Add your artist or publisher afterwards under "Manage series".</div>
      <div style="margin-top:18px"><button class="btn">Create</button></div>
    </form>`);
  $("sf").onsubmit = act(async (ev) => {
    ev.preventDefault();
    const f = ev.target;
    let cover_url = null;
    if (f.cover.files[0]) {
      const fd = new FormData(); fd.append("file", f.cover.files[0]);
      cover_url = (await api("/api/upload", { method: "POST", body: fd })).url;
    }
    const r = await api("/api/series", { method: "POST", body: {
      title: f.title.value, synopsis: f.synopsis.value, genre: f.genre.value, original_lang: f.original_lang.value,
      cover_url, parent_series_id: parent ? parent.id : null,
      accept_translations: f.accept_translations.checked ? 1 : 0,
      allow_fan_works: parent ? 0 : f.allow_fan_works.checked ? 1 : 0,
    } });
    toast("Series created — now add episode 1");
    location.hash = `#/create?series=${r.id}`;
  });
}
