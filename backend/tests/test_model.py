import sqlite3, pytest
from atlas.model import scale, risk_index, lagged_pattern
import numpy as np

def test_scale_and_reverse():
    s = scale({"a": 0, "b": 5, "c": 10}, lo_pct=0, hi_pct=100)
    assert s == {"a": 0.0, "b": 5.0, "c": 10.0}
    assert scale({"a": 0, "c": 10}, True, 0, 100) == {"a": 10.0, "c": 0.0}

def test_geometric_mean_and_missing_rule():
    spec = {"h1": ("hazard", "higher_worse"), "e1": ("exposure", "higher_worse"),
            "v1": ("vulnerability", "higher_worse"), "v2": ("vulnerability", "higher_worse"),
            "c1": ("coping", "higher_worse")}
    data = {i: {"A": 10, "B": 0, "C": 5} for i in spec}
    data["v2"]["C"] = None          # one of two missing -> half missing -> insufficient
    r = risk_index(data, spec)
    assert r["A"]["risk"] == pytest.approx(10, abs=1e-6)
    assert r["C"]["risk"] is None and "insufficient:vulnerability" in r["C"]["flags"]

def test_lag_pattern():
    rng = np.random.default_rng(1); rain = np.tile(np.sin(np.linspace(0, 2*np.pi, 52)) + 1, 3) + rng.normal(0, .05, 156)
    cases = np.roll(rain, 3)
    assert lagged_pattern(cases, rain)["lag_weeks"] == 3
    assert lagged_pattern(cases[:100], rain[:100]) is None

def test_db_rejects_wrong_level():
    import pathlib, tempfile
    from atlas import db
    keep = db.DB; db.DB = pathlib.Path(tempfile.mkdtemp()) / "t.db"  # never touch the real database
    try: c = db.init()
    finally: db.DB = keep
    c.execute("insert into admin_area values('NG001','Abia','state',null,0,0),('NG001-01','X','lga','NG001',0,0)")
    c.execute("insert into indicator values('stunting','s','%','vulnerability','higher_worse','state',1,'ndhs')")
    c.execute("insert into indicator_value values('NG001','stunting','2023','2023',30,null,'published',1)")
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("insert into indicator_value values('NG001-01','stunting','2023','2023',30,null,'published',1)")
