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

export function renderTopRight() {
  $("top-right").innerHTML = state.username
    ? `<a class="muted" href="#/user/${esc(state.username)}">@${esc(state.username)}</a>`
    : `<a class="btn small" href="#/login">Log in</a>`;
}

export function needLogin() {
  if (state.token) return false;
  location.hash = `#/login?next=${encodeURIComponent(location.hash)}`;
  return true;
}
