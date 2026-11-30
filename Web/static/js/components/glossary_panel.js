// The series glossary for one language: agreed names/terms and spellings the checks should flag.
import { api } from "../core/api.js";
import { esc, $, toast, act } from "../core/ui.js";

export async function renderGlossary(seriesId, lang, { canEdit }) {
  const box = $("glossary");
  if (!box) return;
  const terms = await api(`/api/series/${seriesId}/glossary?lang=${encodeURIComponent(lang)}`);
  box.innerHTML = `
    <summary><b>Glossary</b> <span class="muted">(${terms.length} term${terms.length === 1 ? "" : "s"})</span></summary>
    <ul class="list">${terms.map((g) => `<li><span><b>${esc(g.source_term)}</b> → ${esc(g.translation)}
      ${g.wrong_variants ? `<span class="muted small">(flag: ${esc(g.wrong_variants.replaceAll(",", ", "))})</span>` : ""}</span>
      ${canEdit ? `<button class="btn ghost small" data-del-term="${g.id}">Remove</button>` : ""}</li>`).join("") || `<li class="muted">No terms yet.</li>`}</ul>
    ${canEdit ? `<form id="termForm" class="row" style="margin-top:8px;align-items:flex-end">
      <div style="flex:1;min-width:110px"><label>Original</label><input name="source_term" placeholder="Aria"></div>
      <div style="flex:1;min-width:110px"><label>Translation</label><input name="translation" placeholder="艾莉亚"></div>
      <div style="flex:2;min-width:160px"><label>Wrong spellings to flag</label><input name="wrong_variants" placeholder="艾丽娅, 阿莉娅"></div>
      <button class="btn small">Add</button></form>` : ""}`;
  box.querySelectorAll("[data-del-term]").forEach((b) => (b.onclick = act(async () => {
    await api(`/api/glossary/${b.dataset.delTerm}`, { method: "DELETE" });
    renderGlossary(seriesId, lang, { canEdit });
  })));
  const f = $("termForm");
  if (f) f.onsubmit = act(async (ev) => {
    ev.preventDefault();
    await api(`/api/series/${seriesId}/glossary`, { method: "POST", body: { lang, source_term: f.source_term.value, translation: f.translation.value, wrong_variants: f.wrong_variants.value } });
    toast("Added to the glossary"); renderGlossary(seriesId, lang, { canEdit });
  });
}
