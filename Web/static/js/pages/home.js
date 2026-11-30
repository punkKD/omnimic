// Discover: browse and search series
import { GENRES } from "../core/constants.js";
import { esc, $, on, render, tile } from "../core/ui.js";
import { api } from "../core/api.js";

export async function home(params) {
  const kind = params.get("kind") || "original";
  const genre = params.get("genre") || "";
  const q = params.get("q") || "";
  const list = await api(`/api/series?kind=${kind}&genre=${encodeURIComponent(genre)}&q=${encodeURIComponent(q)}`);
  const link = (k, g) => `#/?kind=${k}&genre=${encodeURIComponent(g)}&q=${encodeURIComponent(q)}`;
  render(`
    <h1>Stories in every language</h1>
    <p class="muted">Read originals, or the community's translations and fan works.</p>
    <form id="search"><input name="q" placeholder="Search titles…" value="${esc(q)}"></form>
    <div class="chips" style="margin-top:12px">
      <a class="chip ${kind === "original" ? "on" : ""}" href="${link("original", genre)}">Originals</a>
      <a class="chip ${kind === "fan" ? "on" : ""}" href="${link("fan", genre)}">Fan works</a>
      <a class="chip ${kind === "all" ? "on" : ""}" href="${link("all", genre)}">All</a>
      <a class="chip" href="#/teams">Translation teams</a>
      <a class="chip" href="#/calls">Translators wanted</a>
    </div>
    <div class="chips">
      <a class="chip ${!genre ? "on" : ""}" href="${link(kind, "")}">Any genre</a>
      ${GENRES.map((g) => `<a class="chip ${genre === g ? "on" : ""}" href="${link(kind, g)}">${g}</a>`).join("")}
    </div>
    ${list.length ? `<div class="grid">${list.map(tile).join("")}</div>` : `<div class="empty">Nothing here yet.</div>`}`);
  $("search").onsubmit = (e) => {
    e.preventDefault();
    location.hash = `#/?kind=${kind}&genre=${encodeURIComponent(genre)}&q=${encodeURIComponent(e.target.q.value)}`;
  };
}
