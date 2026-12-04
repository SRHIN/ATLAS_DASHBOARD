import { get, clearCache, html, esc, str, num, val, table, bindGlobal, API, ApiError } from "./lib.js";
import { NAV, pages, approveBrief, decideBatch } from "./pages.js";

const $ = (s) => document.querySelector(s), main = $("#main");
const TITLES = Object.fromEntries(NAV.flatMap(([, g]) => g));
let seq = 0;

function parse() {
  const [path, query = ""] = location.hash.replace(/^#\/?/, "").split("?"), [name, arg] = path.split("/");
  return { name: pages[name] ? name : "overview", arg, q: new URLSearchParams(query) };
}
function renderNav(cur) {
  $("#nav").innerHTML = str(NAV.map(([g, items]) => html`<h2>${g}</h2>${items.map(([k, t]) => html`<a href="#${k}" ${k === cur ? { __raw: 'aria-current="page"' } : ""}>${t}</a>`)}`));
}
async function route() {
  const r = parse(), my = ++seq; renderNav(r.name); closeMenu();
  main.innerHTML = '<div class="card"><div class="skel" style="width:40%;height:26px"></div><div class="skel"></div><div class="skel" style="width:80%"></div><div class="skel" style="height:240px"></div></div>';
  try {
    const out = await pages[r.name](r); if (my !== seq) return;
    main.innerHTML = str(out.html); document.title = `${TITLES[r.name]} · Nigeria Climate-Health Risk Atlas`; main.focus({ preventScroll: true }); scrollTo(0, 0);
  } catch (e) {
    if (my !== seq) return;
    main.innerHTML = str(html`<div class="card"><div class="callout bad"><b>${e instanceof ApiError && e.status === 0 ? "Cannot reach the Atlas API" : "Something went wrong"}</b>${e.message}</div><button class="btn" id="retry">Try again</button></div>`);
    $("#retry").onclick = () => { clearCache(); route(); };
  }
}
const closeMenu = () => { $("#side").classList.remove("open"); $("#menu").setAttribute("aria-expanded", "false"); };

bindGlobal();
$("#menu").onclick = () => { const o = $("#side").classList.toggle("open"); $("#menu").setAttribute("aria-expanded", String(o)); };
addEventListener("hashchange", route);
document.addEventListener("change", (e) => {
  const t = e.target;
  if (t.matches("select[data-q]")) { const [path, query = ""] = location.hash.slice(1).split("?"), p = new URLSearchParams(query); p.set(t.dataset.q, t.value); if (t.dataset.q === "level" || t.dataset.q === "ind") p.delete("state"); location.hash = `${path}?${p}`; }
  if (t.matches("select[data-nav]")) { const k = t.dataset.nav; location.hash = k === "state" ? `#state/${t.value}` : k === "lga-state" ? `#lga/${t.value}-001` : `#lga/${t.value}`; }
});
document.addEventListener("click", async (e) => {
  const a = e.target.closest("[data-approve]"), rv = e.target.closest("[data-review]");
  if (a && (await approveBrief(a.dataset.approve))) { clearCache(); route(); }
  if (rv && (await decideBatch(rv.dataset.id, rv.dataset.review))) { clearCache(); route(); }
});
$("#askf").onsubmit = async (e) => {
  e.preventDefault(); const box = $("#ask-result"), qn = $("#askq").value.trim(); if (!qn) return;
  box.innerHTML = '<div style="padding:12px 24px"><div class="skel"></div></div>';
  try {
    const d = await fetch(`${API}/api/ask?q=${encodeURIComponent(qn)}`).then((r) => r.json());
    box.innerHTML = str(html`<div style="padding:16px 24px 0"><div class="card">${d.ok ? html`<header><h2>${d.indicator}</h2><p>${d.level.toUpperCase()} level · ${d.interpreted_as}</p></header>
      ${table({ name: "ask", rows: d.table, cols: [{ h: "Area", v: (r) => r.name }, { h: d.unit, v: (r) => r.value, num: true, f: (r) => val(r.value, d.unit) }, { h: "Period", v: (r) => r.period }, { h: "Release", v: (r) => r.release_id }] })}
      <details class="small muted mt"><summary>Query used</summary><code>${d.sql}</code></details>` : html`<div class="callout"><b>I can't answer that from approved data</b>${d.reason}</div>`}
      <button class="btn ghost sm" id="askx">Close</button></div></div>`);
    $("#askx").onclick = () => (box.innerHTML = "");
  } catch (err) { box.innerHTML = str(html`<div class="callout bad" style="margin:16px 24px 0"><b>Ask failed</b>${err.message}</div>`); }
};
get("/api/meta").then((m) => { $("#foot").textContent = `${m.note} ${m.caveat}`; }).catch(() => {});
route();
