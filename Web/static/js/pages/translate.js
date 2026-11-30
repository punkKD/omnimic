// The translation pipeline editor
import { STAGE_INFO } from "../core/constants.js";
import { esc, langName, $, toast, act, on, render, refresh } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";
import { state } from "../core/state.js";
import { measureBlocks, renderChecks, runChecks } from "../components/check_panel.js";
import { renderGlossary } from "../components/glossary_panel.js";

export async function translate(params, id) {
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
  if (t.status === "submitted" && t.is_sample) panel = `<span class="muted">Sample finished.</span>${t.sample_call_id ? `<a class="btn" href="#/call/${t.sample_call_id}">Attach it to your bid</a>` : ""}`;
  else if (t.status === "submitted") panel = t.can_review
    ? `<input id="note" placeholder="Note to the translators (optional)" style="flex:1"><div class="row"><button class="btn danger" id="reject">Send back</button><button class="btn" id="approve">Approve</button></div>`
    : `<span class="muted">Waiting for the creator's review.</span>`;
  else if (t.status === "approved") panel = `<span class="muted">Approved — readers can choose ${esc(langName(t.lang))} now.</span> <a href="#/read/${t.episode_id}?lang=${t.lang}">Read it</a>`;
  else if (!t.can_work) panel = `<span class="muted">It's ${esc(t.tasks[curIdx].assignee_name || "someone else")}'s turn (${STAGE_INFO[t.stage].label}).</span>`;
  else if (t.stage === "clean") panel = `<span class="muted">${t.pages.filter((p) => p.cleaned_url).length}/${t.pages.length} pages cleaned</span><div class="row"><button class="btn ghost" id="skip">Skip cleaning</button><button class="btn" id="advance">Cleaning done</button></div>`;
  else if (blockStage) panel = `<span class="muted" id="count"></span><div class="row"><button class="btn ghost" id="save">Save &amp; check</button><button class="btn" id="advance">${STAGE_INFO[t.stage].label} done →</button></div>`;
  else if (t.stage === "qc") panel = `<div class="row"><select id="backTo" style="width:auto">${t.stages.slice(0, curIdx).map((s) => `<option value="${s}">${STAGE_INFO[s].label}</option>`).join("")}</select><button class="btn ghost" id="sendBack">Send back</button></div><button class="btn" id="advance">Pass QC &amp; submit</button>`;

  render(`
    <a href="#/read/${t.episode_id}" class="muted">← back to episode</a>
    <h1>${esc(t.series_title)} #${t.number} → ${esc(langName(t.lang))}</h1>
    <div class="muted">${t.team_name ? `Team ${esc(t.team_name)}` : "Solo translation"} · <span class="badge ${t.status}">${t.is_sample && t.status === "submitted" ? "sample ready" : t.status}</span></div>
    ${t.is_sample ? `<div class="card warn-card" style="margin-top:12px">Bid sample — readers never see this. ${t.sample_call_id ? `<a href="#/call/${t.sample_call_id}">Back to the call</a>` : ""}</div>` : ""}
    ${t.review_note && t.status === "rejected" ? `<div class="card warn-card" style="margin-top:12px">Creator's note: ${esc(t.review_note)}</div>` : ""}
    <div class="stepper">${stepper}</div>
    ${open && t.can_work ? `<p class="muted">${STAGE_INFO[t.stage].tip}</p>` : ""}
    <div class="strip ${editing ? "editor" : ""}" id="strip">
      ${t.pages.map((p) => `<div class="page" data-page="${p.id}"><img src="${esc(p.image_url)}" alt="" draggable="false">
        ${open && t.can_work && t.stage === "clean" ? `<label class="clean-upload">${p.cleaned_url ? "✓ Cleaned — replace" : "Upload cleaned page"}<input type="file" accept="image/*" data-clean="${p.id}" hidden></label>` : ""}
      </div>`).join("")}
    </div>
    <details class="card" id="glossary" style="margin-top:16px"></details>
    <div class="card" id="checks" style="margin-top:16px"></div>
    <div class="sticky-actions"><div class="card row spread">${panel}</div></div>`);

  document.querySelector(".step.current")?.scrollIntoView({ inline: "center", block: "nearest" });
  // Stage assignment (lead / team owner)
  document.querySelectorAll("[data-assign]").forEach((sel) => (sel.onchange = act(async () => {
    await api(`/api/translations/${id}/tasks/${sel.dataset.assign}`, { method: "PUT", body: { user_id: +sel.value } });
    toast("Assigned"); refresh();
  })));
  // Cleaned page uploads
  document.querySelectorAll("[data-clean]").forEach((inp) => (inp.onchange = act(async () => {
    const fd = new FormData(); fd.append("file", inp.files[0]);
    await api(`/api/translations/${id}/pages/${inp.dataset.clean}`, { method: "POST", body: fd });
    toast("Cleaned page saved"); refresh();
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
  // Measurements need the saved boxes (with ids), so they're taken from a fresh copy.
  const getMeasurements = async () => {
    const fresh = await api(`/api/translations/${id}`);
    return measureBlocks(fresh.blocks, fresh.pages);
  };
  const canRun = (open && t.can_work) || t.is_creator;
  on("save", async () => {
    const r = await save();
    const report = await runChecks(t, getMeasurements);
    await renderChecks(t, { canRun, getMeasurements });
    toast(`Saved ${r.saved} box${r.saved === 1 ? "" : "es"}${report.blocking ? ` · ${report.blocking} check${report.blocking === 1 ? "" : "s"} to look at` : " · checks passed"}`);
  });
  on("advance", async () => {
    if (editing) await save();
    const r = await api(`/api/translations/${id}/advance`, { method: "POST", body: {} });
    toast(r.status === "submitted" ? (t.is_sample ? "Sample finished" : "Submitted to the creator") : `On to ${STAGE_INFO[r.stage].label}`); refresh();
  });
  const inCrew = t.crew.some((u) => u.username === state.username);
  renderGlossary(t.series_id, t.lang, { canEdit: inCrew || t.is_creator });
  // At QC the checks run by themselves if the text changed since the last run.
  renderChecks(t, { canRun, getMeasurements }).then(async (report) => {
    if (report && report.stale && open && t.can_work && t.stage === "qc") {
      await runChecks(t, getMeasurements);
      renderChecks(t, { canRun, getMeasurements });
    }
  });
  on("skip", async () => { await api(`/api/translations/${id}/advance`, { method: "POST", body: { skip: true } }); refresh(); });
  on("sendBack", async () => {
    const r = await api(`/api/translations/${id}/send-back`, { method: "POST", body: { stage: $("backTo").value } });
    toast(`Sent back to ${STAGE_INFO[r.stage].label}`); refresh();
  });
  const review = (approve) => async () => {
    await api(`/api/translations/${id}/review`, { method: "POST", body: { approve, note: $("note").value } });
    toast(approve ? "Approved — readers can see it now" : "Sent back for proofreading"); refresh();
  };
  on("approve", review(true));
  on("reject", review(false));
}
