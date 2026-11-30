// The reader: pages in your language, ratings, likes, comments
import { state } from "../core/state.js";
import { RATING_TAGS } from "../core/constants.js";
import { esc, langName, $, toast, act, on, render, userLink } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";
import { progressLine } from "../components/translations_panel.js";

export async function read(params, id) {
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
    ${e.translation_id ? `
    <div class="card stack" id="rateCard">
      <div><h3>How was the ${esc(langName(e.lang))} translation?</h3><div class="muted">Only moderators see ratings. They help keep translations good.</div></div>
      <div class="stars" id="stars">${[1, 2, 3, 4, 5].map((n) => `<button data-star="${n}" class="${e.my_rating && e.my_rating.stars >= n ? "on" : ""}" aria-label="${n} star${n > 1 ? "s" : ""}">★</button>`).join("")}</div>
      <div class="chips">${Object.entries(RATING_TAGS).map(([k, v]) => `<button class="chip ${e.my_rating && (e.my_rating.tags || "").split(",").includes(k) ? "on" : ""}" data-tag="${k}">${v}</button>`).join("")}</div>
      <div><button class="btn small" id="rate">${e.my_rating ? "Update rating" : "Send rating"}</button></div>
    </div>` : ""}
    <div id="nextCard"></div>
    <div id="helpCard"></div>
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
  // End-of-chapter rating
  let stars = e.my_rating ? e.my_rating.stars : 0;
  document.querySelectorAll("[data-star]").forEach((b) => (b.onclick = () => {
    stars = +b.dataset.star;
    document.querySelectorAll("[data-star]").forEach((x) => x.classList.toggle("on", +x.dataset.star <= stars));
  }));
  document.querySelectorAll("[data-tag]").forEach((b) => (b.onclick = () => b.classList.toggle("on")));
  on("rate", async () => {
    if (needLogin()) return;
    if (!stars) return toast("Tap a star first", true);
    const tags = [...document.querySelectorAll("[data-tag].on")].map((b) => b.dataset.tag);
    await api(`/api/translations/${e.translation_id}/rate`, { method: "POST", body: { stars, tags } });
    toast("Thanks, rating sent");
  });
  // Crew shortcuts and open calls for this series
  if (e.accept_translations) {
    const tr = await api(`/api/series/${e.series_id}/translations`);
    const here = tr.languages.find((l) => l.lang === e.lang);
    const waiting = here && here.progress && !here.progress.up_to_date && here.progress.next_episode === e.number + 1 && e.next_id;
    if (waiting) $("nextCard").innerHTML = `<div class="card"><h3>Episode ${e.number + 1} in ${esc(langName(e.lang))}</h3>${progressLine(here.progress)}<div class="muted small">You can read it in the original now, or come back when it's ready.</div></div>`;
    const mine = tr.languages.filter((l) => l.claim && l.claim.is_member);
    const calls = tr.languages.filter((l) => l.call);
    if (mine.length || calls.length) $("helpCard").innerHTML = `<div class="card stack">
      ${mine.length ? `<div><h3>Your crew</h3><div class="row">${mine.map((l) => `<button class="btn small" data-work="${l.lang}">Work on ${esc(l.name)}</button>`).join("")}</div></div>` : ""}
      ${calls.length ? `<div><h3>Translators wanted</h3><div class="row">${calls.map((l) => `<a class="btn ghost small" href="#/call/${l.call.id}">Bid for ${esc(l.name)}</a>`).join("")}</div></div>` : ""}
    </div>`;
    document.querySelectorAll("[data-work]").forEach((b) => (b.onclick = act(async () => {
      const t = await api(`/api/episodes/${id}/translations`, { method: "POST", body: { lang: b.dataset.work } });
      location.hash = `#/translate/${t.id}`;
    })));
  }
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
}
