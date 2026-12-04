/* Shared helpers: API client, safe templating, formatting, colour scales, map, chart, table, dialogs. No dependencies. */
export const API = (window.ATLAS_API || "http://localhost:8000").replace(/\/$/, "");
export class ApiError extends Error { constructor(m, status) { super(m); this.status = status; } }
const cache = new Map();
export const clearCache = () => cache.clear();
export async function get(path) {
  if (cache.has(path)) return cache.get(path);
  let res; try { res = await fetch(API + path); } catch { throw new ApiError(`Cannot reach the Atlas API at ${API}. Start the backend (python -m atlas.api) or fix frontend/config.js.`, 0); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(body.error || res.statusText, res.status);
  cache.set(path, body); return body;
}
export async function post(path, data, token) {
  let res; try { res = await fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": token || "" }, body: JSON.stringify(data) }); }
  catch { throw new ApiError("Cannot reach the Atlas API.", 0); }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(body.error || res.statusText, res.status);
  clearCache(); return body;
}

/* --- safe templating: interpolations are escaped unless produced by html`` --- */
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
const S = (v) => v == null || v === false ? "" : Array.isArray(v) ? v.map(S).join("") : v && v.__raw !== undefined ? v.__raw : esc(v);
export const html = (st, ...v) => ({ __raw: st.reduce((a, s, i) => a + s + (i < v.length ? S(v[i]) : ""), "") });
export const raw = (s) => ({ __raw: s });
export const str = S;

/* --- formatting --- */
const compactNf = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
export const num = (v, d = 1) => v == null || Number.isNaN(+v) ? "–" : Number.isInteger(+v) ? (+v).toLocaleString("en") : Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en") : Math.abs(v) >= 100 ? (+v).toFixed(0) : (+v).toFixed(d);
export const compact = (v) => v == null ? "–" : compactNf.format(v);
export const val = (v, unit) => v == null ? "–" : unit === "%" ? num(v, 1) + "%" : unit === "flag" ? (v ? "Yes" : "No") : num(v);
export const CAT = { 0: "Below normal", 1: "Normal", 2: "Above normal" };

/* --- colour scale: sequential, colour-blind safe (yellow to dark red). Darker always means worse. --- */
const STOPS = [[255,255,204],[255,237,160],[254,217,118],[254,178,76],[253,141,60],[252,78,42],[227,26,28],[177,0,38]];
export const ramp = (t) => { t = Math.min(1, Math.max(0, t)); const x = t * (STOPS.length - 1), i = Math.min(Math.floor(x), STOPS.length - 2), f = x - i;
  return `rgb(${STOPS[i].map((a, k) => Math.round(a + (STOPS[i + 1][k] - a) * f))})`; };
export const RAMP_CSS = `linear-gradient(90deg,${STOPS.map((c) => `rgb(${c})`).join(",")})`;
export function scaleOf(vals, { reverse = false, fixed } = {}) {
  const xs = vals.filter((v) => v != null && !Number.isNaN(v)).sort((a, b) => a - b);
  if (!xs.length) return { fn: () => null, lo: 0, hi: 1, reverse };
  const q = (p) => xs[Math.floor(p * (xs.length - 1))];
  let lo = fixed ? fixed[0] : xs.length >= 12 ? q(.05) : xs[0], hi = fixed ? fixed[1] : xs.length >= 12 ? q(.95) : xs[xs.length - 1]; if (hi === lo) hi = lo + 1;
  const capLo = !fixed && lo > xs[0], capHi = !fixed && hi < xs[xs.length - 1];
  return { lo, hi, reverse, capLo, capHi, fn: (v) => v == null ? null : ramp(reverse ? 1 - (v - lo) / (hi - lo) : (v - lo) / (hi - lo)) };
}
export function legend(sc, unit = "", { missing = true, note = "Darker = higher concern" } = {}) {
  const [a, b] = sc.reverse ? [(sc.capHi ? "≥ " : "") + val(sc.hi, unit), (sc.capLo ? "≤ " : "") + val(sc.lo, unit)] : [(sc.capLo ? "≤ " : "") + val(sc.lo, unit), (sc.capHi ? "≥ " : "") + val(sc.hi, unit)];
  return html`<div class="legend"><span>${a}</span><span class="ramp" style="background:${raw(RAMP_CSS)}"></span><span>${b}</span>${missing ? html`<span><i class="sw" style="background:repeating-linear-gradient(45deg,#9aa5b1 0 2px,transparent 2px 5px);border:1px solid #9aa5b1"></i>No data</span>` : ""}<span>${note}</span></div>`;
}
const lum = (rgb) => { const [r, g, b] = rgb.match(/\d+/g).map(Number); return (0.299 * r + 0.587 * g + 0.114 * b) / 255; };

/* --- map (SVG choropleth from GeoJSON; equirectangular with latitude correction) --- */
const polys = (g) => g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
export function mapSvg(geo, o) {
  const F = geo.features; let x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  F.forEach((f) => polys(f.geometry).forEach((p) => p[0].forEach(([x, y]) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); })));
  const c = Math.cos(((y0 + y1) / 2) * Math.PI / 180), W = 600, s = W / ((x1 - x0) * c), H = (y1 - y0) * s;
  const P = ([x, y]) => `${((x - x0) * c * s).toFixed(1)} ${((y1 - y) * s).toFixed(1)}`;
  let paths = "", labels = "";
  F.forEach((f) => {
    const code = f.properties.area_code, name = f.properties.name, v = o.values[code], fill = o.fill ? o.fill(code, v) : o.scale.fn(v);
    const d = polys(f.geometry).map((p) => p.map((r) => "M" + r.map(P).join("L") + "Z").join("")).join("");
    const tip = o.tip ? o.tip(code, name, v) : `${name}: ${val(v, o.unit)}`, cls = "area" + (o.active && o.active !== code ? " dim" : "") + (o.active === code ? " sel" : "");
    paths += `<path class="${cls}" d="${d}" fill="${fill || "url(#nodata)"}" data-tip="${esc(tip)}" ${o.href ? `data-href="${esc(o.href(code))}" tabindex="0" role="link"` : ""} aria-label="${esc(tip)}"/>`;
    if (o.labels && polys(f.geometry)[0]) {
      const ring = polys(f.geometry)[0][0], cx = ring.reduce((a, p) => a + p[0], 0) / ring.length, cy = ring.reduce((a, p) => a + p[1], 0) / ring.length, [px, py] = P([cx, cy]).split(" ");
      labels += `<text x="${px}" y="${(+py + 3).toFixed(1)}" text-anchor="middle" fill="${fill && lum(fill) < .55 ? "#fff" : "#1b2430"}">${esc(name.slice(0, 3).toUpperCase())}</text>`;
    }
  });
  return raw(`<svg class="map" viewBox="0 0 ${W} ${H.toFixed(0)}" role="group" aria-label="${esc(o.aria || "Map")}"><defs><pattern id="nodata" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#d5dbe1"/><line x1="0" y1="0" x2="0" y2="6" stroke="#9aa5b1" stroke-width="2"/></pattern></defs>${paths}${labels}</svg>`);
}

/* --- line chart with axes, gridlines and hover values --- */
export function lineChart({ series, aria, w = 900, h = 240, unit = "" }) {
  const n = Math.max(...series.map((s) => s.points.length)); if (!n) return html`<p class="empty">No data.</p>`;
  const mx = Math.max(1, ...series.flatMap((s) => s.points.map((p) => p.y))), e = Math.pow(10, Math.floor(Math.log10(mx))), f = mx / e, top = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 4 ? 4 : f <= 8 ? 8 : 10) * e;
  const L = 48, R = 12, T = 12, B = 26, pw = w - L - R, ph = h - T - B, X = (i) => L + (n > 1 ? i / (n - 1) : 0) * pw, Y = (v) => T + ph - (v / top) * ph;
  const grid = [0, .25, .5, .75, 1].map((t) => `<line x1="${L}" x2="${w - R}" y1="${Y(top * t)}" y2="${Y(top * t)}"/><text x="${L - 6}" y="${Y(top * t) + 4}" text-anchor="end">${compact(top * t)}</text>`).join("");
  const ticks = series[0].points.map((p, i) => p.tick ? `<text x="${X(i)}" y="${h - 6}" text-anchor="middle">${esc(p.tick)}</text>` : "").join("");
  const lines = series.map((s, k) => `<path d="${s.points.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(p.y).toFixed(1)}`).join("")}" fill="none" stroke="var(--c${k + 1})" stroke-width="2" stroke-linejoin="round"/>`).join("");
  const cw = pw / Math.max(1, n - 1), cols = Array.from({ length: n }, (_, i) => `<rect class="col" x="${(X(i) - cw / 2).toFixed(1)}" y="${T}" width="${cw.toFixed(1)}" height="${ph}" data-tip="${esc(series[0].points[i]?.label + " · " + series.map((s) => `${s.name}: ${num(s.points[i]?.y, 0)}`).join(" · "))}"/>`).join("");
  return html`<div class="key">${series.map((s, k) => html`<span><i style="background:var(--c${k + 1})"></i>${s.name}</span>`)}</div>${raw(`<svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(aria)}"><g class="grid">${grid}</g>${lines}${ticks}${cols}</svg>`)}`;
}

/* --- sortable table with CSV download --- */
let tid = 0; const csvStore = new Map();
export function table({ cols, rows, caption, href, empty = "No data.", csv = true, name = "table" }) {
  if (!rows.length) return html`<p class="empty">${empty}</p>`;
  const id = "t" + ++tid, cell = (c, r) => c.v ? c.v(r) : r[c.k]; if (csv) csvStore.set(id, { cols, rows, name });
  return html`<div class="tw"><table id="${id}">${caption ? html`<caption class="muted small">${caption}</caption>` : ""}<thead><tr>${cols.map((c, i) => html`<th scope="col" class="${c.num ? "num" : ""}" aria-sort="none"><button type="button" data-col="${i}">${c.h}</button></th>`)}</tr></thead>
    <tbody>${rows.map((r) => html`<tr ${href ? raw(`data-href="${esc(href(r))}"`) : ""}>${cols.map((c) => { const v = cell(c, r); return html`<td class="${c.num ? "num" : ""}" data-v="${v ?? ""}">${c.f ? c.f(r) : c.num ? num(v) : v}</td>`; })}</tr>`)}</tbody></table></div>
    ${csv ? html`<div class="tools"><span class="prov small">${rows.length} rows</span><button class="btn ghost sm noprint" type="button" data-csv="${id}">Download CSV</button></div>` : ""}`;
}
const toCsv = (t) => [t.cols.map((c) => c.h), ...t.rows.map((r) => t.cols.map((c) => (c.v ? c.v(r) : r[c.k]) ?? ""))].map((l) => l.map((x) => `"${String(x).replace(/"/g, '""')}"`).join(",")).join("\n");

/* --- interactivity, bound once at document level --- */
export function bindGlobal() {
  const tip = document.getElementById("tip");
  const show = (e) => { const t = e.target.closest("[data-tip]"); if (!t) return (tip.hidden = true); tip.textContent = t.dataset.tip; tip.hidden = false;
    const x = e.clientX ?? t.getBoundingClientRect().left, y = e.clientY ?? t.getBoundingClientRect().top; tip.style.left = Math.min(x + 14, innerWidth - 270) + "px"; tip.style.top = y + 16 + "px"; };
  document.addEventListener("pointermove", show); document.addEventListener("pointerleave", () => (tip.hidden = true)); document.addEventListener("focusin", show); document.addEventListener("focusout", () => (tip.hidden = true));
  document.addEventListener("click", (e) => {
    const sort = e.target.closest("th button[data-col]"), csv = e.target.closest("[data-csv]"), row = e.target.closest("[data-href]");
    if (sort) { const th = sort.parentElement, tb = th.closest("table"), i = +sort.dataset.col, asc = th.getAttribute("aria-sort") !== "ascending";
      tb.querySelectorAll("th").forEach((x) => x.setAttribute("aria-sort", "none")); th.setAttribute("aria-sort", asc ? "ascending" : "descending");
      const key = (tr) => { const v = tr.children[i].dataset.v, n = parseFloat(v); return v !== "" && !Number.isNaN(n) && /^-?[\d.eE+-]+$/.test(v) ? n : v.toLowerCase(); };
      [...tb.tBodies[0].rows].sort((a, b) => { const x = key(a), y = key(b); return (x > y ? 1 : x < y ? -1 : 0) * (asc ? 1 : -1); }).forEach((r) => tb.tBodies[0].append(r)); return; }
    if (csv) { const t = csvStore.get(csv.dataset.csv), a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([toCsv(t)], { type: "text/csv" })), download: t.name + ".csv" }); a.click(); return; }
    if (row && !e.target.closest("a")) location.hash = row.dataset.href;
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("[data-href][tabindex]")) location.hash = e.target.dataset.href; });
}

/* --- modal form (replaces prompt()) --- */
export function form(title, fields, confirm = "Confirm", danger = false) {
  const d = document.getElementById("dlg");
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2>${fields.map((f) => `<label for="f_${f.name}">${esc(f.label)}</label><input id="f_${f.name}" name="${f.name}" type="${f.type || "text"}" value="${esc(f.value || "")}" required autocomplete="off">`).join("")}
    <menu><button class="btn ghost" value="cancel" formnovalidate>Cancel</button><button class="btn ${danger ? "danger" : ""}" value="ok">${esc(confirm)}</button></menu></form>`;
  return new Promise((res) => { d.onclose = () => res(d.returnValue === "ok" ? Object.fromEntries(new FormData(d.querySelector("form"))) : null); d.showModal(); });
}
