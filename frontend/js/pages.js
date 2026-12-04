import { API, get, post, clearCache, html, raw, esc, num, compact, val, CAT, ramp, scaleOf, legend, mapSvg, lineChart, table, form } from "./lib.js";

export const NAV = [["Overview", [["overview", "National overview"]]],
  ["Analysis", [["hazards", "Hazards: now and next"], ["health", "Health threats"], ["risk", "Who is at risk"], ["access", "Health system access"], ["impact", "Impact and displacement"]]],
  ["Profiles", [["state", "State profile"], ["lga", "LGA profile"]]], ["Data", [["gaps", "Data gaps"], ["review", "Review queue"], ["methods", "Methods and downloads"]]]];

/* ---------- small building blocks ---------- */
const head = (level, title, desc, actions = "") => html`<div class="ph"><div><span class="badge">Level: ${level}</span><h1>${title}</h1><p>${desc}</p></div>${actions}</div>`;
const card = (title, body, { sub = "", cls = "" } = {}) => html`<section class="card ${cls}"><header><h2>${title}</h2>${sub ? html`<p>${sub}</p>` : ""}</header>${body}</section>`;
const kpi = (l, v, d = "") => html`<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div><div class="d">${d}</div></div>`;
const callout = (t, body, kind = "") => html`<div class="callout ${kind}" role="note"><b>${t}</b>${body}</div>`;
const sel = (key, label, opts, cur) => html`<label>${label}<select data-q="${key}">${opts.map(([v, t]) => html`<option value="${v}" ${String(v) === String(cur) ? raw("selected") : ""}>${t}</option>`)}</select></label>`;
const seg = (items) => html`<div class="seg" role="group">${items.map(([href, label, cur, off]) => off ? html`<span class="off" aria-disabled="true">${label}</span>` : html`<a href="${href}" aria-current="${cur ? "true" : "false"}">${label}</a>`)}</div>`;
const qs = (q, patch) => { const p = new URLSearchParams(q); Object.entries(patch).forEach(([k, v]) => v == null ? p.delete(k) : p.set(k, v)); const s = p.toString(); return s ? "?" + s : ""; };
const prov = (r) => r ? html`<p class="prov">Source: ${r.release || "n/a"} · period ${r.period || "n/a"} · published ${r.published_date || "n/a"} · loaded ${r.loaded_date || "n/a"} · checked by ${r.checked_by || "n/a"}</p>` : "";
const chips = (flags) => (flags || "").split(",").filter(Boolean).map((f) => html`<span class="chip" title="Missing-data rule applied">${f.replace(":", " ")}</span>`);
const bar = (v, max = 10) => html`<div class="bar" role="img" aria-label="${num(v)} of ${max}"><i style="width:${Math.min(100, ((v || 0) / max) * 100)}%"></i></div>`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

/* ---------- shared explorer: map + table of one indicator, state or LGA level ---------- */
async function explorer(q, cfg) {
  const meta = await get("/api/meta"), by = Object.fromEntries(meta.indicators.map((i) => [i.indicator_id, i]));
  const ind = cfg.inds.includes(q.get("ind")) ? q.get("ind") : cfg.inds[0], m = by[ind], allowed = m.allowed_levels.split(",");
  const level = allowed.includes(q.get("level")) ? q.get("level") : allowed.includes("state") ? "state" : "lga", state = q.get("state") || "NG001";
  const [rk, geo] = await Promise.all([get(`/api/ranking?indicator=${ind}&level=${level}${level === "lga" ? "&state=" + state : ""}`), get(level === "lga" ? `/api/boundaries/lga?state=${state}` : "/api/boundaries/state")]);
  const values = Object.fromEntries(rk.rows.map((r) => [r.area_code, r.value])), flag = m.unit === "flag";
  const sc = scaleOf(rk.rows.map((r) => r.value), { reverse: m.direction === "higher_better", fixed: flag ? [0, 1] : undefined });
  const missing = geo.features.length - rk.count, rows = rk.rows.map((r, i) => ({ ...r, i: i + 1 }));
  const href = (c) => (level === "lga" ? `#lga/${c}` : `#state/${c}`);
  const body = html`<div class="toolbar noprint">${cfg.tabs || ""}${sel("ind", "Indicator", cfg.inds.map((i) => [i, by[i].name]), ind)}
      <label>Level${seg(["state", "lga"].map((l) => [qs(q, { level: l }), l === "state" ? "State" : "LGA", l === level, !allowed.includes(l)]))}</label>
      ${level === "lga" ? sel("state", "State", meta.states.map((s) => [s.area_code, s.name]), state) : ""}</div>
    ${cfg.caveat ? callout("Mapped facilities only", meta.caveat) : ""}
    ${cfg.note ? callout("Note", cfg.note, "info") : ""}
    ${!allowed.includes("lga") ? callout("State level only", `${m.name} is published only by state, so there is no LGA view. The Atlas never splits state figures down to LGAs.`, "info") : ""}
    ${missing > 0 ? callout("Partial coverage", `${rk.count} of ${geo.features.length} areas have data for this indicator. Areas without data are hatched on the map and not estimated.`, "info") : ""}
    <div class="grid g2">${card(m.name, html`${mapSvg(geo, { values, scale: sc, unit: m.unit, labels: level === "state", href, aria: m.name, fill: flag ? (c, v) => v == null ? null : v ? ramp(.9) : ramp(.12) : undefined })}${legend(sc, m.unit, { note: m.direction === "higher_better" ? "Darker = fewer (higher concern)" : "Darker = higher concern" })}`, { sub: `${level === "lga" ? "LGAs in " + (meta.states.find((s) => s.area_code === state) || {}).name : "37 states"} · click an area to open its profile` })}
      ${card("Ranked values", html`${table({ name: ind + "_" + level, rows, href: (r) => href(r.area_code), empty: "No data for this selection.", cols: [{ h: "#", v: (r) => r.i, num: true }, { h: level === "lga" ? "LGA" : "State", v: (r) => r.name, f: (r) => html`<a href="${href(r.area_code)}">${r.name}</a>` }, { h: m.unit, v: (r) => r.value, num: true, f: (r) => val(r.value, m.unit) }] })}${prov(rows[0])}`, { sub: m.direction === "higher_better" ? "Lowest (worst-served) first" : "Highest first" })}</div>`;
  return { html: html`${head(level === "lga" ? "LGA (spatial layers only)" : "State", cfg.title, cfg.desc)}${body}` };
}

/* ---------- pages ---------- */
export const pages = {
  async overview({ q }) {
    const outlook = q.get("outlook") === "1";
    const [ix, ol, up, geo] = await Promise.all([get(`/api/index?outlook=${+outlook}`), get("/api/outlook"), get("/api/updates"), get("/api/boundaries/state")]);
    const rows = ix.rows, ok = rows.filter((r) => r.risk != null), top = ok[0], values = Object.fromEntries(rows.map((r) => [r.area_code, r.risk])), sc = scaleOf(ok.map((r) => r.risk));
    const pend = up.rows.reduce((a, r) => a + r.pending, 0), insufficient = rows.filter((r) => r.risk == null);
    return { html: html`${head("State", "National overview", "The State Climate-Health Risk Index combines hazard, exposure, vulnerability and lack of coping capacity into a 0 to 10 score for each of the 37 states. LGAs are never coloured with state data.",
        seg([[qs(q, { outlook: null }), "Current", !outlook], [qs(q, { outlook: 1 }), "Season-ahead outlook", outlook]]))}
      <div class="grid g4">${kpi("States with an index", `${ok.length} of 37`, insufficient.length ? plural(insufficient.length, "state") + " with insufficient data" : "All states have enough data")}
        ${kpi("Highest risk", top ? top.name : "–", top ? `Index ${num(top.risk)} out of 10` : "")}
        ${kpi("LGAs named high flood risk", num(ol.totals.lgas), `${compact(ol.totals.people)} people · ${compact(ol.totals.under5)} under five`)}
        ${kpi("Latest data load", up.rows[0]?.loaded_date || "–", pend ? `${plural(pend, "value")} waiting for review` : "Nothing waiting for review")}</div>
      <div class="grid g2 mt">${card(outlook ? "Risk index: season-ahead outlook" : "Risk index by state", html`${mapSvg(geo, { values, scale: sc, unit: "", labels: true, href: (c) => `#state/${c}`, aria: "State risk index map", tip: (c, n, v) => `${n}: ${v == null ? "insufficient data" : num(v) + " / 10"}` })}${legend(sc, "")}`,
          { sub: outlook ? "Hazard inputs replaced by NIHSA flags and NiMet categories. Nothing forecast beyond what they publish." : `Model ${ix.run.model_version} · run ${ix.run.run_date}` })}
        ${card("Top 10 states", html`${ok.slice(0, 10).map((r) => html`<a class="rank" href="#state/${r.area_code}"><span class="n">${r.rank}</span><span><b style="text-align:left">${r.name}</b>${bar(r.risk)}</span><b>${num(r.risk)}</b></a>`)}`, { sub: "Index out of 10" })}</div>
      ${insufficient.length ? callout("Insufficient data", `No index is shown for ${insufficient.map((r) => r.name).join(", ")}: half or more of a dimension's indicators are missing.`) : ""}
      ${card("All states and the four dimensions", table({ name: "risk_index", rows, href: (r) => `#state/${r.area_code}`, cols: [{ h: "#", v: (r) => r.rank, num: true }, { h: "State", v: (r) => r.name, f: (r) => html`<a href="#state/${r.area_code}">${r.name}</a>` },
          { h: "Risk", v: (r) => r.risk, num: true, f: (r) => r.risk == null ? html`<span class="muted">insufficient</span>` : html`<b>${num(r.risk)}</b>` }, { h: "Hazard", v: (r) => r.hazard, num: true }, { h: "Exposure", v: (r) => r.exposure, num: true },
          { h: "Vulnerability", v: (r) => r.vulnerability, num: true }, { h: "Coping gap", v: (r) => r.coping, num: true }, { h: "Data", v: (r) => r.completeness, f: (r) => html`${Math.round(r.completeness * 100)}% ${chips(r.flags)}` }] }), { sub: "Click a column to sort. Coping gap = lack of coping capacity." })}
      ${card("Latest data updates", table({ name: "updates", csv: false, rows: up.rows.slice(0, 8), cols: [{ h: "Release", v: (r) => r.title }, { h: "Publisher", v: (r) => r.publisher }, { h: "Period", v: (r) => r.period_covered }, { h: "Loaded", v: (r) => r.loaded_date }, { h: "Checked by", v: (r) => r.checked_by || "pending review" }, { h: "Values", v: (r) => r.published, num: true }] }))}` };
  },

  async hazards({ q }) {
    const tab = q.get("tab") === "outlook" ? "outlook" : "now";
    const tabs = seg([[qs(q, { tab: null, ind: null, level: null }), "Now: observed and forecast", tab === "now"], [qs(q, { tab: "outlook", ind: null, level: null }), "Season-ahead outlook", tab === "outlook"]]);
    if (tab === "now") {
      return explorer(q, { tabs, title: "Hazards: now and next", desc: "Rainfall and heat anomalies against the long-term average (state and LGA) and river-flood forecasts (state). Satellite and reanalysis data are coarse: use them to compare areas and years, not exact local values.", inds: ["extreme_rain_days", "heat_days", "flood_forecast_days"] });
    }
    const [ol, geo, meta] = await Promise.all([get("/api/outlook"), get("/api/boundaries/state"), get("/api/meta")]);
    const st = q.get("state") || "", rows = ol.flagged.filter((r) => !st || r.parent === st), cat = Object.fromEntries(ol.nimet.map((n) => [n.area_code, n.category])), colors = { 0: ramp(.12), 1: ramp(.4), 2: ramp(.85) };
    return { html: html`${head("LGA (NIHSA flags) and state (NiMet)", "Hazards: now and next", ol.label)}<div class="toolbar">${tabs}</div>
      <div class="grid g4">${kpi("LGAs named high flood risk", num(ol.totals.lgas), "NIHSA Annual Flood Outlook")}${kpi("People living there", compact(ol.totals.people))}${kpi("Children under five", compact(ol.totals.under5))}${kpi("Mapped facilities", num(ol.totals.facilities), "inside flagged LGAs")}</div>
      <div class="grid g2 mt">${card("NiMet seasonal rainfall category", html`${mapSvg(geo, { values: cat, fill: (c, v) => v == null ? null : colors[v], labels: true, href: (c) => `#state/${c}`, aria: "NiMet rainfall category by state", tip: (c, n, v) => `${n}: ${CAT[v] ?? "no data"}` })}<div class="legend">${[0, 1, 2].map((k) => html`<span><i class="sw" style="background:${colors[k]}"></i>${CAT[k]}</span>`)}</div>`, { sub: "State level, as published by NiMet" })}
        ${card("Flagged LGAs", html`<div class="toolbar noprint">${sel("state", "Filter by state", [["", "All states"], ...meta.states.map((s) => [s.area_code, s.name])], st)}</div>${table({ name: "flagged_lgas", rows, href: (r) => `#lga/${r.area_code}`, cols: [{ h: "LGA", v: (r) => r.name, f: (r) => html`<a href="#lga/${r.area_code}">${r.name}</a>` }, { h: "State", v: (r) => r.state }, { h: "People", v: (r) => r.pop_total, num: true }, { h: "Under five", v: (r) => r.pop_u5, num: true }, { h: "Facilities", v: (r) => r.n_facilities, num: true }] })}`, { sub: "Each LGA named in the outlook, with who lives there" })}</div>
      <p class="prov">Season-ahead state risk index: <a href="#overview?outlook=1">view the outlook run on the overview</a>.</p>` };
  },

  async health({ q }) {
    const dis = q.get("disease") || "cholera", area = q.get("area") || "NG", meta = await get("/api/meta"), d = await get(`/api/disease/${dis}?area=${area}`);
    const opts = [["NG", "Nigeria (national)"], ...meta.states.filter((s) => d.state_coverage.includes(s.area_code)).map((s) => [s.area_code, s.name])];
    const pts = (k) => d.rows.map((r) => ({ y: r[k], label: `${r.year} W${r.epi_week}`, tick: r.epi_week === 1 ? String(r.year) : "" }));
    const w = await get("/api/watchlist");
    return { html: html`${head(area === "NG" ? "National" : "State", "Health threats", "Weekly NCDC counts for climate-sensitive diseases, and an exploratory watch list of states where rises have repeatedly followed climate conditions.")}
      <div class="toolbar">${sel("disease", "Disease", d.diseases.map((x) => [x, x.replace("_", " ")]), dis)}${sel("area", "Area (state counts only where NCDC publishes them)", opts, area)}</div>
      ${card(`${dis.replace("_", " ")} per epi week`, html`${lineChart({ series: [{ name: "Suspected", points: pts("suspected") }, { name: "Confirmed", points: pts("confirmed") }], aria: `Weekly ${dis} cases` })}
        ${d.latest ? html`<p class="prov">Latest report: ${d.latest.year} week ${d.latest.epi_week} · published ${d.latest.published || "n/a"} · version ${d.latest.version}. ${d.note}</p>` : ""}`, { sub: "Hover a week to see values" })}
      ${card("Climate-disease watch list (exploratory)", html`${callout("A pattern, not a forecast", w.label)}${table({ name: "watchlist", rows: w.rows, empty: "No state meets the three-season rule yet.", cols: [{ h: "State", v: (r) => r.state, f: (r) => html`<a href="#state/${r.area_code}">${r.state}</a>` }, { h: "Disease", v: (r) => r.disease.replace("_", " ") }, { h: "Driver", v: (r) => r.driver }, { h: "Pattern", v: (r) => r.summary }, { h: "Strength", v: (r) => r.r ?? r.ratio, num: true, f: (r) => r.kind === "lagged" ? `r = ${r.r}` : `${r.ratio}x` }] })}`, { sub: "0 to 8 week lags with rainfall and heat; weeks after major floods vs flood-free years" })}` };
  },

  risk: ({ q }) => explorer(q, { title: "Who is at risk", desc: "People, children under five, women aged 15 to 49 and older people living in flood-risk LGAs or inside observed flood extents. These are counts of people, never combined into an LGA risk score.",
    inds: ["pop_in_flagged_lga", "u5_in_flagged_lga", "pop_in_flood_extent", "pop_u5", "pop_women_15_49", "pop_65", "heatwave_person_days", "heat_days"] }),
  access: ({ q }) => explorer(q, { title: "Health system access", desc: "Facilities per 10,000 people, people far from a facility, and facilities in flood areas. Distance is a straight line from each populated 100 m grid cell to the nearest mapped facility.", caveat: true,
    inds: ["facilities_per10k", "far_5km_share", "facilities_in_flood_share", "facilities_in_flood_extent", "n_facilities"] }),

  async impact() {
    const d = await get("/api/impact"), sum = (k) => d.rows.reduce((a, r) => a + (r[k] || 0), 0);
    return { html: html`${head("State, and assessed locations", "Impact and displacement", "Flood deaths and displacement by state (NEMA), and urgent needs from locations assessed by IOM DTM.")}
      <div class="grid g4">${kpi("Flood deaths", num(sum("deaths")), "Sum of NEMA state figures, latest season")}${kpi("People displaced", compact(sum("displaced")), "Sum of NEMA state figures")}${kpi("States reporting", d.rows.filter((r) => r.deaths != null).length + " of 37")}</div>
      <div class="mt">${card("Flood impact by state (NEMA)", table({ name: "impact", rows: d.rows, href: (r) => `#state/${r.area_code}`, cols: [{ h: "State", v: (r) => r.name, f: (r) => html`<a href="#state/${r.area_code}">${r.name}</a>` }, { h: "Deaths", v: (r) => r.deaths, num: true }, { h: "Displaced", v: (r) => r.displaced, num: true }, { h: "Affected per 100,000", v: (r) => r.affected_per100k, num: true }] }), { sub: "Manual entry with a second check; the release used is recorded" })}
      ${card("Urgent needs: assessed areas only", html`${callout("Not national coverage", d.dtm_note)}${table({ name: "dtm", rows: d.dtm, cols: [{ h: "State", v: (r) => r.state }, { h: "Location", v: (r) => r.location }, { h: "People affected", v: (r) => r.people_affected, num: true }, { h: "Urgent need", v: (r) => r.urgent_need }, { h: "Report date", v: (r) => r.report_date }] })}`)}</div>` };
  },

  async state({ arg, q }) {
    const meta = await get("/api/meta"), code = arg || meta.states[0].area_code, [p, geo, lg] = await Promise.all([get(`/api/profile/state/${code}`), get(`/api/boundaries/lga?state=${code}`), get(`/api/lgas?state=${code}`)]);
    const ix = p.index || {}, dim = (d) => p.values.filter((v) => v.dimension === d), vt = (rows) => table({ name: "state_" + code, csv: false, rows, cols: [{ h: "Indicator", v: (r) => r.name }, { h: "Value", v: (r) => r.value, num: true, f: (r) => html`<span title="${r.release} · loaded ${r.loaded_date} · checked by ${r.checked_by}">${val(r.value, r.unit)}</span>` }, { h: "Period", v: (r) => r.period }] });
    const flags = Object.fromEntries(lg.rows.map((r) => [r.area_code, r.lga_flood_flag])), nflag = lg.rows.filter((r) => r.lga_flood_flag === 1).length;
    const pts = (k) => p.disease.map((r) => ({ y: r[k], label: `${r.year} W${r.epi_week}`, tick: r.epi_week === 1 ? String(r.year) : "" }));
    return { html: html`${head("State", `State profile: ${p.area.name}`, "One printable page: index, dimensions, disease trends, vulnerability, impacts and a plain-language brief.", html`<div class="toolbar noprint"><label>State<select data-nav="state">${meta.states.map((s) => html`<option value="${s.area_code}" ${s.area_code === code ? raw("selected") : ""}>${s.name}</option>`)}</select></label><button class="btn ghost" onclick="print()">Print</button></div>`)}
      <div class="grid g2">${card("State Climate-Health Risk Index", html`${ix.risk == null ? html`<p class="stat">Insufficient data</p>` : html`<p class="stat">${num(ix.risk)}<small> / 10</small></p>`}
          ${[["Hazard", ix.hazard], ["Exposure", ix.exposure], ["Vulnerability", ix.vulnerability], ["Lack of coping capacity", ix.coping]].map(([l, v]) => html`<div class="mt"><div class="small" style="display:flex;justify-content:space-between"><span>${l}</span><b>${num(v)}</b></div>${bar(v)}</div>`)}
          <p class="prov mt">Data completeness ${Math.round((ix.completeness || 0) * 100)}% ${chips(ix.flags)}</p>`)}
        ${card("Plain-language brief", html`<div class="brief"><span class="badge ${p.brief.status === "APPROVED" ? "ok" : "draft"}">${p.brief.status}</span> <span class="badge ${p.brief.verified ? "ok" : "bad"}">${p.brief.verified ? "Numbers verified against the database" : "Unverified numbers: " + p.brief.unmatched.join(", ")}</span><p>${p.brief.text}</p>${p.brief.approved_by ? html`<p class="prov">Approved by ${p.brief.approved_by} on ${p.brief.approved_at}</p>` : ""}</div>
          <p class="noprint mt"><button class="btn sm" data-approve="${p.brief.key}" ${p.brief.verified ? "" : raw("disabled")}>Approve brief</button></p>`, { sub: "Written only from database numbers" })}</div>
      ${card("Disease trend: cholera", p.disease.length ? html`${lineChart({ series: [{ name: "Suspected", points: pts("suspected") }, { name: "Confirmed", points: pts("confirmed") }], aria: "Cholera cases per week" })}<p class="prov">${p.disease_note} Latest version shown.</p>` : html`<p class="empty">${p.disease_note}</p>`)}
      <div class="grid g3">${card("Vulnerability", vt(dim("vulnerability")), { sub: "State level" })}${card("Hazard and exposure", vt([...dim("hazard"), ...dim("exposure")]), { sub: "State level" })}${card("Coping capacity", html`${callout("Mapped facilities only", p.caveat)}${vt(dim("coping"))}`)}</div>
      <div class="grid g2">${card("Population and impact", vt(dim("context")))}${card(`LGAs in ${p.area.name}`, html`${mapSvg(geo, { values: flags, fill: (c, v) => v == null ? null : v ? ramp(.9) : ramp(.12), href: (c) => `#lga/${c}`, aria: "LGAs named high flood risk", tip: (c, n, v) => `${n}: ${v ? "high flood risk" : "not flagged"}` })}<div class="legend"><span><i class="sw" style="background:${ramp(.9)}"></i>Named high flood risk (${nflag})</span><span><i class="sw" style="background:${ramp(.12)}"></i>Not flagged</span></div>`, { sub: "Click an LGA for its profile" })}</div>
      ${p.dtm.length ? card("Assessed locations (IOM DTM)", html`${callout("Assessed areas only", "Not state coverage and never summed.")}${table({ name: "dtm_" + code, csv: false, rows: p.dtm, cols: [{ h: "Location", v: (r) => r.location }, { h: "People affected", v: (r) => r.people_affected, num: true }, { h: "Urgent need", v: (r) => r.urgent_need }] })}`) : ""}` };
  },

  async lga({ arg, q }) {
    const meta = await get("/api/meta"), code = arg || "NG001-001", st = code.split("-")[0], [p, geo, lg] = await Promise.all([get(`/api/profile/lga/${code}`), get(`/api/boundaries/lga?state=${st}`), get(`/api/lgas?state=${st}`)]);
    const flags = Object.fromEntries(lg.rows.map((r) => [r.area_code, r.lga_flood_flag]));
    return { html: html`${head("LGA (spatial layers only)", `LGA profile: ${p.area.name}`, `${p.area.state} state. Exposure and access indicators and the outlook flag.`, html`<div class="toolbar noprint"><label>State<select data-nav="lga-state">${meta.states.map((s) => html`<option value="${s.area_code}" ${s.area_code === st ? raw("selected") : ""}>${s.name}</option>`)}</select></label>
        <label>LGA<select data-nav="lga">${lg.rows.map((r) => html`<option value="${r.area_code}" ${r.area_code === code ? raw("selected") : ""}>${r.name}</option>`)}</select></label><button class="btn ghost" onclick="print()">Print</button></div>`)}
      ${callout("No LGA risk score exists", p.note, "info")}${callout("Mapped facilities only", p.caveat)}
      <div class="grid g2">${card("Indicators", table({ name: "lga_" + code, csv: false, rows: p.values, cols: [{ h: "Indicator", v: (r) => r.name }, { h: "Value", v: (r) => r.value, num: true, f: (r) => html`<span title="${r.release} · loaded ${r.loaded_date} · checked by ${r.checked_by}">${val(r.value, r.unit)}</span>` }, { h: "Period", v: (r) => r.period }] }), { sub: "Hover a value for its source" })}
        <div>${card("Where it sits in the state", html`${mapSvg(geo, { values: flags, active: code, fill: (c, v) => v == null ? null : v ? ramp(.9) : ramp(.12), href: (c) => `#lga/${c}`, aria: "LGA location", tip: (c, n, v) => `${n}: ${v ? "high flood risk" : "not flagged"}` })}<div class="legend"><span><i class="sw" style="background:${ramp(.9)}"></i>Named high flood risk</span><span><i class="sw" style="background:${ramp(.12)}"></i>Not flagged</span></div>`)}
          ${card("Plain-language brief", html`<div class="brief"><span class="badge ${p.brief.status === "APPROVED" ? "ok" : "draft"}">${p.brief.status}</span> <span class="badge ${p.brief.verified ? "ok" : "bad"}">${p.brief.verified ? "Numbers verified" : "Unverified numbers"}</span><p>${p.brief.text}</p></div><p class="noprint mt"><button class="btn sm" data-approve="${p.brief.key}" ${p.brief.verified ? "" : raw("disabled")}>Approve brief</button></p>`)}</div></div>` };
  },

  async gaps() {
    const d = await get("/api/gaps");
    const cov = (r) => html`${r.coverage.map((c) => html`<div class="small" style="min-width:150px">${c.level.toUpperCase()} ${c.covered} / ${c.expected}${bar(c.covered, c.expected)}</div>`)}`;
    return { html: html`${head("All", "Data gaps", "Coverage, latest data, validation status and missing states for every indicator. A gap is shown as a gap, never estimated.")}
      ${card("Coverage by indicator", table({ name: "data_gaps", rows: d.rows, cols: [{ h: "Indicator", v: (r) => r.name }, { h: "Used in index", v: (r) => r.in_index ? "Yes" : "No" }, { h: "Coverage", v: (r) => r.coverage[0] ? r.coverage[0].covered / r.coverage[0].expected : 0, f: cov }, { h: "Latest period", v: (r) => r.latest }, { h: "Status", v: (r) => r.status, f: (r) => html`<span class="badge ${/published/.test(r.status || "") ? "ok" : "draft"}">${r.status || "none"}</span>` }, { h: "Loaded", v: (r) => r.loaded }, { h: "Checked by", v: (r) => r.checked_by }] }))}
      ${card("States missing an index input", Object.keys(d.missing).length ? html`${Object.entries(d.missing).map(([k, v]) => html`<p><b>${k}</b><br><span class="muted">${v.join(", ")}</span></p>`)}<p class="prov">Where an indicator is missing, the dimension uses the average of those available and the state is marked. If half or more are missing, no index is shown.</p>` : html`<p class="empty">No gaps.</p>`)}` };
  },

  async review() {
    const d = await get("/api/review");
    return { html: html`${head("All", "Review queue", d.note)}${callout("Demo access", "Approving or rejecting needs your name and the admin token (default demo token: demo-admin). Set ATLAS_ADMIN_TOKEN on the backend and replace this with real authentication before going live.", "info")}
      ${d.batches.length ? d.batches.map((b) => card(b.title, html`<p class="muted small">${b.publisher} · period ${b.period_covered} · published ${b.published_date} · ${b.rows.length} values</p>
          <div class="grid g2"><div><h3>Automatic checks</h3>${b.checks.map((c) => html`<p class="check"><i style="color:var(--${c.ok ? "ok" : "bad"})">${c.ok ? "\u2713" : "\u2717"}</i>${c.name}</p>`)}</div>
          <div>${table({ name: b.release_id, csv: false, rows: b.rows, cols: [{ h: "Area", v: (r) => r.area }, { h: "Indicator", v: (r) => r.indicator_id }, { h: "Value", v: (r) => r.value, num: true }, { h: "Status", v: (r) => r.status }] })}</div></div>
          <div class="tools"><span></span><span><button class="btn danger sm" data-review="reject" data-id="${b.release_id}">Reject</button> <button class="btn sm" data-review="approve" data-id="${b.release_id}">Approve and publish</button></span></div>`)) : html`<p class="empty">Nothing is waiting for review.</p>`}` };
  },

  async methods() {
    const [m, s] = await Promise.all([get("/api/meta"), get("/api/sensitivity")]);
    const lim = [["NCDC data arrives weeks after events and may be revised", "Report week, publication date and version shown on every chart"], ["Disease and survey data are published by state, not LGA", "Two-level design: no LGA risk score exists"], ["GRID3 facility list is incomplete", "Labelled mapped facilities; caveat beside every access figure"], ["NDHS is collected every few years", "Survey year shown; updated when a new round is published"], ["Food security analysis does not cover every state", "Shown only for covered states; missing-data rule applied"], ["IOM DTM covers assessed locations only", "Labelled assessed areas; never summed into national totals"], ["NEMA figures come from a dashboard and press releases", "Manual entry with a second check; release recorded"], ["Climate-disease patterns are correlations", "Labelled exploratory; at least three seasons required"], ["Satellite and reanalysis data are coarse", "Used to compare areas and years, not exact local values"]];
    return { html: html`${head("All", "Methods and downloads", m.note)}
      <div class="grid g2">${card("State Climate-Health Risk Index", html`<p>Risk = (Hazard × Exposure × Vulnerability × Lack of coping capacity)<sup>1/4</sup>, a geometric mean on a 0 to 10 scale, as in the INFORM method.</p><ol><li>Each indicator is capped at the 5th and 95th percentile across states, then scaled 0 to 10 (reversed when higher is better).</li><li>Indicators are averaged with equal weights within each dimension.</li><li>If an indicator is missing, the dimension uses the average of those available and the state is marked. If half or more are missing, no index is shown.</li><li>The season-ahead run replaces hazard inputs with NIHSA flags and NiMet categories.</li></ol>`)}
        ${card("Downloads and API", html`<p>${["indicator_value", "index_result", "disease_report", "indicator", "source"].map((t) => html`<a class="btn ghost sm" href="${API}/api/export/${t}.csv">${t}.csv</a> `)}</p><p class="small muted">Boundaries are approximate defaults until official GRID3 or OCHA files are loaded.</p><p><a href="${API}/api/docs">API reference</a> · <a href="${API}/health">Health check</a></p>`)}</div>
      ${card("Indicators", table({ name: "indicators", rows: m.indicators, cols: [{ h: "Indicator", v: (r) => r.name }, { h: "Dimension", v: (r) => r.dimension }, { h: "Direction", v: (r) => r.direction.replace("_", " ") }, { h: "Published at", v: (r) => r.allowed_levels }, { h: "Source", v: (r) => r.source_id }] }))}
      ${card("Sensitivity: how rankings move under other weights", table({ name: "sensitivity", rows: s.rows, cols: [{ h: "State", v: (r) => r.name }, { h: "Equal", v: (r) => r.equal, num: true }, { h: "Hazard ×2", v: (r) => r.hazardx2, num: true }, { h: "Exposure ×2", v: (r) => r.exposurex2, num: true }, { h: "Vulnerability ×2", v: (r) => r.vulnerabilityx2, num: true }, { h: "Coping ×2", v: (r) => r.copingx2, num: true }] }), { sub: "Rank 1 = highest risk" })}
      ${card("Known limitations and how the Atlas handles them", table({ name: "limitations", csv: false, rows: lim.map(([a, b]) => ({ a, b })), cols: [{ h: "Limitation", v: (r) => r.a }, { h: "Response", v: (r) => r.b }] }))}` };
  },
};

/* ---------- actions wired from main.js ---------- */
export async function approveBrief(key) {
  const v = await form("Approve brief", [{ name: "reviewer", label: "Your name" }, { name: "token", label: "Admin token", type: "password" }], "Approve"); if (!v) return;
  try { await post("/api/brief/approve", { key, reviewer: v.reviewer }, v.token); return true; } catch (e) { alert(e.message); }
}
export async function decideBatch(id, action) {
  const v = await form(action === "approve" ? "Approve and publish batch" : "Reject batch", [{ name: "reviewer", label: "Your name" }, { name: "token", label: "Admin token", type: "password" }], action === "approve" ? "Approve" : "Reject", action === "reject"); if (!v) return;
  try { await post(`/api/review/${id}/${action}`, { reviewer: v.reviewer }, v.token); return true; } catch (e) { alert(e.message); }
}
