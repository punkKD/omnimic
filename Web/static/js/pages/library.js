// Series you follow
import { $, render, tile } from "../core/ui.js";
import { api, needLogin } from "../core/api.js";

export async function library() {
  if (needLogin()) return;
  const m = await api("/api/me");
  render(`<h1>Library</h1>${m.following.length
    ? `<div class="grid">${m.following.map(tile).join("")}</div>`
    : `<div class="empty">Follow a series and it shows up here.</div>`}`);
}
