// Starts the app and shows the screen for the current #/address.
import { state } from "./core/state.js";
import { api, renderTopRight } from "./core/api.js";
import { esc, render } from "./core/ui.js";
import { home } from "./pages/home.js";
import { series } from "./pages/series.js";
import { read } from "./pages/read.js";
import { translate } from "./pages/translate.js";
import { create } from "./pages/create.js";
import { library } from "./pages/library.js";
import { me } from "./pages/me.js";
import { settings } from "./pages/settings.js";
import { user } from "./pages/user.js";
import { teams } from "./pages/teams.js";
import { team } from "./pages/team.js";
import { mod } from "./pages/mod.js";
import { calls } from "./pages/calls.js";
import { call } from "./pages/call.js";
import { login } from "./pages/login.js";
import { compare } from "./pages/compare.js";

const views = { home, series, read, translate, create, library, me, settings, user, teams, team, mod, calls, call, login, compare };

async function route() {
  const [path, qs] = (location.hash.slice(1) || "/").split("?");
  const parts = path.split("/").filter(Boolean);
  const name = parts[0] || "home";
  const params = new URLSearchParams(qs || "");
  const tabOf = { settings: "me", mod: "me", team: "me", teams: "home", user: "", translate: "me", calls: "home", call: "home", compare: "home" };
  const tab = tabOf[name] ?? name;
  document.querySelectorAll(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === tab));
  try {
    await (views[name] || views.home)(params, parts[1] && decodeURIComponent(parts[1]));
  } catch (err) {
    render(`<div class="empty">${esc(err.message)}<br><br><a href="#/">Go home</a></div>`);
  }
}

window.addEventListener("hashchange", route);
(async () => {
  renderTopRight();
  state.langs = await api("/api/languages").catch(() => []);
  route();
})();
