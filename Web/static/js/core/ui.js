// Small helpers for building screens: escaping, toasts, click handlers and shared bits of HTML.
import { state } from "./state.js";

const $view = document.getElementById("view");

// Escape every piece of user text before putting it in HTML.
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const langName = (code) => (state.langs.find((l) => l.code === code) || { name: code }).name;
export const $ = (id) => document.getElementById(id);

export function toast(msg, bad = false) {
  const t = $("toast");
  t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 2600);
}


// Wrap a click handler: shows errors as a toast instead of failing silently.
export const act = (fn) => async (ev) => { try { await fn(ev); } catch (err) { toast(err.message, true); } };
export const on = (id, fn) => { const el = $(id); if (el) el.onclick = act(fn); };

export const render = (html) => { $view.innerHTML = `<div class="fade-in">${html}</div>`; window.scrollTo(0, 0); };
export const statusBadge = (s) => (s && s !== "ongoing" ? `<span class="badge st-${esc(s)}">${esc(s)}</span>` : "");
export const langBadges = (csv) => (csv || "").split(",").filter(Boolean).map((l) => `<span class="badge">${esc(l)}</span>`).join("");
export const userLink = (username, name) => `<a href="#/user/${esc(username)}">${esc(name || username)}</a>`;
export const tile = (s) => `
  <a class="tile" href="#/series/${s.id}">
    <div class="cover" style="background-image:url('${esc(s.cover_url || "")}')"></div>
    <h3>${esc(s.title)}</h3>
    <div class="muted">${esc(s.creator || "")}${s.episode_count !== undefined ? ` · ${s.episode_count} ep` : ""}</div>
    <div class="badges">${s.parent_series_id ? `<span class="badge fan">fan work</span>` : ""}${statusBadge(s.status)}${langBadges(s.translated_langs)}</div>
  </a>`;
export const creditLine = (credits) => {
  const by = {};
  credits.forEach((c) => (by[c.role] = by[c.role] || []).push(userLink(c.username, c.display_name)));
  const label = { author: "Story", artist: "Art", publisher: "Publisher" };
  return Object.entries(by).map(([r, names]) => `${label[r]}: ${names.join(", ")}`).join(" · ");
};

// Re-render the current screen (e.g. after saving).
export const refresh = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
