"""Model 1 (State Climate-Health Risk Index, INFORM method) and Model 4 (climate-disease patterns)."""
import numpy as np
DIMS = ["hazard", "exposure", "vulnerability", "coping"]
FLOOR = 0.1  # stops one zero dimension collapsing the geometric mean to exactly 0

def scale(values, higher_better=False, lo_pct=5, hi_pct=95):
    """{area: x|None} -> {area: 0..10|None}. Outliers capped at percentiles; reversed if higher is better."""
    xs = np.array([v for v in values.values() if v is not None], float)
    if len(xs) == 0: return {k: None for k in values}
    lo, hi = np.percentile(xs, [lo_pct, hi_pct]); out = {}
    for k, v in values.items():
        if v is None: out[k] = None; continue
        s = 0.0 if hi == lo else 10 * (min(max(v, lo), hi) - lo) / (hi - lo)
        out[k] = 10 - s if higher_better else s
    return out

def risk_index(data, spec, dim_weights=None):
    """data {indicator_id: {area: value|None}}; spec {indicator_id: (dimension, direction)}.
    Risk = (H^wh * E^we * V^wv * C^wc)^(1/sum w); default weights 1 (geometric mean).
    Equal weights within a dimension. Missing rule: dimension = mean of available indicators (flagged partial);
    if half or more of a dimension's indicators are missing -> no index (insufficient data)."""
    w = dim_weights or {d: 1 for d in DIMS}
    scaled = {i: scale(data[i], spec[i][1] == "higher_better") for i in spec}
    res = {}
    for a in sorted({a for i in data.values() for a in i}):
        dims, flags, have, total = {}, [], 0, 0
        for d in DIMS:
            ids = [i for i in spec if spec[i][0] == d]
            vals = [scaled[i][a] for i in ids if scaled[i].get(a) is not None]
            have += len(vals); total += len(ids)
            if not ids or (len(ids) - len(vals)) * 2 >= len(ids):
                dims[d] = None; flags.append(f"insufficient:{d}")
            else:
                dims[d] = float(np.mean(vals))
                if len(vals) < len(ids): flags.append(f"partial:{d}")
        risk = None if any(v is None for v in dims.values()) else float(
            np.prod([max(dims[d], FLOOR) ** w[d] for d in DIMS]) ** (1 / sum(w.values())))
        res[a] = dict(**dims, risk=risk, completeness=have / total if total else 0, flags=",".join(flags))
    return res

def sensitivity(data, spec):
    """Rank of each area under equal weights vs. double weight on each dimension in turn."""
    def ranks(r):
        ok = sorted((a for a in r if r[a]["risk"] is not None), key=lambda a: -r[a]["risk"])
        return {a: i + 1 for i, a in enumerate(ok)}
    out = {"equal": ranks(risk_index(data, spec))}
    for d in DIMS: out[f"{d}x2"] = ranks(risk_index(data, spec, {k: 2 if k == d else 1 for k in DIMS}))
    return out

def lagged_pattern(cases, rain, seasons=3, max_lag=8):
    """Model 4: best 0-8 week lag between rainfall and cases, and how many seasons repeat it.
    A pattern, not a forecast. Needs >= `seasons` full seasons (52 weeks each)."""
    cases, rain = np.asarray(cases, float), np.asarray(rain, float)
    if len(cases) < 52 * seasons or len(cases) != len(rain): return None
    best = (0, -1.0)
    for lag in range(max_lag + 1):
        r = np.corrcoef(rain[: len(rain) - lag], cases[lag:])[0, 1]
        if r > best[1]: best = (lag, float(r))
    lag, r = best; sup = 0
    for s in range(len(cases) // 52):
        a, b = rain[s*52: s*52+52-lag], cases[s*52+lag: s*52+52]
        if np.std(a) > 0 and np.std(b) > 0 and np.corrcoef(a, b)[0, 1] > 0.3: sup += 1
    return dict(lag_weeks=lag, r=round(r, 2), seasons_supported=sup, seasons=len(cases) // 52)

def post_event_ratio(cases, events, window=4):
    """Model 4b. cases {(year, week): n}; events [(year, week)] of observed floods in one state.
    Ratio of mean cases in the `window` weeks after each event to the same weeks in years with no event.
    Needs >= 2 events and >= 1 event-free year; returns None otherwise. A pattern, not proof of cause."""
    years = sorted({y for y, _ in cases}); ev_years = {y for y, _ in events}; free = [y for y in years if y not in ev_years]
    if len(events) < 2 or not free: return None
    after = [cases.get((y, w + d)) for y, w in events for d in range(1, window + 1)]
    ref = [cases.get((fy, w + d)) for _, w in events for fy in free for d in range(1, window + 1)]
    after, ref = [x for x in after if x is not None], [x for x in ref if x is not None]
    if not after or not ref or np.mean(ref) == 0: return None
    return dict(ratio=round(float(np.mean(after) / np.mean(ref)), 2), n_events=len(events), window_weeks=window)
