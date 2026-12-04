"""Ask the Atlas. Question -> structured query on approved tables -> table shown with its SQL.
`parse` is the seam for a hosted LLM: it must return {indicator, level, order}; everything after it
(level check, approved-table query, refusal wording) stays fixed so the model can never invent a number."""
import re
from . import db
KEYS = [  # (regex, indicator): first match wins, so put specific phrases first
 (r"flood exposure.*(under.?five|children|u5)|(under.?five|children).*flood", "u5_in_flagged_lga"),
 (r"flood exposure|people in .*flood|flood.?risk", "pop_in_flagged_lga"), (r"flood extent|observed flood", "pop_in_flood_extent"),
 (r"forecast", "flood_forecast_days"), (r"displac", "flood_displaced"), (r"death", "flood_deaths"), (r"flood", "flood_affected_per100k"),
 (r"heatwave", "heatwave_person_days"), (r"heat", "heat_days"), (r"rain", "extreme_rain_days"), (r"stunting", "stunting"),
 (r"immunis|vaccin", "not_immunised"), (r"water|sanitation|wash", "no_wash"), (r"food", "food_insecure_ph3"), (r"cholera", "cholera_per100k"),
 (r"facilit.*(flood)", "facilities_in_flood_share"), (r"far from|5 ?km|distance|access", "far_5km_share"), (r"facilit", "facilities_per10k"),
 (r"under.?five|children", "pop_u5"), (r"women", "pop_women_15_49"), (r"older|over 65|elderly", "pop_65"), (r"population|people", "pop_total")]

def parse(q):
    ql = q.lower(); level = "lga" if re.search(r"\blgas?\b|local government", ql) else "state"
    ind = next((v for k, v in KEYS if re.search(k, ql)), None)
    low = re.search(r"lowest|fewest|least|smallest", ql)
    order = "asc" if low else "desc"
    if ind == "facilities_per10k" and not re.search(r"highest|most|best", ql): order = "asc"  # default to the worst-served
    return dict(indicator=ind, level=level, order=order)

def ask(q, parser=parse):
    p = parser(q or "")
    if not p.get("indicator"):
        return dict(ok=False, reason="I can only answer from approved indicators: flood exposure, flood impact, heat, rainfall, stunting, immunisation, water and sanitation, food insecurity, cholera, facilities, access and population. Try rephrasing.")
    m = db.rows("select * from indicator where indicator_id=?", (p["indicator"],))
    if not m: return dict(ok=False, reason="That indicator is not in the approved list.")
    m = m[0]; level = p["level"]
    if level not in m["allowed_levels"].split(","):
        return dict(ok=False, reason=f"'{m['name']}' is published only at {m['allowed_levels']} level, so it cannot be answered for {level.upper()}s. The Atlas never splits state data down to LGAs.")
    order = "asc" if p["order"] == "asc" else "desc"
    sql = ("select a.name, v.value, v.period_end as period, v.release_id from indicator_value v join admin_area a using(area_code) "
           f"where v.indicator_id=? and a.level=? and {db.LATEST} order by v.value {order} limit 10")
    shown = sql.replace("?", "{}").format(f"'{p['indicator']}'", f"'{level}'")
    return dict(ok=True, indicator=m["name"], unit=m["unit"], level=level, interpreted_as=f"{'lowest' if order == 'asc' else 'highest'} {m['name']}, {level} level",
                sql=re.sub(r"\s+", " ", shown), table=db.rows(sql, (p["indicator"], level)))
