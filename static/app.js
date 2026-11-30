// Omnimics front end — plain JS, hash routing, no build step.
"use strict";

const $view = document.getElementById("view");
const state = { token: localStorage.getItem("om_token"), username: localStorage.getItem("om_user"), langs: [] };
const GENRES = ["fantasy", "romance", "action", "comedy", "drama", "slice of life", "horror", "sci-fi", "other"];

// ---------- helpers ----------
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const langName = (code) => (state.langs.find((l) => l.code === code) || { name: code }).name;

async function api(path, opts = {}) {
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

function toast(msg, bad = false) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 2600);
}

function setAuth(token, username) {
  state.token = token; state.username = username;
  token ? localStorage.setItem("om_token", token) : localStorage.removeItem("om_token");
  username ? localStorage.setItem("om_user", username) : localStorage.removeItem("om_user");
  renderTopRight();
}

function renderTopRight() {
  document.getElementById("top-right").innerHTML = state.username
    ? `<span class="muted">@${esc(state.username)}</span>`
    : `<a class="btn small" href="#/login">Log in</a>`;
}

function needLogin() {
  if (state.token) return false;
  location.hash = `#/login?next=${encodeURIComponent(location.hash)}`;
  return true;
}

const render = (html) => { $view.innerHTML = `<div class="fade-in">${html}</div>`; window.scrollTo(0, 0); };
const tile = (s) => `
  <a class="tile" href="#/series/${s.id}">
    <div class="cover" style="background-image:url('${esc(s.cover_url || "")}')"></div>
    <h3>${esc(s.title)}</h3>
    <div class="muted">${esc(s.creator)} · ${s.episode_count} ep</div>
    <div class="badges">
      ${s.parent_series_id ? `<span class="badge fan">fan work</span>` : ""}
      ${(s.translated_langs || "").split(",").filter(Boolean).map((l) => `<span class="badge">${esc(l)}</span>`).join("")}
    </div>
  </a>`;

// ---------- views ----------
const views = {
  async home(params) {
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
      </div>
      <div class="chips">
        <a class="chip ${!genre ? "on" : ""}" href="${link(kind, "")}">Any genre</a>
        ${GENRES.map((g) => `<a class="chip ${genre === g ? "on" : ""}" href="${link(kind, g)}">${g}</a>`).join("")}
      </div>
      ${list.length ? `<div class="grid">${list.map(tile).join("")}</div>` : `<div class="empty">Nothing here yet.</div>`}`);
    document.getElementById("search").onsubmit = (e) => {
      e.preventDefault();
      location.hash = `#/?kind=${kind}&genre=${encodeURIComponent(genre)}&q=${encodeURIComponent(e.target.q.value)}`;
    };
  },

  async series(params, id) {
    const s = await api(`/api/series/${id}`);
    render(`
      <div class="hero">
        <div class="cover" style="background-image:url('${esc(s.cover_url || "")}')"></div>
        <div class="stack">
          <div>
            <h1>${esc(s.title)}</h1>
            <div class="muted">by ${esc(s.creator)} · ${esc(s.genre)} · ${esc(s.status)} · original in ${esc(langName(s.original_lang))}</div>
            ${s.parent ? `<div class="muted">Fan work of <a href="#/series/${s.parent.id}">${esc(s.parent.title)}</a></div>` : ""}
          </div>
          <p>${esc(s.synopsis)}</p>
          <div class="row">
            ${s.episodes.length ? `<a class="btn" href="#/read/${s.episodes[0].id}">Read ep 1</a>` : ""}
            <button class="btn ghost" id="follow">${s.following ? "✓ Following" : "Follow"}</button>
            ${s.is_mine ? `<a class="btn ghost" href="#/create?series=${s.id}">＋ Episode</a>` : ""}
            ${!s.is_mine && s.allow_fan_works && !s.parent_series_id ? `<a class="btn ghost" href="#/create?fan_of=${s.id}">Make a fan work</a>` : ""}
          </div>
          <div class="muted">${s.followers} followers</div>
        </div>
      </div>
      <h2 style="margin-top:28px">Episodes</h2>
      <div class="card">
        ${s.episodes.length ? `<ul class="list">${s.episodes.map((e) => `
          <li><a class="item" href="#/read/${e.id}">#${e.number} · ${esc(e.title)}</a>
            <span class="badges">${(e.langs || "").split(",").filter(Boolean).map((l) => `<span class="badge">${esc(l)}</span>`).join("")}</span>
            <span class="muted">♥ ${e.likes}</span></li>`).join("")}</ul>` : `<div class="empty">No episodes yet.</div>`}
      </div>
      ${s.fan_works.length ? `<h2 style="margin-top:28px">Fan works</h2><div class="grid">${s.fan_works.map(tile).join("")}</div>` : ""}`);
    document.getElementById("follow").onclick = async (ev) => {
      if (needLogin()) return;
      const r = await api(`/api/series/${id}/follow`, { method: "POST" });
      ev.target.textContent = r.following ? "✓ Following" : "Follow";
    };
  },

  async read(params, id) {
    const lang = params.get("lang") || "";
    const e = await api(`/api/episodes/${id}?lang=${encodeURIComponent(lang)}`);
    const current = lang || e.original_lang;
    const wm = state.username ? `@${state.username} · omnimics` : "omnimics";
    const blocksFor = (pid) => e.blocks.filter((b) => b.page_id === pid);
    render(`
      <div class="reader-bar row spread">
        <a href="#/series/${e.series_id}" class="muted">← ${esc(e.series_title)}</a>
        <select id="lang">${e.available_langs.map((l) => `<option value="${esc(l)}" ${l === current ? "selected" : ""}>${esc(langName(l))}</option>`).join("")}</select>
      </div>
      <h2>#${e.number} · ${esc(e.title)}</h2>
      ${e.translator ? `<div class="credit">Translated by ${esc(e.translator)}</div>` : ""}
      <div class="strip" oncontextmenu="return false">
        ${e.pages.map((p) => `
          <div class="page">
            <img src="${esc(p.image_url)}" alt="Page ${p.position + 1}" loading="lazy" draggable="false">
            ${blocksFor(p.id).map((b) => `<div class="block" style="left:${b.x}%;top:${b.y}%;width:${b.w}%;height:${b.h}%;font-size:${b.font_size}px">${esc(b.text)}</div>`).join("")}
            <div class="watermark">${Array(24).fill(`<span>${esc(wm)}</span>`).join("")}</div>
          </div>`).join("")}
      </div>
      <div class="row spread" style="margin:18px 0">
        ${e.prev_id ? `<a class="btn ghost" href="#/read/${e.prev_id}${lang ? `?lang=${lang}` : ""}">← Prev</a>` : "<span></span>"}
        <button class="btn ghost" id="like">${e.liked ? "♥" : "♡"} ${e.likes}</button>
        ${e.next_id ? `<a class="btn" href="#/read/${e.next_id}${lang ? `?lang=${lang}` : ""}">Next →</a>` : "<span></span>"}
      </div>
      ${e.accept_translations ? `
      <div class="card row spread">
        <div><h3>Speak another language?</h3><div class="muted">Translate this episode. The creator approves it before readers see it.</div></div>
        <div class="row">
          <select id="tlang" style="width:auto">${state.langs.filter((l) => l.code !== e.original_lang).map((l) => `<option value="${l.code}">${esc(l.name)}</option>`).join("")}</select>
          <button class="btn" id="translate">Translate</button>
        </div>
      </div>` : ""}
      <h2 style="margin-top:26px">Comments</h2>
      <form id="cform" class="row"><input name="body" placeholder="Say something nice…" style="flex:1"><button class="btn">Post</button></form>
      <div id="comments"></div>`);

    document.getElementById("lang").onchange = (ev) => {
      location.hash = `#/read/${id}${ev.target.value !== e.original_lang ? `?lang=${ev.target.value}` : ""}`;
    };
    document.getElementById("like").onclick = async (ev) => {
      if (needLogin()) return;
      const r = await api(`/api/episodes/${id}/like`, { method: "POST" });
      e.likes += r.liked ? 1 : -1;
      ev.target.textContent = `${r.liked ? "♥" : "♡"} ${e.likes}`;
    };
    const tb = document.getElementById("translate");
    if (tb) tb.onclick = async () => {
      if (needLogin()) return;
      try {
        const t = await api(`/api/episodes/${id}/translations`, { method: "POST", body: { lang: document.getElementById("tlang").value } });
        location.hash = `#/translate/${t.id}`;
      } catch (err) { toast(err.message, true); }
    };
    const loadComments = async () => {
      const cs = await api(`/api/episodes/${id}/comments`);
      document.getElementById("comments").innerHTML = cs.length
        ? cs.map((c) => `<div class="comment"><b>${esc(c.display_name)}</b> <span class="muted">${esc(c.created_at)}</span><div>${esc(c.body)}</div></div>`).join("")
        : `<div class="empty">Be the first to comment.</div>`;
    };
    document.getElementById("cform").onsubmit = async (ev) => {
      ev.preventDefault();
      if (needLogin()) return;
      try { await api(`/api/episodes/${id}/comments`, { method: "POST", body: { body: ev.target.body.value } }); ev.target.reset(); loadComments(); }
      catch (err) { toast(err.message, true); }
    };
    loadComments();
  },

  // Draw a box over a speech bubble, type the translation. Positions are stored as % of the page.
  async translate(params, id) {
    if (needLogin()) return;
    const t = await api(`/api/translations/${id}`);
    let blocks = t.blocks.map((b) => ({ ...b }));
    const statusLine = `<span class="badge ${t.status}">${t.status}</span> ${t.review_note ? `<span class="muted">Note: ${esc(t.review_note)}</span>` : ""}`;
    render(`
      <a href="#/read/${t.episode_id}" class="muted">← back to episode</a>
      <h1>${t.can_review ? "Review" : "Translate"}: ${esc(t.episode_title)}</h1>
      <div class="muted">${esc(t.series_title)} → ${esc(langName(t.lang))}</div>
      <div style="margin:8px 0 14px">${statusLine}</div>
      ${t.can_edit ? `<p class="muted">Drag across a speech bubble to cover it, then type your translation. Tap × to remove a box.</p>` : ""}
      <div class="strip ${t.can_edit ? "editor" : ""}" id="strip">
        ${t.pages.map((p) => `<div class="page" data-page="${p.id}"><img src="${esc(p.image_url)}" alt="" draggable="false"></div>`).join("")}
      </div>
      <div class="sticky-actions"><div class="card row spread">
        ${t.can_edit ? `<span class="muted" id="count"></span><div class="row"><button class="btn ghost" id="save">Save draft</button><button class="btn" id="submit">Submit for review</button></div>` : ""}
        ${t.can_review ? `<input id="note" placeholder="Note to translator (optional)" style="flex:1"><div class="row"><button class="btn danger" id="reject">Reject</button><button class="btn" id="approve">Approve</button></div>` : ""}
        ${!t.can_edit && !t.can_review ? `<span class="muted">Read-only — ${t.status === "submitted" ? "waiting for the creator's review." : "this translation is " + t.status + "."}</span>` : ""}
      </div></div>`);

    const strip = document.getElementById("strip");
    const draw = () => {
      strip.querySelectorAll(".block").forEach((n) => n.remove());
      blocks.forEach((b, i) => {
        const page = strip.querySelector(`[data-page="${b.page_id}"]`);
        if (!page) return;
        const el = document.createElement("div");
        el.className = "block";
        Object.assign(el.style, { left: b.x + "%", top: b.y + "%", width: b.w + "%", height: b.h + "%", fontSize: (b.font_size || 14) + "px" });
        if (t.can_edit) {
          el.innerHTML = `<textarea placeholder="Translation…">${esc(b.text)}</textarea><button class="x" title="Remove">×</button>`;
          el.querySelector("textarea").oninput = (ev) => (b.text = ev.target.value);
          el.querySelector(".x").onclick = () => { blocks.splice(i, 1); draw(); };
          el.addEventListener("pointerdown", (ev) => ev.stopPropagation());
        } else el.textContent = b.text;
        page.appendChild(el);
      });
      const c = document.getElementById("count");
      if (c) c.textContent = `${blocks.length} text box${blocks.length === 1 ? "" : "es"}`;
    };
    draw();

    if (t.can_edit) {
      strip.querySelectorAll(".page").forEach((page) => {
        let start = null, ghost = null;
        const pct = (ev) => {
          const r = page.getBoundingClientRect();
          return { x: ((ev.clientX - r.left) / r.width) * 100, y: ((ev.clientY - r.top) / r.height) * 100 };
        };
        page.addEventListener("pointerdown", (ev) => {
          start = pct(ev); page.setPointerCapture(ev.pointerId);
          ghost = document.createElement("div"); ghost.className = "drawing"; page.appendChild(ghost);
        });
        page.addEventListener("pointermove", (ev) => {
          if (!start) return;
          const p = pct(ev);
          Object.assign(ghost.style, { left: Math.min(start.x, p.x) + "%", top: Math.min(start.y, p.y) + "%", width: Math.abs(p.x - start.x) + "%", height: Math.abs(p.y - start.y) + "%" });
        });
        page.addEventListener("pointerup", (ev) => {
          if (!start) return;
          const p = pct(ev); ghost.remove();
          const box = { page_id: +page.dataset.page, x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), w: Math.abs(p.x - start.x), h: Math.abs(p.y - start.y), text: "", font_size: 16 };
          start = null;
          if (box.w < 4 || box.h < 2) return; // ignore taps
          blocks.push(box); draw();
          strip.querySelectorAll(".block textarea")[blocks.length - 1]?.focus();
        });
      });
      const save = async () => {
        const r = await api(`/api/translations/${id}/blocks`, { method: "PUT", body: { blocks } });
        return r.saved;
      };
      document.getElementById("save").onclick = async () => {
        try { { const n = await save(); toast(`Saved ${n} box${n === 1 ? "" : "es"}`); }; } catch (err) { toast(err.message, true); }
      };
      document.getElementById("submit").onclick = async () => {
        try { await save(); await api(`/api/translations/${id}/submit`, { method: "POST" }); toast("Sent to the creator for review"); route(); }
        catch (err) { toast(err.message, true); }
      };
    }
    if (t.can_review) {
      const review = async (approve) => {
        try {
          await api(`/api/translations/${id}/review`, { method: "POST", body: { approve, note: document.getElementById("note").value } });
          toast(approve ? "Approved — readers can see it now" : "Sent back to the translator"); route();
        } catch (err) { toast(err.message, true); }
      };
      document.getElementById("approve").onclick = () => review(true);
      document.getElementById("reject").onclick = () => review(false);
    }
  },

  async create(params) {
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
      document.getElementById("ep").onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData();
        fd.append("title", ev.target.title.value);
        [...ev.target.pages.files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })).forEach((f) => fd.append("pages", f));
        try { const r = await api(`/api/series/${sid}/episodes`, { method: "POST", body: fd }); toast("Published!"); location.hash = `#/read/${r.id}`; }
        catch (err) { toast(err.message, true); }
      };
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
        <div style="margin-top:18px"><button class="btn">Create</button></div>
      </form>`);
    document.getElementById("sf").onsubmit = async (ev) => {
      ev.preventDefault();
      const f = ev.target;
      try {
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
      } catch (err) { toast(err.message, true); }
    };
  },

  async library() {
    if (needLogin()) return;
    const m = await api("/api/me");
    render(`<h1>Library</h1>${m.following.length
      ? `<div class="grid">${m.following.map((s) => tile({ ...s, creator: "", episode_count: "·" })).join("")}</div>`
      : `<div class="empty">Follow a series and it shows up here.</div>`}`);
  },

  async me() {
    if (needLogin()) return;
    const m = await api("/api/me");
    const tr = (t, href) => `<li><a class="item" href="${href}">${esc(t.series_title)} #${t.number} → ${esc(langName(t.lang))}${t.translator ? ` <span class="muted">by ${esc(t.translator)}</span>` : ""}</a><span class="badge ${t.status}">${t.status}</span></li>`;
    render(`
      <div class="row spread"><h1>${esc(m.user.display_name)}</h1><button class="btn ghost small" id="logout">Log out</button></div>
      <h2 style="margin-top:20px">Waiting for your review</h2>
      <div class="card">${m.to_review.length ? `<ul class="list">${m.to_review.map((t) => tr(t, `#/translate/${t.id}`)).join("")}</ul>` : `<div class="muted">No translations waiting.</div>`}</div>
      <h2 style="margin-top:20px">My series</h2>
      ${m.my_series.length ? `<div class="grid">${m.my_series.map((s) => tile({ ...s, creator: "you", episode_count: "·" })).join("")}</div>` : `<div class="card muted">You haven't started a series. <a href="#/create">Start one</a>.</div>`}
      <h2 style="margin-top:20px">My translations</h2>
      <div class="card">${m.my_translations.length ? `<ul class="list">${m.my_translations.map((t) => tr(t, `#/translate/${t.id}`)).join("")}</ul>` : `<div class="muted">Open any episode and tap Translate.</div>`}</div>`);
    document.getElementById("logout").onclick = async () => { await api("/api/logout", { method: "POST" }).catch(() => {}); setAuth(null, null); location.hash = "#/"; };
  },

  async login(params) {
    const next = params.get("next") || "#/";
    render(`
      <div class="card" style="max-width:420px;margin:30px auto">
        <h1>Welcome to Omnimics</h1>
        <p class="muted">Demo accounts: <b>aria</b> (creator), <b>kai</b> (translator), <b>demo</b> (reader). Password: <b>omnimics</b></p>
        <form id="lf">
          <label>Username</label><input name="username" autocomplete="username" required>
          <label>Password</label><input name="password" type="password" autocomplete="current-password" required>
          <div class="row" style="margin-top:18px"><button class="btn" name="mode" value="login">Log in</button><button class="btn ghost" name="mode" value="register">Create account</button></div>
        </form>
      </div>`);
    document.getElementById("lf").onsubmit = async (ev) => {
      ev.preventDefault();
      const mode = ev.submitter?.value || "login";
      try {
        const r = await api(`/api/${mode}`, { method: "POST", body: { username: ev.target.username.value, password: ev.target.password.value } });
        setAuth(r.token, r.username); toast(mode === "register" ? "Account created" : "Welcome back");
        location.hash = next;
      } catch (err) { toast(err.message, true); }
    };
  },
};

// ---------- router ----------
async function route() {
  const [path, qs] = (location.hash.slice(1) || "/").split("?");
  const parts = path.split("/").filter(Boolean);
  const name = parts[0] || "home";
  const params = new URLSearchParams(qs || "");
  document.querySelectorAll(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === name));
  try {
    await (views[name] || views.home)(params, parts[1]);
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
