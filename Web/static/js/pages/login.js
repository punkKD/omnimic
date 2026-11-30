// Log in or create an account
import { $, toast, act, render } from "../core/ui.js";
import { api, setAuth } from "../core/api.js";

export async function login(params) {
  const next = params.get("next") || "#/";
  render(`
    <div class="card" style="max-width:420px;margin:30px auto">
      <h1>Welcome to Omnimics</h1>
      <p class="muted">Demo accounts: <b>aria</b> (creator), <b>kai</b> (team owner), <b>mei</b> (proofreader), <b>demo</b> (reader, prefers Chinese), <b>admin</b>. Password: <b>omnimics</b></p>
      <form id="lf">
        <label>Username or email</label><input name="username" autocomplete="username" required>
        <label>Password</label><input name="password" type="password" autocomplete="current-password" required>
        <div class="row" style="margin-top:18px"><button class="btn" name="mode" value="login">Log in</button><button class="btn ghost" name="mode" value="register">Create account</button></div>
      </form>
    </div>`);
  $("lf").onsubmit = act(async (ev) => {
    ev.preventDefault();
    const mode = ev.submitter?.value || "login";
    const r = await api(`/api/${mode}`, { method: "POST", body: { username: ev.target.username.value, password: ev.target.password.value } });
    setAuth(r.token, r.username); toast(mode === "register" ? "Account created" : "Welcome back");
    location.hash = next;
  });
}
