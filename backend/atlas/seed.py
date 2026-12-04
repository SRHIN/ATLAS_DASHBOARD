"""Builds data/atlas.db with DEFAULT (synthetic) data in the real schema, plus default boundaries.
NOT real figures. Each block below is what a loader in pipeline/ replaces once real data is approved."""
import json, datetime as dt
import numpy as np
from . import db, model, geom
from .geo import STATES, state_code

NORTH_E = {"Borno", "Yobe", "Adamawa", "Bauchi", "Gombe", "Taraba"}
FOOD = NORTH_E | {"Sokoto", "Zamfara", "Katsina", "Kano", "Kebbi", "Jigawa", "Kaduna"}  # Cadre Harmonise covers these only
FLOODY = {"Bayelsa", "Delta", "Rivers", "Anambra", "Kogi", "Benue", "Niger", "Taraba", "Adamawa", "Lagos", "Jigawa", "Kebbi", "Edo", "Cross River"}
CHOLERA_STATES = {"Borno", "Yobe", "Adamawa", "Bauchi", "Zamfara", "Kano", "Katsina", "Sokoto", "Bayelsa", "Lagos", "Kogi", "Gombe"}
MENINGITIS_STATES = {"Sokoto", "Zamfara", "Katsina", "Kebbi", "Jigawa", "Kano"}
SOURCES = [  # id, publisher, dataset, native level
 ("ncdc","NCDC","Weekly Epidemiological Report","national/state"),("nema","NEMA","Flood impact figures","state"),
 ("dtm","IOM DTM","Flood reports","assessed locations"),("nimet","NiMet","Seasonal Climate Prediction","state/zone"),
 ("nihsa","NIHSA","Annual Flood Outlook","state/LGA"),("chirps","CHIRPS","Satellite rainfall","grid to LGA"),
 ("era5","Copernicus C3S","ERA5 reanalysis","grid to LGA"),("worldpop","WorldPop/GRID3","Gridded population","grid to LGA"),
 ("grid3","GRID3","Health Facilities v2.0","points"),("ndhs","NPC","NDHS","state"),("ch","Cadre Harmonise","Food security","covered states"),
 ("glofas","Copernicus GloFAS","Flood forecasts","river basin to state"),("floodext","UNOSAT / Copernicus EMS","Observed flood extent","event footprint")]
PERIOD = {"ndhs": "2023-24", "ch": "2025 Jun-Aug", "ncdc": "2025", "nihsa": "2025 outlook", "nimet": "2025 outlook", "glofas": "latest 7 days"}
# id, name, unit, dimension, direction, allowed levels, in_index, source
IND = [
 ("flood_affected_per100k","People affected/displaced by floods per 100,000","per 100k","hazard","higher_worse","state",1,"nema"),
 ("extreme_rain_days","Extreme-rainfall days vs long-term average","days","hazard","higher_worse","state,lga",1,"chirps"),
 ("heat_days","Heat-index days above threshold vs average","days","hazard","higher_worse","state,lga",1,"era5"),
 ("pop_high_flood_share","Population in LGAs flagged high flood risk","%","exposure","higher_worse","state",1,"nihsa"),
 ("heatwave_person_days","Heatwave person-days, under-5s and over-65s","millions","exposure","higher_worse","state",1,"era5"),
 ("stunting","Stunting, children under five","%","vulnerability","higher_worse","state",1,"ndhs"),
 ("not_immunised","Children not fully immunised","%","vulnerability","higher_worse","state",1,"ndhs"),
 ("no_wash","Households without basic water or sanitation","%","vulnerability","higher_worse","state",1,"ndhs"),
 ("food_insecure_ph3","Population in food insecurity phase 3+","%","vulnerability","higher_worse","state",1,"ch"),
 ("cholera_per100k","Cholera cases per 100,000, last 52 weeks","per 100k","vulnerability","higher_worse","state",1,"ncdc"),
 ("facilities_per10k","Mapped health facilities per 10,000 people","per 10k","coping","higher_better","state,lga",1,"grid3"),
 ("far_5km_share","Population >5 km straight-line from nearest mapped facility","%","coping","higher_worse","state,lga",1,"grid3"),
 ("facilities_in_flood_share","Mapped facilities in flood-risk areas","%","coping","higher_worse","state,lga",1,"grid3"),
 ("pop_total","Population","people","context","context","state,lga",0,"worldpop"),
 ("pop_u5","Children under five","people","context","context","state,lga",0,"worldpop"),
 ("pop_women_15_49","Women aged 15-49","people","context","context","state,lga",0,"worldpop"),
 ("pop_65","People over 65","people","context","context","state,lga",0,"worldpop"),
 ("lga_flood_flag","Named high flood risk in NIHSA outlook (1=yes)","flag","context","context","lga",0,"nihsa"),
 ("pop_in_flagged_lga","People living in flagged LGAs","people","context","context","state,lga",0,"nihsa"),
 ("u5_in_flagged_lga","Children under five living in flagged LGAs","people","context","context","state,lga",0,"nihsa"),
 ("n_facilities","Mapped facilities","count","context","context","state,lga",0,"grid3"),
 ("nimet_rain_cat","NiMet seasonal rainfall category (0 below, 1 normal, 2 above normal)","category","hazard","higher_worse","state",0,"nimet"),
 ("flood_forecast_days","Forecast days above flood alert level, next 7 days","days","hazard","higher_worse","state",0,"glofas"),
 ("pop_in_flood_extent","People inside an observed flood extent","people","context","context","state,lga",0,"floodext"),
 ("facilities_in_flood_extent","Mapped facilities inside an observed flood extent","count","context","context","state,lga",0,"floodext"),
 ("flood_deaths","Flood deaths (latest season)","count","context","context","state",0,"nema"),
 ("flood_displaced","People displaced by floods (latest season)","people","context","context","state",0,"nema"),
]
P = "2025 season"

def run(seed=42):
    rng = np.random.default_rng(seed); prng = np.random.default_rng(seed + 1); c = db.init(); today = dt.date.today().isoformat()
    c.executemany("insert into source values(?,?,?,?,?,?)", [(a, b, d, "see source", n, "") for a, b, d, n in SOURCES])
    for s in SOURCES:
        c.execute("insert into release values(?,?,?,?,?,?,?)", (s[0] + "-2025", s[0], f"{s[2]} (default release)", PERIOD.get(s[0], P), "2025-11-01", today, "default-data"))
    c.executemany("insert into indicator values(?,?,?,?,?,?,?,?)", IND)
    src_of = {x[0]: x[7] for x in IND}
    c.execute("insert into admin_area values('NG','Nigeria','national',null,9.1,8.7)")
    # default boundaries: state cells, then LGA cells inside each state
    cells = geom.voronoi([(s[3], s[2]) for s in STATES], geom.OUTLINE); sfeat, lfeat = [], []
    lgas = {}
    for i, (name, n, lat, lon) in enumerate(STATES):
        sc = state_code(i); sfeat.append(geom.feature(sc, name, cells[i]))
        c.execute("insert into admin_area values(?,?,?,?,?,?)", (sc, name, "state", "NG", lat, lon))
        for a in {name, name.upper(), name + " State"}: c.execute("insert into area_alias values(?,?,?)", (a, sc, "ncdc"))
        pts = geom.scatter(cells[i], n, prng) if n > 1 else [(lon, lat)]
        lc = geom.voronoi(pts, cells[i]) if n > 1 else [cells[i]]
        north = min(max((lat - 5) / 8, 0), 1); fl = 1.0 if name in FLOODY else 0.0
        base = {"Lagos": 9e5, "Kano": 7e5, "FCT": 6e5}.get(name, 2.6e5); L = []
        for k in range(n):
            code = f"{sc}-{k+1:03d}"; pop = float(rng.lognormal(np.log(base), .55)); flag = int(rng.random() < .08 + .4 * fl)
            fac = max(1, round(pop / 1e4 * np.exp(rng.normal(.2 - .6 * north, .35))))
            L.append(dict(code=code, pop=pop, u5=pop * .17 * (.9 + .25 * north), w=pop * .22, o65=pop * .03 * (1.3 - .5 * north),
                rain=max(0, rng.normal(3 + 5 * fl, 2)), heat=max(0, rng.normal(4 + 28 * north, 5)), fac=fac, flag=flag,
                far=float(np.clip(rng.normal(.08 + .45 * north, .1), 0, 1)) * 100,
                inflood=float(np.clip(rng.normal(.04 + .25 * fl * flag, .05), 0, 1)) * 100,
                ext=(rng.uniform(.02, .15) if flag and rng.random() < .7 else None), pt=pts[k]))
            c.execute("insert into admin_area values(?,?,?,?,?,?)", (code, f"{name} LGA {k+1} (default)", "lga", sc, pts[k][1], pts[k][0]))
            lfeat.append(geom.feature(code, f"{name} LGA {k+1} (default)", lc[k]))
        lgas[sc] = L
    geom.write(db.ROOT / "data" / "boundaries" / "states.geojson", sfeat); geom.write(db.ROOT / "data" / "boundaries" / "lgas.geojson", lfeat)
    def put(a, ind, v, status="published", period=None, release=None):
        if v is None: return
        pr = period or PERIOD.get(src_of[ind], P)
        c.execute("insert into indicator_value values(?,?,?,?,?,?,?,1)", (a, ind, pr, pr, float(v), release or src_of[ind] + "-2025", status))
    sc_ids = {s[0]: state_code(i) for i, s in enumerate(STATES)}
    for i, (name, n, lat, lon) in enumerate(STATES):
        sc = state_code(i); L = lgas[sc]; tp = sum(l["pop"] for l in L)
        for l in L:
            for k, v in [("pop_total", l["pop"]), ("pop_u5", l["u5"]), ("pop_women_15_49", l["w"]), ("pop_65", l["o65"]),
                         ("extreme_rain_days", l["rain"]), ("heat_days", l["heat"]), ("n_facilities", l["fac"]),
                         ("facilities_per10k", l["fac"] / l["pop"] * 1e4), ("far_5km_share", l["far"]),
                         ("facilities_in_flood_share", l["inflood"]), ("lga_flood_flag", l["flag"]),
                         ("pop_in_flagged_lga", l["pop"] if l["flag"] else 0), ("u5_in_flagged_lga", l["u5"] if l["flag"] else 0)]: put(l["code"], k, v)
            if l["ext"]: put(l["code"], "pop_in_flood_extent", l["pop"] * l["ext"]); put(l["code"], "facilities_in_flood_extent", round(l["fac"] * l["ext"] * 2))
        w = lambda key: sum(l[key] * l["pop"] for l in L) / tp; nf = sum(l["fac"] for l in L)
        ext = [l for l in L if l["ext"]]
        for k, v in [("pop_total", tp), ("pop_u5", sum(l["u5"] for l in L)), ("pop_women_15_49", sum(l["w"] for l in L)), ("pop_65", sum(l["o65"] for l in L)),
                     ("extreme_rain_days", w("rain")), ("heat_days", w("heat")), ("n_facilities", nf), ("facilities_per10k", nf / tp * 1e4), ("far_5km_share", w("far")),
                     ("facilities_in_flood_share", sum(l["inflood"] * l["fac"] for l in L) / nf),
                     ("pop_in_flagged_lga", sum(l["pop"] for l in L if l["flag"])), ("u5_in_flagged_lga", sum(l["u5"] for l in L if l["flag"])),
                     ("pop_high_flood_share", sum(l["pop"] for l in L if l["flag"]) / tp * 100),
                     ("heatwave_person_days", sum((l["u5"] + l["o65"]) * l["heat"] for l in L) / 1e6),
                     ("pop_in_flood_extent", sum(l["pop"] * l["ext"] for l in ext) if ext else None),
                     ("facilities_in_flood_extent", sum(round(l["fac"] * l["ext"] * 2) for l in ext) if ext else None)]: put(sc, k, v)
        north = min(max((lat - 5) / 8, 0), 1); fl = name in FLOODY
        aff = rng.uniform(20, 300) + (900 * rng.random() if fl else 0)
        put(sc, "flood_affected_per100k", aff); put(sc, "flood_deaths", int(aff * tp / 1e5 * .004)); put(sc, "flood_displaced", int(aff * tp / 1e5 * .6))
        put(sc, "stunting", np.clip(14 + 32 * north + rng.normal(0, 4), 5, 60)); put(sc, "not_immunised", np.clip(18 + 50 * north + rng.normal(0, 7), 5, 90))
        put(sc, "no_wash", np.clip(22 + 45 * north + rng.normal(0, 8), 5, 90))
        if name in FOOD: put(sc, "food_insecure_ph3", np.clip(12 + 30 * rng.random() + 15 * (name in NORTH_E), 0, 80))
        put(sc, "nimet_rain_cat", int(np.clip(round(1 + rng.normal(.4 * fl, .8)), 0, 2)))
        put(sc, "flood_forecast_days", int(np.clip(rng.normal(1.5 * fl, 1.2), 0, 7)))
    # NCDC: national weekly for four diseases; state weekly where published (cholera, meningitis), 3 seasons
    wk = np.arange(52); nat = {"cholera": (34, 600), "lassa_fever": (6, 120), "meningitis": (10, 300), "diphtheria": (30, 150)}
    for dis, (peak, amp) in nat.items():
        for y in (2023, 2024, 2025):
            curve = amp * (.15 + np.exp(-((wk - peak) ** 2) / 60)) * rng.uniform(.8, 1.3)
            for w_, v in zip(wk, curve):
                v = max(0, rng.normal(v, v * .15)); c.execute("insert into disease_report values(?,?,?,?,?,?,?,?,1)", (dis, int(w_) + 1, y, "NG", int(v), int(v * .4), int(v * .03), "ncdc-2025"))
    events = {}
    for s in FLOODY:  # observed flood events: one flood in weeks 32-40 in most years
        for y in (2023, 2024, 2025):
            if rng.random() < .75:
                w_ = int(rng.integers(32, 40)); events.setdefault(s, []).append((y, w_)); c.execute("insert into flood_event values(?,?,?,?)", (sc_ids[s], y, w_, "nema"))
    for s, sc in sc_ids.items():
        amp = rng.uniform(40, 80); pk = int(rng.integers(24, 30)); hpk = int(rng.integers(10, 16))
        rain = np.concatenate([amp * (.1 + np.exp(-((wk - pk) ** 2) / 50)) + rng.normal(0, 2, 52) for _ in range(3)])
        heat = np.concatenate([30 * (.2 + np.exp(-((wk - hpk) ** 2) / 40)) + rng.normal(0, 1.5, 52) for _ in range(3)])
        for t in range(156): c.execute("insert into climate_weekly values(?,?,?,?,?)", (sc, 2023 + t // 52, t % 52 + 1, max(0, float(rain[t])), max(0, float(heat[t]))))
        if s in CHOLERA_STATES:
            cases = np.maximum(0, np.roll(rain, 3) * rng.uniform(.3, 1.2) + rng.normal(0, rng.uniform(4, 45), 156))
            for (y, w_) in events.get(s, []):  # post-flood bump over the next 4 weeks
                for d in range(1, 5): cases[(y - 2023) * 52 + min(w_ + d, 51)] += amp * 1.1
            for t, v in enumerate(cases): c.execute("insert into disease_report values('cholera',?,?,?,?,?,?,?,1)", (t % 52 + 1, 2023 + t // 52, sc, int(v), int(v * .4), int(v * .02), "ncdc-2025"))
            pop = c.execute("select value from indicator_value where area_code=? and indicator_id='pop_total'", (sc,)).fetchone()[0]
            put(sc, "cholera_per100k", cases[-52:].sum() / pop * 1e5)
        if s in MENINGITIS_STATES:
            cases = np.maximum(0, np.roll(heat, 1) * rng.uniform(1.5, 3) + rng.normal(0, rng.uniform(5, 70), 156))
            for t, v in enumerate(cases): c.execute("insert into disease_report values('meningitis',?,?,?,?,?,?,?,1)", (t % 52 + 1, 2023 + t // 52, sc, int(v), int(v * .4), int(v * .06), "ncdc-2025"))
    for s in ["Borno", "Adamawa", "Bayelsa", "Kogi", "Niger", "Jigawa"]:
        for k in range(3): c.execute("insert into dtm_assessment values(?,?,?,?,?,?)", (sc_ids[s], f"Assessed site {k+1} (default)", int(rng.integers(800, 9000)), rng.choice(["shelter", "WASH", "food", "health"]), "2025-10-15", "dtm-2025"))
    # a pending batch waiting in the review queue (extracted from a press release, not yet published)
    c.execute("insert into release values('nema-2026-early','nema','NEMA press release extract (pending review)','2026 early','2026-03-02',?,null)", (today,))
    for s in ["Bayelsa", "Kogi", "Niger", "Delta", "Anambra"]: put(sc_ids[s], "flood_displaced", int(rng.integers(2000, 40000)), "raw", "2026 early", "nema-2026-early")
    c.commit(); run_index(c); run_index(c, outlook=True); c.commit(); return c

def load_matrix(c, extra=()):
    ids = [r[0] for r in c.execute("select indicator_id from indicator where in_index=1")] + list(extra)
    meta = {r[0]: (r[1], r[2]) for r in c.execute("select indicator_id,dimension,direction from indicator")}
    states = [r[0] for r in c.execute("select area_code from admin_area where level='state'")]
    data = {i: {s: None for s in states} for i in ids}
    q = "select v.area_code, v.indicator_id, v.value from indicator_value v where " + db.LATEST + " and v.indicator_id in (%s)" % ",".join("?" * len(ids))
    for r in c.execute(q, ids):
        if r[0] in data[r[1]]: data[r[1]][r[0]] = r[2]
    return data, {i: meta[i] for i in ids}

def run_index(c, outlook=False):
    """Current run uses observed hazard indicators. Outlook run replaces hazard inputs by the official outlooks:
    share of people in NIHSA-flagged LGAs and the NiMet rainfall category. Nothing is forecast beyond those."""
    data, spec = load_matrix(c, extra=("nimet_rain_cat",) if outlook else ())
    if outlook:
        spec = {i: v for i, v in spec.items() if v[0] != "hazard"} | {"nimet_rain_cat": ("hazard", "higher_worse"), "outlook_flag_share": ("hazard", "higher_worse")}
        data["outlook_flag_share"] = dict(data["pop_high_flood_share"])
    else: spec = {i: v for i, v in spec.items() if i != "nimet_rain_cat"}
    res = model.risk_index(data, spec)
    cur = c.execute("insert into run(model_version,weights,inputs_used,run_date) values(?,?,?,?)",
                    ("v0.2-" + ("outlook" if outlook else "current"), "equal", json.dumps(sorted(spec)), dt.date.today().isoformat()))
    for a, r in res.items():
        c.execute("insert into index_result values(?,?,?,?,?,?,?,?,?,?,?)", (a, cur.lastrowid, P, r["hazard"], r["exposure"], r["vulnerability"], r["coping"], r["risk"], r["completeness"], int(outlook), r["flags"]))
    return cur.lastrowid

if __name__ == "__main__":
    run(); print("Seeded default database:", db.DB)
