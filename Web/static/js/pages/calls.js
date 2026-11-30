// Open calls for translators
import { MODE_LABEL } from "../core/constants.js";
import { esc, $, render } from "../core/ui.js";
import { api } from "../core/api.js";

export async function calls() {
  const cs = await api("/api/calls");
  render(`
    <h1>Translators wanted</h1>
    <p class="muted">Creators looking for a crew. Bid with a sample; the creator picks. Winners start with a 3-episode trial.</p>
    ${cs.length ? `<div class="stack">${cs.map((c) => `<a class="card row spread call-row" href="#/call/${c.id}">
      <div class="row"><div class="thumb" style="background-image:url('${esc(c.cover_url || "")}')"></div>
      <div><b>${esc(c.series_title)}</b> → ${esc(c.lang_name)}<div class="muted">${MODE_LABEL[c.mode]} · ${c.bid_count} bid${c.bid_count === 1 ? "" : "s"}</div></div></div>
      <span class="muted">→</span></a>`).join("")}</div>` : `<div class="empty">No open calls right now.</div>`}`);
}
