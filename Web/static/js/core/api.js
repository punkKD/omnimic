// Talks to the Flask API and keeps the login token.
import { state } from "./state.js";
import { $, esc, toast } from "./ui.js";

export async function api(path, opts = {}) {
  const headers = opts.body instanceof FormData ? {} : { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const res = await fetch(path, {
    ...opts, headers,
    body: opts.body && !(opts.body instanceof FormData) ? JSON.stringify(opts.body) : opts.body,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && state.token && path !== "/api/login") setAuth(null, null);
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

export function setAuth(token, username) {
  state.token = token; state.username = username;
  token ? localStorage.setItem("om_token", token) : localStorage.removeItem("om_token");
  username ? localStorage.setItem("om_user", username) : localStorage.removeItem("om_user");
  renderTopRight();
}

// Top-right corner: "Log in", or the account button with a small menu (profile, preferences, log out).
export function renderTopRight() {
  const box = $("top-right");
  if (!state.username) {
    box.innerHTML = `<a class="btn small" href="#/login">Log in</a>`;
    return;
  }
  box.innerHTML = `
    <div class="account-menu">
      <button class="account-btn" id="accountBtn" aria-haspopup="menu" aria-expanded="false">@${esc(state.username)} <span aria-hidden="true">▾</span></button>
      <div class="menu" id="accountMenu" role="menu" hidden>
        <a role="menuitem" href="#/user/${esc(state.username)}">Profile</a>
        <a role="menuitem" href="#/settings">Preferences</a>
        <button role="menuitem" id="menuLogout">Log out</button>
      </div>
    </div>`;
  const btn = $("accountBtn"), menu = $("accountMenu");
  const setOpen = (open) => { menu.hidden = !open; btn.setAttribute("aria-expanded", String(open)); };
  btn.onclick = (ev) => { ev.stopPropagation(); setOpen(menu.hidden); };
  menu.querySelectorAll("a").forEach((a) => (a.onclick = () => setOpen(false)));
  $("menuLogout").onclick = () => { setOpen(false); logout(); };
  // close on a tap elsewhere or Escape (listeners added once)
  if (!renderTopRight.wired) {
    document.addEventListener("click", (ev) => { const m = $("accountMenu"); if (m && !ev.target.closest(".account-menu")) { m.hidden = true; $("accountBtn")?.setAttribute("aria-expanded", "false"); } });
    document.addEventListener("keydown", (ev) => { const m = $("accountMenu"); if (ev.key === "Escape" && m) { m.hidden = true; $("accountBtn")?.setAttribute("aria-expanded", "false"); } });
    window.addEventListener("hashchange", () => { const m = $("accountMenu"); if (m) m.hidden = true; });
    renderTopRight.wired = true;
  }
}

// Ends the session on the server (if it's still valid) and forgets it here.
export async function logout() {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  setAuth(null, null);
  toast("Logged out");
  location.hash = "#/";
}

export function needLogin() {
  if (state.token) return false;
  location.hash = `#/login?next=${encodeURIComponent(location.hash)}`;
  return true;
}
