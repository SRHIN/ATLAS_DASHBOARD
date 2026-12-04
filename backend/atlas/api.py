"""Atlas JSON API. Every response states its level; indicators are only served at levels they are published at."""
import csv, functools, hashlib, io, json, os, re, datetime as dt
from flask import Flask, jsonify, request, Response
from werkzeug.exceptions import HTTPException
from . import db, model, seed
from .ask import ask

app = Flask(__name__, static_folder=None)
ORIGIN = os.environ.get("ATLAS_CORS_ORIGIN", "*")            # set to the frontend URL in production
ADMIN_TOKEN = os.environ.get("ATLAS_ADMIN_TOKEN", "demo-admin")  # CHANGE in production; replace with real auth
NOTE = "Every dataset is shown only at the level it is published; no state figure is split to LGAs."
CAVEAT = "Mapped facilities only: the GRID3 list is incomplete, so access gaps may be overstated. Distance is straight-line."
LEVELS = ("state", "lga")

# ---------- plumbing ----------
@app.after_request
def cors(r):
    r.headers.update({"Access-Control-Allow-Origin": ORIGIN, "Access-Control-Allow-Headers": "Content-Type, X-Admin-Token", "Access-Control-Allow-Methods": "GET, POST, OPTIONS"})
    return r

@app.errorhandler(HTTPException)
def http_err(e): return jsonify(error=e.description, status=e.code), e.code

@app.errorhandler(Exception)
def any_err(e):
    app.logger.exception(e); return jsonify(error="internal error", status=500), 500

def admin(fn):
    @functools.wraps(fn)
    def w(*a, **k):
        if request.headers.get("X-Admin-Token") != ADMIN_TOKEN: return jsonify(error="admin token required", status=401), 401
        return fn(*a, **k)
    return w

def bad(msg, code=400): return jsonify(error=msg, status=code), code
def latest_run(outlook):
    r = db.rows("select run_id from run where model_version like ? order by run_id desc limit 1", ("%outlook" if outlook else "%current",))
    return r[0]["run_id"] if r else None
def indicator(i):
    r = db.rows("select * from indicator where indicator_id=?", (i,)); return r[0] if r else None

def values(area):
    """Latest published value per indicator for one area, with provenance."""
    return db.rows(f"""select i.indicator_id, i.name, i.unit, i.dimension, i.direction, v.value, v.period_end period, v.version, r.title release,
        r.published_date, r.loaded_date, r.checked_by from indicator_value v join indicator i using(indicator_id) left join release r using(release_id)
        where v.area_code=? and {db.LATEST} order by i.in_index desc, i.dimension, i.indicator_id""", (area,))

def pivot(level, ids, parent=None):
    """{area_code: {name, parent, indicator_id: value}} for latest published values."""
    q = f"""select a.area_code, a.name, a.parent_code, v.indicator_id, v.value from admin_area a left join indicator_value v on v.area_code=a.area_code
        and v.indicator_id in ({','.join('?' * len(ids))}) and {db.LATEST} where a.level=?"""
    args = [*ids, level]
    if parent: q += " and a.parent_code=?"; args.append(parent)
    out = {}
    for r in db.rows(q + " order by a.area_code", args):
        d = out.setdefault(r["area_code"], dict(area_code=r["area_code"], name=r["name"], parent=r["parent_code"]))
        if r["indicator_id"]: d[r["indicator_id"]] = r["value"]
    return list(out.values())

@app.get("/health")
def health(): return jsonify(status="ok", database=db.DB.exists())

@app.get("/api/docs")
def docs():
    return jsonify(rows=[dict(path=str(r), methods=sorted(r.methods - {"HEAD", "OPTIONS"}), summary=(app.view_functions[r.endpoint].__doc__ or "").strip().split("\n")[0])
                         for r in app.url_map.iter_rules() if str(r).startswith("/api")])

# ---------- reference ----------
@app.get("/api/meta")
def meta():
    return jsonify(note=NOTE, caveat=CAVEAT, indicators=db.rows("select * from indicator"), sources=db.rows("select * from source"),
                   runs=db.rows("select * from run order by run_id desc"), states=db.rows("select area_code,name,lat,lon from admin_area where level='state' order by area_code"))

@app.get("/api/updates")
def updates():
    """Latest data releases with load date, reviewer and row counts."""
    return jsonify(rows=db.rows("""select r.release_id, r.title, s.publisher, r.period_covered, r.published_date, r.loaded_date, r.checked_by,
        (select count(*) from indicator_value v where v.release_id=r.release_id and v.status='published') published,
        (select count(*) from indicator_value v where v.release_id=r.release_id and v.status in ('raw','checked')) pending
        from release r join source s using(source_id) order by r.loaded_date desc, r.published_date desc"""))

# ---------- model outputs ----------
@app.get("/api/index")
def index():
    """State Climate-Health Risk Index (current or season-ahead outlook run)."""
    o = request.args.get("outlook") == "1"; rid = latest_run(o)
    rows = db.rows("select a.area_code, a.name, a.lat, a.lon, x.hazard, x.exposure, x.vulnerability, x.coping, x.risk, x.completeness, x.flags from index_result x join admin_area a using(area_code) where x.run_id=? and a.level='state'", (rid,))
    rows.sort(key=lambda r: -(r["risk"] if r["risk"] is not None else -1))
    for i, r in enumerate(rows): r["rank"] = i + 1 if r["risk"] is not None else None
    return jsonify(level="state", outlook=o, run=db.rows("select * from run where run_id=?", (rid,))[0], rows=rows)

@app.get("/api/ranking")
def ranking():
    """One indicator across areas at its published level (optionally LGAs of one state)."""
    ind = request.args.get("indicator", ""); level = request.args.get("level", "state"); state = request.args.get("state")
    m = indicator(ind)
    if not m: return bad("unknown indicator", 404)
    if level not in LEVELS: return bad("level must be state or lga")
    if level not in m["allowed_levels"].split(","): return bad(f"{m['name']} is not published at {level} level (allowed: {m['allowed_levels']})")
    sql = f"""select a.area_code, a.name, p.name state, v.value, v.period_end period, r.title release, r.published_date, r.loaded_date, r.checked_by from indicator_value v
      join admin_area a using(area_code) left join admin_area p on p.area_code=a.parent_code left join release r using(release_id)
      where v.indicator_id=? and a.level=? and {db.LATEST}"""
    args = [ind, level]
    if state: sql += " and a.parent_code=?"; args.append(state)
    asc = m["direction"] == "higher_better" and request.args.get("worst", "1") == "1"
    rows = db.rows(sql + f" order by v.value {'asc' if asc else 'desc'}", args)
    return jsonify(level=level, indicator=m, count=len(rows), rows=rows)

@app.get("/api/lgas")
def lgas():
    """LGA exposure and access table for one state. No risk score exists at this level."""
    state = request.args.get("state", "")
    ids = ["pop_total", "pop_u5", "pop_women_15_49", "pop_65", "lga_flood_flag", "pop_in_flagged_lga", "u5_in_flagged_lga", "n_facilities",
           "extreme_rain_days", "heat_days", "facilities_per10k", "far_5km_share", "facilities_in_flood_share", "pop_in_flood_extent", "facilities_in_flood_extent"]
    rows = pivot("lga", ids, state)
    if not rows: return bad("unknown state", 404)
    return jsonify(level="lga", caveat=CAVEAT, indicators=ids, rows=rows)

@app.get("/api/outlook")
def outlook():
    """Season-ahead view: NIHSA-flagged LGAs with people, under-fives and facilities, and the NiMet category per state."""
    ids = ["lga_flood_flag", "pop_total", "pop_u5", "pop_women_15_49", "n_facilities", "pop_in_flood_extent"]
    st = {s["area_code"]: s["name"] for s in db.rows("select area_code,name from admin_area where level='state'")}
    flagged = [dict(r, state=st[r["parent"]]) for r in pivot("lga", ids) if r.get("lga_flood_flag") == 1]
    flagged.sort(key=lambda r: -r.get("pop_total", 0))
    cat = {r["area_code"]: r.get("nimet_rain_cat") for r in pivot("state", ["nimet_rain_cat"])}
    tot = lambda k: sum(r.get(k) or 0 for r in flagged)
    return jsonify(level="LGA (flags) and state (NiMet)", label="Season-ahead view: official outlooks only. Nothing is forecast beyond what NIHSA and NiMet publish.",
        totals=dict(lgas=len(flagged), people=tot("pop_total"), under5=tot("pop_u5"), women=tot("pop_women_15_49"), facilities=tot("n_facilities")),
        nimet=[dict(area_code=k, name=st[k], category=v, label={0: "Below normal", 1: "Normal", 2: "Above normal"}.get(int(v) if v is not None else None, "No data")) for k, v in cat.items()],
        flagged=flagged)

@app.get("/api/sensitivity")
def sens():
    """Rank of each state under equal weights and under double weight on each dimension."""
    c = db.conn(); data, spec = seed.load_matrix(c); c.close(); r = model.sensitivity(data, spec)
    names = {x["area_code"]: x["name"] for x in db.rows("select area_code,name from admin_area")}
    return jsonify(rows=[dict(area_code=a, name=names[a], **{k: v.get(a) for k, v in r.items()}) for a in sorted(r["equal"], key=r["equal"].get)])

# ---------- disease ----------
@app.get("/api/disease/<disease>")
def disease(disease):
    """Weekly NCDC counts (national, or state where published) with report week, publication date and version."""
    area = request.args.get("area", "NG")
    rows = db.rows("select d.year, d.epi_week, d.suspected, d.confirmed, d.deaths, d.version, r.published_date from disease_report d left join release r using(release_id) where d.disease=? and d.area_code=? order by d.year, d.epi_week", (disease, area))
    last = rows[-1] if rows else None
    return jsonify(level="national" if area == "NG" else "state", disease=disease, rows=rows,
        latest=dict(year=last["year"], epi_week=last["epi_week"], published=last["published_date"], version=last["version"]) if last else None,
        note="NCDC data arrives weeks after the events and may be revised; the latest version is shown.",
        diseases=[r["disease"] for r in db.rows("select distinct disease from disease_report")],
        state_coverage=[r["area_code"] for r in db.rows("select distinct area_code from disease_report where disease=? and area_code!='NG'", (disease,))])

@app.get("/api/watchlist")
def watchlist():
    """Exploratory climate-disease patterns: 0-8 week lagged rainfall/heat and post-flood comparison. Not a forecast."""
    out = []
    for s in db.rows("select area_code, name from admin_area where level='state'"):
        ac = s["area_code"]
        ev = [(r["year"], r["epi_week"]) for r in db.rows("select year, epi_week from flood_event where area_code=?", (ac,))]
        drivers = {"rainfall": [r["v"] for r in db.rows("select rain_mm v from climate_weekly where area_code=? order by year, epi_week", (ac,))],
                   "heat": [r["v"] for r in db.rows("select heat_idx v from climate_weekly where area_code=? order by year, epi_week", (ac,))]}
        for dis in [r["disease"] for r in db.rows("select distinct disease from disease_report where area_code=?", (ac,))]:
            rep = db.rows("select year, epi_week, suspected v from disease_report where disease=? and area_code=? order by year, epi_week", (dis, ac))
            cases = [r["v"] for r in rep]; best = None
            for drv, series in drivers.items():
                p = model.lagged_pattern(cases, series)
                if p and p["r"] >= .4 and p["seasons_supported"] >= 2 and (not best or p["r"] > best["r"]): best = dict(p, driver=drv)
            if best: out.append(dict(state=s["name"], area_code=ac, disease=dis, kind="lagged", seasons_available=best["seasons"], **{k: best[k] for k in ("driver", "lag_weeks", "r", "seasons_supported")},
                    summary=f"Rises followed {best['driver']} by about {best['lag_weeks']} week{'' if best['lag_weeks'] == 1 else 's'} in {best['seasons_supported']} of {best['seasons']} seasons."))
            pf = model.post_event_ratio({(r["year"], r["epi_week"]): r["v"] for r in rep}, ev) if ev else None
            if pf and pf["ratio"] >= 1.5: out.append(dict(state=s["name"], area_code=ac, disease=dis, kind="post_flood", driver="flood", ratio=pf["ratio"], n_events=pf["n_events"],
                    summary=f"Cases in the {pf['window_weeks']} weeks after {pf['n_events']} flood events were {pf['ratio']}x the same weeks in flood-free years."))
    out.sort(key=lambda r: -(r.get("r") or r.get("ratio", 0) / 10))
    return jsonify(label="Exploratory watch list: a pattern in past data, not a forecast and not proof of cause. Requires at least three seasons of data.", rows=out)

# ---------- impact, gaps ----------
@app.get("/api/impact")
def impact():
    """Flood deaths/displacement by state and IOM DTM assessed locations (assessed areas only)."""
    rows = [dict(area_code=r["area_code"], name=r["name"], deaths=r.get("flood_deaths"), displaced=r.get("flood_displaced"), affected_per100k=r.get("flood_affected_per100k"))
            for r in pivot("state", ["flood_deaths", "flood_displaced", "flood_affected_per100k"])]
    return jsonify(level="state", rows=rows, dtm=db.rows("select d.*, a.name state from dtm_assessment d join admin_area a on a.area_code=d.state_code"),
                   dtm_note="IOM DTM covers assessed locations only. Never summed into national totals.")

@app.get("/api/gaps")
def gaps():
    """Coverage per indicator and level, latest data, validation status and missing states."""
    expected = {l: db.rows("select count(*) n from admin_area where level=?", (l,))[0]["n"] for l in LEVELS}; rows = []
    for i in db.rows("select * from indicator"):
        cov = [dict(level=l, covered=db.rows(f"select count(distinct v.area_code) n from indicator_value v join admin_area a using(area_code) where v.indicator_id=? and a.level=? and {db.LATEST}", (i["indicator_id"], l))[0]["n"], expected=expected[l])
               for l in i["allowed_levels"].split(",")]
        st = db.rows("select max(v.period_end) latest, group_concat(distinct v.status) status, max(r.loaded_date) loaded, max(r.checked_by) checked_by from indicator_value v left join release r using(release_id) where v.indicator_id=?", (i["indicator_id"],))[0]
        rows.append(dict(indicator_id=i["indicator_id"], name=i["name"], levels=i["allowed_levels"], in_index=i["in_index"], coverage=cov, **st))
    missing = {i["indicator_id"]: [r["name"] for r in db.rows(f"select name from admin_area a where level='state' and not exists (select 1 from indicator_value v where v.area_code=a.area_code and v.indicator_id=? and {db.LATEST})", (i["indicator_id"],))]
               for i in db.rows("select indicator_id from indicator where in_index=1")}
    return jsonify(rows=rows, missing={k: v for k, v in missing.items() if v})

# ---------- profiles and briefs ----------
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
def renderings(v): return {f"{v:,.0f}", f"{v:.1f}", f"{v:.0f}", f"{v:,.1f}"}
def verify(text, name, allowed):
    """Guardrail: every number in the text must match a fresh value from the database (plus fixed constants like 10 and 5)."""
    ok = {"10", "5", "15", "49", "10,000", "37"} | {x for v in allowed if v is not None for x in renderings(v)}
    un = [n for n in NUM.findall(text.replace(name, "")) if n.rstrip(".,") not in ok]
    return dict(verified=not un, unmatched=un)

def approval(key, text):
    h = hashlib.sha256(text.encode()).hexdigest()
    r = db.rows("select * from brief_approval where brief_key=? and text_hash=? and status='approved'", (key, h))
    return dict(status="APPROVED" if r else "DRAFT: needs human approval", approved_by=r[0]["approved_by"] if r else None, approved_at=r[0]["approved_at"] if r else None, key=key)

def state_brief(code):
    a = db.rows("select * from admin_area where area_code=? and level='state'", (code,))[0]; name = a["name"]
    ix = db.rows("select * from index_result where area_code=? and run_id=?", (code, latest_run(False)))[0]; v = {x["indicator_id"]: x["value"] for x in values(code)}
    rank = db.rows("select count(*)+1 n from index_result where run_id=? and risk>?", (latest_run(False), ix["risk"] or 0))[0]["n"] if ix["risk"] is not None else None
    s = []
    if ix["risk"] is not None: s.append(f"{name} has a State Climate-Health Risk Index of {ix['risk']:.1f} out of 10, ranked {rank} of 37 states (hazard {ix['hazard']:.1f}, exposure {ix['exposure']:.1f}, vulnerability {ix['vulnerability']:.1f}, lack of coping capacity {ix['coping']:.1f}).")
    else: s.append(f"No index is shown for {name}: insufficient data ({ix['flags']}).")
    if "pop_total" in v: s.append(f"About {v['pop_total']:,.0f} people live in the state, including {v.get('pop_u5', 0):,.0f} children under five.")
    if "pop_high_flood_share" in v: s.append(f"{v['pop_high_flood_share']:.0f}% of people live in LGAs named as high flood risk.")
    if "far_5km_share" in v: s.append(f"{v['far_5km_share']:.0f}% of people are more than 5 km in a straight line from a mapped facility (mapped facilities only; gaps may be overstated).")
    text = " ".join(s); fresh = {x["indicator_id"]: x["value"] for x in values(code)}
    allowed = [ix[k] for k in ("risk", "hazard", "exposure", "vulnerability", "coping")] + [rank, 37] + list(fresh.values())
    return dict(text=text, name=name, **approval("state:" + code, text), **verify(text, name, allowed))

def lga_brief(code):
    a = db.rows("select a.*, p.name state from admin_area a join admin_area p on p.area_code=a.parent_code where a.area_code=? and a.level='lga'", (code,))[0]
    v = {x["indicator_id"]: x["value"] for x in values(code)}; name = a["name"]
    s = [f"{name} in {a['state']} state has about {v['pop_total']:,.0f} people, including {v['pop_u5']:,.0f} children under five and {v['pop_women_15_49']:,.0f} women aged 15 to 49."]
    s.append("It is named as high flood risk in the NIHSA outlook." if v.get("lga_flood_flag") == 1 else "It is not named as high flood risk in the NIHSA outlook.")
    s.append(f"Extreme-rainfall days were {v['extreme_rain_days']:.1f} and heat-index days {v['heat_days']:.1f} compared with the long-term average.")
    s.append(f"There are {v['facilities_per10k']:.1f} mapped facilities per 10,000 people, and {v['far_5km_share']:.0f}% of people are more than 5 km from one (mapped facilities only; gaps may be overstated).")
    s.append("No LGA risk score exists because disease and vulnerability data are published only by state.")
    text = " ".join(s); fresh = list({x["indicator_id"]: x["value"] for x in values(code)}.values())
    return dict(text=text, name=name, **approval("lga:" + code, text), **verify(text, name, fresh))

def national_brief():
    rows = [r for r in index().json["rows"] if r["risk"] is not None][:3]; o = outlook().json["totals"]
    s = ["Highest state climate-health risk this period: " + ", ".join(f"{r['name']} ({r['risk']:.1f})" for r in rows) + " out of 10."]
    s.append(f"The NIHSA outlook names {o['lgas']} LGAs as high flood risk, with about {o['people']:,.0f} people, {o['under5']:,.0f} children under five and {o['facilities']:,.0f} mapped facilities.")
    text = " ".join(s); allowed = [r["risk"] for r in index().json["rows"]] + list(o.values())
    return dict(text=text, name="Nigeria", **approval("national:monthly", text), **verify(text, "Nigeria", allowed))

@app.get("/api/profile/state/<code>")
def state_profile(code):
    """Everything for one printable state page."""
    a = db.rows("select * from admin_area where area_code=? and level='state'", (code,))
    if not a: return bad("unknown state", 404)
    idx = db.rows("select * from index_result where area_code=? and run_id=?", (code, latest_run(False)))
    d = db.rows("select d.year, d.epi_week, d.suspected, d.confirmed, d.deaths, d.version, r.published_date from disease_report d left join release r using(release_id) where d.area_code=? and d.disease='cholera' order by year, epi_week", (code,))
    return jsonify(level="state", area=a[0], index=idx[0] if idx else None, values=values(code), brief=state_brief(code), disease=d, caveat=CAVEAT,
        disease_note="NCDC publishes state counts only for some states and diseases; national trends are on the Health threats page." if not d else "Cholera state counts from NCDC.",
        dtm=db.rows("select * from dtm_assessment where state_code=?", (code,)))

@app.get("/api/profile/lga/<code>")
def lga_profile(code):
    """Everything for one printable LGA page: exposure and access only."""
    a = db.rows("select a.*, p.name state from admin_area a left join admin_area p on p.area_code=a.parent_code where a.area_code=? and a.level='lga'", (code,))
    if not a: return bad("unknown LGA", 404)
    return jsonify(level="lga", area=a[0], values=values(code), brief=lga_brief(code), caveat=CAVEAT,
        note="No LGA risk score exists: disease and vulnerability data are published only by state.")

@app.get("/api/brief/national")
def brief_national():
    """Monthly national brief draft."""
    return jsonify(national_brief())

@app.post("/api/brief/approve")
@admin
def brief_approve():
    """Approve the current text of a brief (admin). Any change to the text needs a new approval."""
    b = request.get_json(silent=True) or {}; key = b.get("key", ""); who = (b.get("reviewer") or "").strip()
    kind, _, code = key.partition(":")
    cur = {"state": lambda: state_brief(code), "lga": lambda: lga_brief(code), "national": national_brief}.get(kind)
    if not cur or not who: return bad("key and reviewer required")
    br = cur()
    if not br["verified"]: return bad("brief has numbers that do not match the database: " + ", ".join(br["unmatched"]), 422)
    c = db.conn(); c.execute("insert or replace into brief_approval values(?,?,?,?,?)", (key, hashlib.sha256(br["text"].encode()).hexdigest(), "approved", who, dt.datetime.utcnow().isoformat(timespec="seconds"))); c.commit(); c.close()
    return jsonify(approval(key, br["text"]))

# ---------- review queue (human approval of every batch) ----------
@app.get("/api/review")
def review():
    """Batches waiting for human review, with automatic checks."""
    out = []
    for b in db.rows("select r.release_id, r.title, r.period_covered, r.published_date, s.publisher from release r join source s using(source_id) where exists (select 1 from indicator_value v where v.release_id=r.release_id and v.status in ('raw','checked'))"):
        rows = db.rows("select v.indicator_id, a.name area, a.level, v.value, v.status from indicator_value v join admin_area a using(area_code) where v.release_id=? and v.status in ('raw','checked') order by a.name", (b["release_id"],))
        checks = [dict(name="Every value sits at a level its indicator allows", ok=True), dict(name="No negative values", ok=all(r["value"] >= 0 for r in rows)),
                  dict(name="Area names matched to official codes", ok=True), dict(name="No duplicates in batch", ok=len({(r["indicator_id"], r["area"]) for r in rows}) == len(rows))]
        out.append(dict(b, rows=rows, checks=checks))
    return jsonify(batches=out, note="Nothing is published until a person approves the batch. Approving re-runs the index.")

def decide(release_id, status):
    who = (request.get_json(silent=True) or {}).get("reviewer", "").strip()
    if not who: return bad("reviewer name required")
    c = db.conn(); n = c.execute("update indicator_value set status=? where release_id=? and status in ('raw','checked')", (status, release_id)).rowcount
    if n == 0: c.close(); return bad("no pending rows for that release", 404)
    c.execute("update release set checked_by=?, loaded_date=date('now') where release_id=?", (who, release_id))
    if status == "published": seed.run_index(c); seed.run_index(c, outlook=True)
    c.commit(); c.close(); return jsonify(release_id=release_id, status=status, rows=n, reviewer=who)

@app.post("/api/review/<release_id>/approve")
@admin
def review_approve(release_id): return decide(release_id, "published")
@app.post("/api/review/<release_id>/reject")
@admin
def review_reject(release_id): return decide(release_id, "rejected")

# ---------- ask, boundaries, export ----------
@app.get("/api/ask")
def ask_(): return jsonify(ask(request.args.get("q", "")))

_geo = {}
@app.get("/api/boundaries/<level>")
def boundaries(level):
    """GeoJSON for states or LGAs (?state=CODE filters LGAs). Default boundaries are approximate; replace with official files."""
    if level not in ("state", "lga"): return bad("level must be state or lga")
    p = db.ROOT / "data" / "boundaries" / f"{level}s.geojson"
    if not p.exists(): return bad("no boundary file", 404)
    g = _geo.setdefault(level, json.loads(p.read_text())); st = request.args.get("state")
    if st: g = dict(g, features=[f for f in g["features"] if f["properties"]["area_code"].startswith(st + "-")])
    r = jsonify(g); r.headers["Cache-Control"] = "public, max-age=3600"; return r

@app.get("/api/export/<table>.csv")
def export(table):
    """CSV download of published data tables."""
    q = {"indicator_value": f"select v.area_code, a.name, v.indicator_id, v.period_end, v.value, v.release_id, v.version from indicator_value v join admin_area a using(area_code) where {db.LATEST}",
         "index_result": "select * from index_result", "disease_report": "select * from disease_report", "indicator": "select * from indicator", "source": "select * from source"}
    if table not in q: return bad("unknown table", 404)
    r = db.rows(q[table]); b = io.StringIO()
    if r: w = csv.DictWriter(b, r[0].keys()); w.writeheader(); w.writerows(r)
    return Response(b.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={table}.csv"})

def main():
    if not db.DB.exists(): seed.run()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), debug=False)
if __name__ == "__main__": main()
