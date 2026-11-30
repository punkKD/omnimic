// Omnimics front end — plain JS, hash routing, no build step.
"use strict";

const $view = document.getElementById("view");
const state = { token: localStorage.getItem("om_token"), username: localStorage.getItem("om_user"), langs: [] };
const GENRES = ["fantasy", "romance", "action", "comedy", "drama", "slice of life", "horror", "sci-fi", "other"];
const STAGE_INFO = {
  clean: { label: "Clean", tip: "Optional. Upload text-free versions of the pages, or skip — the text boxes cover the bubbles anyway." },
  translate: { label: "Translate", tip: "Drag across each speech bubble to cover it, then type the translation." },
  typeset: { label: "Typeset", tip: "Make it look right: resize boxes (delete and redraw) and use A− / A+ so the text fits." },
  proofread: { label: "Proofread", tip: "Read every box. Fix spelling, grammar and tone." },
  qc: { label: "Quality check", tip: "Final look as a reader would see it. Pass it, or send it back to an earlier stage." },
};

// ---------- helpers ----------
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const langName = (code) => (state.langs.find((l) => l.code === code) || { name: code }).name;
const $ = (id) => document.getElementById(id);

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
  const t = $("toast");
  t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 2600);
}

// Wrap a click handler: shows errors as a toast instead of failing silently.
const act = (fn) => async (ev) => { try { await fn(ev); } catch (err) { toast(err.message, true); } };
const on = (id, fn) => { const el = $(id); if (el) el.onclick = act(fn); };

function setAuth(token, username) {
  state.token = token; state.username = username;
  token ? localStorage.setItem("om_token", token) : localStorage.removeItem("om_token");
  username ? localStorage.setItem("om_user", username) : localStorage.removeItem("om_user");
  renderTopRight();
}

function renderTopRight() {
  $("top-right").innerHTML = state.username
    ? `<a class="muted" href="#/user/${esc(state.username)}">@${esc(state.username)}</a>`
    : `<a class="btn small" href="#/login">Log in</a>`;
}

function needLogin() {
  if (state.token) return false;
  location.hash = `#/login?next=${encodeURIComponent(location.hash)}`;
  return true;
}

const render = (html) => { $view.innerHTML = `<div class="fade-in">${html}</div>`; window.scrollTo(0, 0); };
const statusBadge = (s) => (s && s !== "ongoing" ? `<span class="badge st-${esc(s)}">${esc(s)}</span>` : "");
const langBadges = (csv) => (csv || "").split(",").filter(Boolean).map((l) => `<span class="badge">${esc(l)}</span>`).join("");
const userLink = (username, name) => `<a href="#/user/${esc(username)}">${esc(name || username)}</a>`;
const tile = (s) => `
  <a class="tile" href="#/series/${s.id}">
    <div class="cover" style="background-image:url('${esc(s.cover_url || "")}')"></div>
    <h3>${esc(s.title)}</h3>
    <div class="muted">${esc(s.creator || "")}${s.episode_count !== undefined ? ` · ${s.episode_count} ep` : ""}</div>
    <div class="badges">${s.parent_series_id ? `<span class="badge fan">fan work</span>` : ""}${statusBadge(s.status)}${langBadges(s.translated_langs)}</div>
  </a>`;
const creditLine = (credits) => {
  const by = {};
  credits.forEach((c) => (by[c.role] = by[c.role] || []).push(userLink(c.username, c.display_name)));
  const label = { author: "Story", artist: "Art", publisher: "Publisher" };
  return Object.entries(by).map(([r, names]) => `${label[r]}: ${names.join(", ")}`).join(" · ");
};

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
        <a class="chip" href="#/teams">Translation teams</a>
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
  },

  async series(params, id) {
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
      toast("Saved"); route();
    });
    on("addCredit", async () => {
      await api(`/api/series/${id}/credits`, { method: "POST", body: { username: $("cuser").value, role: $("crole").value } });
      toast("Credit added"); route();
    });
    document.querySelectorAll("[data-uncredit]").forEach((b) => (b.onclick = act(async () => {
      const [user_id, role] = b.dataset.uncredit.split("|");
      await api(`/api/series/${id}/credits`, { method: "DELETE", body: { user_id: +user_id, role } });
      route();
    })));
    on("modSeries", async () => {
      await api(`/api/mod/series/${id}`, { method: "POST", body: { remove: s.status !== "removed" } });
      toast(s.status === "removed" ? "Restored" : "Removed"); route();
    });
  },

  async read(params, id) {
    const e = await api(`/api/episodes/${id}${params.get("lang") ? `?lang=${encodeURIComponent(params.get("lang"))}` : ""}`);
    const langQ = `?lang=${encodeURIComponent(e.lang)}`;
    const wm = state.username ? `@${state.username} · omnimics` : "omnimics";
    const blocksFor = (pid) => e.blocks.filter((b) => b.page_id === pid);
    render(`
      <div class="reader-bar row spread">
        <a href="#/series/${e.series_id}" class="muted">← ${esc(e.series_title)}</a>
        <select id="lang">${e.available_langs.map((l) => `<option value="${esc(l)}" ${l === e.lang ? "selected" : ""}>${esc(langName(l))}</option>`).join("")}</select>
      </div>
      <h2>#${e.number} · ${esc(e.title)}</h2>
      ${e.translator ? `<div class="credit">Translated by ${esc(e.team || e.translator)}</div>` : ""}
      <div class="strip" oncontextmenu="return false">
        ${e.pages.map((p) => `
          <div class="page">
            <img src="${esc(p.image_url)}" alt="Page ${p.position + 1}" loading="lazy" draggable="false">
            ${blocksFor(p.id).map((b) => `<div class="block" style="left:${b.x}%;top:${b.y}%;width:${b.w}%;height:${b.h}%;font-size:${b.font_size}px">${esc(b.text)}</div>`).join("")}
            <div class="watermark">${Array(24).fill(`<span>${esc(wm)}</span>`).join("")}</div>
          </div>`).join("")}
      </div>
      <div class="row spread" style="margin:18px 0">
        ${e.prev_id ? `<a class="btn ghost" href="#/read/${e.prev_id}${langQ}">← Prev</a>` : "<span></span>"}
        <button class="btn ghost" id="like">${e.liked ? "♥" : "♡"} ${e.likes}</button>
        ${e.next_id ? `<a class="btn" href="#/read/${e.next_id}${langQ}">Next →</a>` : "<span></span>"}
      </div>
      ${e.accept_translations ? `
      <div class="card stack">
        <div><h3>Speak another language?</h3><div class="muted">Start a translation — solo or with your team. It goes clean → translate → typeset → proofread → QC, then the creator approves it.</div></div>
        <div class="row">
          <select id="tlang" style="width:auto">${state.langs.filter((l) => l.code !== e.original_lang).map((l) => `<option value="${l.code}">${esc(l.name)}</option>`).join("")}</select>
          ${e.my_teams.length ? `<select id="tteam" style="width:auto"><option value="">Solo</option>${e.my_teams.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("")}</select>` : ""}
          <button class="btn" id="translate">Translate</button>
        </div>
      </div>` : ""}
      <h2 style="margin-top:26px">Comments</h2>
      <form id="cform" class="row"><input name="body" placeholder="Say something nice…" style="flex:1"><button class="btn">Post</button></form>
      <div id="comments"></div>`);

    $("lang").onchange = (ev) => (location.hash = `#/read/${id}?lang=${ev.target.value}`);
    on("like", async (ev) => {
      if (needLogin()) return;
      const r = await api(`/api/episodes/${id}/like`, { method: "POST" });
      e.likes += r.liked ? 1 : -1;
      ev.target.textContent = `${r.liked ? "♥" : "♡"} ${e.likes}`;
    });
    on("translate", async () => {
      if (needLogin()) return;
      const t = await api(`/api/episodes/${id}/translations`, { method: "POST", body: { lang: $("tlang").value, team_id: $("tteam") ? +$("tteam").value || null : null } });
      location.hash = `#/translate/${t.id}`;
    });
    const loadComments = async () => {
      const cs = await api(`/api/episodes/${id}/comments`);
      $("comments").innerHTML = cs.length
        ? cs.map((c) => `<div class="comment"><div class="row spread"><span><b>${userLink(c.username, c.display_name)}</b> <span class="muted">${esc(c.created_at)}</span></span>${c.can_delete ? `<button class="btn ghost small" data-del="${c.id}">Delete</button>` : ""}</div><div>${esc(c.body)}</div></div>`).join("")
        : `<div class="empty">Be the first to comment.</div>`;
      document.querySelectorAll("[data-del]").forEach((b) => (b.onclick = act(async () => { await api(`/api/comments/${b.dataset.del}`, { method: "DELETE" }); loadComments(); })));
    };
    $("cform").onsubmit = act(async (ev) => {
      ev.preventDefault();
      if (needLogin()) return;
      await api(`/api/episodes/${id}/comments`, { method: "POST", body: { body: ev.target.body.value } });
      ev.target.reset(); loadComments();
    });
    loadComments();
  },

  // The translation pipeline: one stage at a time, each with an assignee.
  async translate(params, id) {
    if (needLogin()) return;
    const t = await api(`/api/translations/${id}`);
    const open = t.status === "draft" || t.status === "rejected";
    const blockStage = ["translate", "typeset", "proofread"].includes(t.stage);
    const editing = open && t.can_work && blockStage;
    let blocks = t.blocks.map((b) => ({ ...b }));
    const curIdx = t.stages.indexOf(t.stage);

    const stepper = t.tasks.map((k, i) => {
      const done = t.status === "submitted" || t.status === "approved" || (open ? i < curIdx : true);
      const cls = done ? "done" : open && i === curIdx ? "current" : "";
      const who = k.done_by_name && done ? `${k.skipped ? "skipped" : esc(k.done_by_name)}` : k.assignee_name ? esc(k.assignee_name) : "unassigned";
      const assign = t.can_assign && !done
        ? `<select data-assign="${k.stage}" class="mini">${t.crew.map((u) => `<option value="${u.id}" ${u.id === k.assignee_id ? "selected" : ""}>${esc(u.display_name)}</option>`).join("")}</select>`
        : `<div class="muted small">${who}</div>`;
      return `<div class="step ${cls}"><div class="dot">${done ? "✓" : i + 1}</div><div><b>${STAGE_INFO[k.stage].label}</b>${assign}</div></div>`;
    }).join("");

    let panel = "";
    if (t.status === "submitted") panel = t.can_review
      ? `<input id="note" placeholder="Note to the translators (optional)" style="flex:1"><div class="row"><button class="btn danger" id="reject">Send back</button><button class="btn" id="approve">Approve</button></div>`
      : `<span class="muted">Waiting for the creator's review.</span>`;
    else if (t.status === "approved") panel = `<span class="muted">Approved — readers can choose ${esc(langName(t.lang))} now.</span> <a href="#/read/${t.episode_id}?lang=${t.lang}">Read it</a>`;
    else if (!t.can_work) panel = `<span class="muted">It's ${esc(t.tasks[curIdx].assignee_name || "someone else")}'s turn (${STAGE_INFO[t.stage].label}).</span>`;
    else if (t.stage === "clean") panel = `<span class="muted">${t.pages.filter((p) => p.cleaned_url).length}/${t.pages.length} pages cleaned</span><div class="row"><button class="btn ghost" id="skip">Skip cleaning</button><button class="btn" id="advance">Cleaning done</button></div>`;
    else if (blockStage) panel = `<span class="muted" id="count"></span><div class="row"><button class="btn ghost" id="save">Save</button><button class="btn" id="advance">${STAGE_INFO[t.stage].label} done →</button></div>`;
    else if (t.stage === "qc") panel = `<div class="row"><select id="backTo" style="width:auto">${t.stages.slice(0, curIdx).map((s) => `<option value="${s}">${STAGE_INFO[s].label}</option>`).join("")}</select><button class="btn ghost" id="sendBack">Send back</button></div><button class="btn" id="advance">Pass QC &amp; submit</button>`;

    render(`
      <a href="#/read/${t.episode_id}" class="muted">← back to episode</a>
      <h1>${esc(t.series_title)} #${t.number} → ${esc(langName(t.lang))}</h1>
      <div class="muted">${t.team_name ? `Team ${esc(t.team_name)}` : "Solo translation"} · <span class="badge ${t.status}">${t.status}</span></div>
      ${t.review_note && t.status === "rejected" ? `<div class="card warn-card" style="margin-top:12px">Creator's note: ${esc(t.review_note)}</div>` : ""}
      <div class="stepper">${stepper}</div>
      ${open && t.can_work ? `<p class="muted">${STAGE_INFO[t.stage].tip}</p>` : ""}
      <div class="strip ${editing ? "editor" : ""}" id="strip">
        ${t.pages.map((p) => `<div class="page" data-page="${p.id}"><img src="${esc(p.image_url)}" alt="" draggable="false">
          ${open && t.can_work && t.stage === "clean" ? `<label class="clean-upload">${p.cleaned_url ? "✓ Cleaned — replace" : "Upload cleaned page"}<input type="file" accept="image/*" data-clean="${p.id}" hidden></label>` : ""}
        </div>`).join("")}
      </div>
      <div class="sticky-actions"><div class="card row spread">${panel}</div></div>`);

    document.querySelector(".step.current")?.scrollIntoView({ inline: "center", block: "nearest" });
    // Stage assignment (lead / team owner)
    document.querySelectorAll("[data-assign]").forEach((sel) => (sel.onchange = act(async () => {
      await api(`/api/translations/${id}/tasks/${sel.dataset.assign}`, { method: "PUT", body: { user_id: +sel.value } });
      toast("Assigned"); route();
    })));
    // Cleaned page uploads
    document.querySelectorAll("[data-clean]").forEach((inp) => (inp.onchange = act(async () => {
      const fd = new FormData(); fd.append("file", inp.files[0]);
      await api(`/api/translations/${id}/pages/${inp.dataset.clean}`, { method: "POST", body: fd });
      toast("Cleaned page saved"); route();
    })));

    // Text boxes
    const strip = $("strip");
    const draw = () => {
      if (t.stage === "clean") return;
      strip.querySelectorAll(".block").forEach((n) => n.remove());
      blocks.forEach((b, i) => {
        const page = strip.querySelector(`[data-page="${b.page_id}"]`);
        if (!page) return;
        const el = document.createElement("div");
        el.className = "block";
        Object.assign(el.style, { left: b.x + "%", top: b.y + "%", width: b.w + "%", height: b.h + "%", fontSize: (b.font_size || 14) + "px" });
        if (editing) {
          el.innerHTML = `<textarea placeholder="Translation…" style="font-size:${b.font_size || 14}px">${esc(b.text)}</textarea>
            <button class="x" title="Remove">×</button>
            <div class="sizer"><button data-d="-1">A−</button><button data-d="1">A+</button></div>`;
          el.querySelector("textarea").oninput = (ev) => (b.text = ev.target.value);
          el.querySelector(".x").onclick = () => { blocks.splice(i, 1); draw(); };
          el.querySelectorAll("[data-d]").forEach((btn) => (btn.onclick = () => {
            b.font_size = Math.max(8, Math.min(48, (b.font_size || 14) + 2 * +btn.dataset.d));
            el.style.fontSize = el.querySelector("textarea").style.fontSize = b.font_size + "px";
          }));
          el.addEventListener("pointerdown", (ev) => ev.stopPropagation());
        } else el.textContent = b.text;
        page.appendChild(el);
      });
      const c = $("count");
      if (c) c.textContent = `${blocks.length} text box${blocks.length === 1 ? "" : "es"}`;
    };
    draw();

    if (editing) {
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
    }
    const save = () => api(`/api/translations/${id}/blocks`, { method: "PUT", body: { blocks } });
    on("save", async () => { const r = await save(); toast(`Saved ${r.saved} box${r.saved === 1 ? "" : "es"}`); });
    on("advance", async () => {
      if (editing) await save();
      const r = await api(`/api/translations/${id}/advance`, { method: "POST", body: {} });
      toast(r.status === "submitted" ? "Submitted to the creator" : `On to ${STAGE_INFO[r.stage].label}`); route();
    });
    on("skip", async () => { await api(`/api/translations/${id}/advance`, { method: "POST", body: { skip: true } }); route(); });
    on("sendBack", async () => {
      const r = await api(`/api/translations/${id}/send-back`, { method: "POST", body: { stage: $("backTo").value } });
      toast(`Sent back to ${STAGE_INFO[r.stage].label}`); route();
    });
    const review = (approve) => async () => {
      await api(`/api/translations/${id}/review`, { method: "POST", body: { approve, note: $("note").value } });
      toast(approve ? "Approved — readers can see it now" : "Sent back for proofreading"); route();
    };
    on("approve", review(true));
    on("reject", review(false));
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
  },

  async library() {
    if (needLogin()) return;
    const m = await api("/api/me");
    render(`<h1>Library</h1>${m.following.length
      ? `<div class="grid">${m.following.map(tile).join("")}</div>`
      : `<div class="empty">Follow a series and it shows up here.</div>`}`);
  },

  async me() {
    if (needLogin()) return;
    const m = await api("/api/me");
    const u = m.user;
    const tr = (t, extra = "") => `<li><a class="item" href="#/translate/${t.id}">${esc(t.series_title)} #${t.number} → ${esc(langName(t.lang))}${extra}</a><span class="row">${["draft", "rejected"].includes(t.status) ? `<span class="badge">${STAGE_INFO[t.stage].label}</span>` : ""}<span class="badge ${t.status}">${t.status}</span></span></li>`;
    render(`
      <div class="row spread"><div><h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)}${u.site_role !== "reader" ? ` · <span class="badge">${u.site_role}</span>` : ""}</div></div>
        <div class="row"><a class="btn ghost small" href="#/settings">Settings</a>${u.site_role !== "reader" ? `<a class="btn ghost small" href="#/mod">Moderation</a>` : ""}</div></div>

      <h2 style="margin-top:20px">Your turn</h2>
      <div class="card">${m.my_tasks.length ? `<ul class="list">${m.my_tasks.map((t) => tr(t)).join("")}</ul>` : `<div class="muted">No translation stages waiting on you.</div>`}</div>
      <h2 style="margin-top:20px">Waiting for your review</h2>
      <div class="card">${m.to_review.length ? `<ul class="list">${m.to_review.map((t) => tr(t, ` <span class="muted">by ${esc(t.translator)}</span>`)).join("")}</ul>` : `<div class="muted">No translations waiting.</div>`}</div>
      <h2 style="margin-top:20px">My series</h2>
      ${m.my_series.length ? `<div class="grid">${m.my_series.map(tile).join("")}</div>` : `<div class="card muted">You haven't started a series. <a href="#/create">Start one</a>.</div>`}
      <h2 style="margin-top:20px">Translations</h2>
      <div class="card">${m.my_translations.length ? `<ul class="list">${m.my_translations.map((t) => tr(t, t.team_name ? ` <span class="muted">· ${esc(t.team_name)}</span>` : "")).join("")}</ul>` : `<div class="muted">Open any episode and tap Translate.</div>`}</div>
      <h2 style="margin-top:20px">Teams</h2>
      <div class="card">${m.teams.length ? `<ul class="list">${m.teams.map((t) => `<li><a class="item" href="#/team/${t.id}">${esc(t.name)}</a><span class="badge">${t.role}</span></li>`).join("")}</ul>` : `<div class="muted">Not in a team yet.</div>`}
        <div style="margin-top:10px"><a class="btn ghost small" href="#/teams">Browse or start a team</a></div></div>`);
  },

  async settings() {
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
  },

  async user(params, username) {
    const u = await api(`/api/users/${encodeURIComponent(username)}`);
    if (u.private) return render(`<h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)} · this profile is private.</div>`);
    render(`
      <h1>${esc(u.display_name)}</h1><div class="muted">@${esc(u.username)} · joined ${esc(u.created_at.slice(0, 10))}</div>
      ${u.bio ? `<p>${esc(u.bio)}</p>` : ""}
      <div class="muted">${u.translations_approved} approved translation${u.translations_approved === 1 ? "" : "s"}</div>
      ${u.teams.length ? `<div class="row" style="margin-top:10px">${u.teams.map((t) => `<a class="chip" href="#/team/${t.id}">${esc(t.name)}</a>`).join("")}</div>` : ""}
      ${u.credits.length ? `<h2 style="margin-top:22px">Works</h2><div class="grid">${u.credits.map((c) => tile({ ...c, creator: c.role })).join("")}</div>` : ""}`);
  },

  async teams() {
    const ts = await api("/api/teams");
    render(`
      <h1>Translation teams</h1>
      <p class="muted">Groups that clean, translate, typeset, proofread and QC together.</p>
      <div class="card">${ts.length ? `<ul class="list">${ts.map((t) => `<li><a class="item" href="#/team/${t.id}"><b>${esc(t.name)}</b><div class="muted">${esc(t.description)}</div></a><span class="muted">${t.members} members · ${t.approved} done</span></li>`).join("")}</ul>` : `<div class="muted">No teams yet.</div>`}</div>
      <form id="tf" class="card" style="margin-top:16px">
        <h2>Start a team</h2>
        <label>Name</label><input name="name" required>
        <label>Description</label><input name="description" placeholder="What do you translate?">
        <label>Website (optional)</label><input name="website" type="url">
        <div style="margin-top:14px"><button class="btn">Create team</button></div>
      </form>`);
    $("tf").onsubmit = act(async (ev) => {
      ev.preventDefault();
      if (needLogin()) return;
      const f = ev.target;
      const r = await api("/api/teams", { method: "POST", body: { name: f.name.value, description: f.description.value, website: f.website.value } });
      location.hash = `#/team/${r.id}`;
    });
  },

  async team(params, id) {
    const t = await api(`/api/teams/${id}`);
    render(`
      <a href="#/teams" class="muted">← teams</a>
      <h1>${esc(t.name)}</h1>
      <div class="muted">${esc(t.description)}${t.website ? ` · <a href="${esc(t.website)}" target="_blank" rel="noopener">website</a>` : ""}</div>
      <h2 style="margin-top:22px">Members</h2>
      <div class="card"><ul class="list">${t.members.map((m) => `<li><a class="item" href="#/user/${esc(m.username)}">${esc(m.display_name)} <span class="muted">@${esc(m.username)}</span></a>
        <span class="row"><span class="badge">${m.role}</span>${m.role !== "owner" && (t.my_role === "owner" || m.username === state.username) ? `<button class="btn ghost small" data-rm="${m.id}">${m.username === state.username ? "Leave" : "Remove"}</button>` : ""}</span></li>`).join("")}</ul>
        ${t.my_role === "owner" ? `<div class="row" style="margin-top:10px"><input id="newMember" placeholder="username to add" style="flex:1"><button class="btn small" id="addMember">Add</button></div>` : ""}
      </div>
      <h2 style="margin-top:22px">Work</h2>
      <div class="card">${t.translations.length ? `<ul class="list">${t.translations.map((x) => `<li><a class="item" href="${t.my_role ? `#/translate/${x.id}` : `#/read/${x.episode_id}?lang=${x.lang}`}">${esc(x.series_title)} #${x.number} → ${esc(langName(x.lang))}</a><span class="row">${["draft", "rejected"].includes(x.status) ? `<span class="badge">${STAGE_INFO[x.stage].label}</span>` : ""}<span class="badge ${x.status}">${x.status}</span></span></li>`).join("")}</ul>` : `<div class="muted">No translations yet.</div>`}</div>`);
    on("addMember", async () => { await api(`/api/teams/${id}/members`, { method: "POST", body: { username: $("newMember").value } }); toast("Added"); route(); });
    document.querySelectorAll("[data-rm]").forEach((b) => (b.onclick = act(async () => { await api(`/api/teams/${id}/members/${b.dataset.rm}`, { method: "DELETE" }); route(); })));
  },

  async mod(params) {
    if (needLogin()) return;
    const me = (await api("/api/me")).user;
    const q = params.get("q") || "";
    const [users, logs] = await Promise.all([api(`/api/mod/users?q=${encodeURIComponent(q)}`), api("/api/mod/logs")]);
    const isAdmin = me.site_role === "admin";
    const statuses = ["active", "suspended", ...(isAdmin ? ["banned"] : [])];
    render(`
      <h1>Moderation</h1>
      <form id="us"><input name="q" placeholder="Search username or email…" value="${esc(q)}"></form>
      <div class="card" style="margin-top:12px"><ul class="list">${users.map((u) => `
        <li><a class="item" href="#/user/${esc(u.username)}">${esc(u.display_name)} <span class="muted">@${esc(u.username)}</span></a>
          ${u.id === me.id ? `<span class="badge">you</span>` : `<span class="row">
            ${isAdmin ? `<select class="mini" data-role="${u.id}">${["reader", "moderator", "admin"].map((r) => `<option ${r === u.site_role ? "selected" : ""}>${r}</option>`).join("")}</select>` : `<span class="badge">${u.site_role}</span>`}
            <select class="mini" data-status="${u.id}">${[...new Set([u.account_status, ...statuses])].map((s) => `<option ${s === u.account_status ? "selected" : ""}>${s}</option>`).join("")}</select></span>`}</li>`).join("")}</ul></div>
      <h2 style="margin-top:22px">Recent activity</h2>
      <div class="card log">${logs.map((l) => `<div><span class="muted">${esc(l.created_at)}</span> <b>${esc(l.event_type)}</b> ${esc(l.username || "—")} <span class="muted">${esc(l.details)}</span></div>`).join("")}</div>`);
    $("us").onsubmit = (ev) => { ev.preventDefault(); location.hash = `#/mod?q=${encodeURIComponent(ev.target.q.value)}`; };
    document.querySelectorAll("[data-status]").forEach((s) => (s.onchange = act(async () => { await api(`/api/mod/users/${s.dataset.status}`, { method: "POST", body: { account_status: s.value } }); toast("Updated"); route(); })));
    document.querySelectorAll("[data-role]").forEach((s) => (s.onchange = act(async () => { await api(`/api/mod/users/${s.dataset.role}`, { method: "POST", body: { site_role: s.value } }); toast("Role changed"); route(); })));
  },

  async login(params) {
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
  },
};

// ---------- router ----------
async function route() {
  const [path, qs] = (location.hash.slice(1) || "/").split("?");
  const parts = path.split("/").filter(Boolean);
  const name = parts[0] || "home";
  const params = new URLSearchParams(qs || "");
  const tabOf = { settings: "me", mod: "me", team: "me", teams: "home", user: "", translate: "me" };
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
