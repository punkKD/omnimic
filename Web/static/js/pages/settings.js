// Profile, reading and account settings
import { state } from "../core/state.js";
import { esc, $, toast, act, on, render } from "../core/ui.js";
import { api, setAuth, needLogin } from "../core/api.js";

export async function settings() {
  if (needLogin()) return;
  const u = (await api("/api/me")).user;
  render(`
    <a href="#/me" class="muted">← back</a><h1>Settings</h1>
    <form id="pf" class="card">
      <h2>Profile</h2>
      <label>Display name</label><input name="display_name" value="${esc(u.display_name)}">
      <label>Bio</label><textarea name="bio" rows="3">${esc(u.bio)}</textarea>
      <div class="check" style="margin-top:12px"><input type="checkbox" name="is_private" ${u.is_private ? "checked" : ""}> Private profile (only your name is shown)</div>
      <h2 style="margin-top:22px">Reading</h2>
      <label>Preferred language — episodes open in this language when a translation exists</label>
      <select name="preferred_lang"><option value="">Always the original</option>${state.langs.map((l) => `<option value="${l.code}" ${l.code === u.preferred_lang ? "selected" : ""}>${esc(l.name)}</option>`).join("")}</select>
      <label>Timezone</label><input name="timezone" value="${esc(u.timezone)}">
      <h2 style="margin-top:22px">Account</h2>
      <label>Email (you can log in with it)</label><input name="email" type="email" value="${esc(u.email || "")}">
      <div class="row" style="align-items:flex-start">
        <div style="width:90px"><label>Code</label><input name="country_code" placeholder="+65" value="${esc(u.country_code || "")}"></div>
        <div style="flex:1"><label>Phone</label><input name="phone" inputmode="tel" value="${esc(u.phone || "")}"></div>
      </div>
      <div style="margin-top:18px"><button class="btn">Save</button></div>
    </form>
    <form id="pw" class="card" style="margin-top:16px">
      <h2>Change password</h2>
      <label>Current password</label><input name="current" type="password" autocomplete="current-password">
      <label>New password</label><input name="new" type="password" autocomplete="new-password">
      <div style="margin-top:14px"><button class="btn ghost">Change password</button></div>
    </form>
    <div class="card row spread" style="margin-top:16px">
      <div><h3>Deactivate account</h3><div class="muted">Hides your profile and comments. Log in again any time to come back.</div></div>
      <button class="btn danger small" id="deact">Deactivate</button>
    </div>
    <div style="margin:20px 0"><button class="btn ghost" id="logout">Log out</button></div>`);
  $("pf").onsubmit = act(async (ev) => {
    ev.preventDefault();
    const f = ev.target;
    await api("/api/me", { method: "PUT", body: { display_name: f.display_name.value, bio: f.bio.value, is_private: f.is_private.checked,
      preferred_lang: f.preferred_lang.value, timezone: f.timezone.value, email: f.email.value, country_code: f.country_code.value, phone: f.phone.value } });
    toast("Saved");
  });
  $("pw").onsubmit = act(async (ev) => {
    ev.preventDefault();
    await api("/api/me/password", { method: "POST", body: { current: ev.target.current.value, new: ev.target.new.value } });
    ev.target.reset(); toast("Password changed — other devices were logged out");
  });
  on("deact", async () => {
    if (!confirm("Deactivate your account?")) return;
    await api("/api/me/deactivate", { method: "POST" }); setAuth(null, null); location.hash = "#/";
  });
  on("logout", async () => { await api("/api/logout", { method: "POST" }).catch(() => {}); setAuth(null, null); location.hash = "#/"; });
}
