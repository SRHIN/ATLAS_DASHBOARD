"""API tests against a freshly seeded temporary database (runs with pytest or plain python)."""
import json, pathlib, tempfile
from atlas import db, seed
db.DB = pathlib.Path(tempfile.mkdtemp()) / "test.db"; seed.run()
from atlas.api import app
C = app.test_client(); J = lambda u: json.loads(C.get(u).data)
ADMIN = {"X-Admin-Token": "demo-admin"}

def test_level_rule_enforced_by_api():
    r = C.get("/api/ranking?indicator=stunting&level=lga"); assert r.status_code == 400 and "not published at lga" in r.json["error"]
    assert C.get("/api/ranking?indicator=far_5km_share&level=lga&state=NG025").status_code == 200
    assert C.get("/api/ranking?indicator=nope").status_code == 404

def test_index_and_outlook():
    for o in (0, 1):
        d = J(f"/api/index?outlook={o}"); assert len(d["rows"]) == 37 and all(r["risk"] is None or 0 <= r["risk"] <= 10 for r in d["rows"])
    assert J("/api/index?outlook=1")["run"]["model_version"].endswith("outlook")
    t = J("/api/outlook")["totals"]; assert t["lgas"] > 0 and t["under5"] < t["people"]

def test_boundaries_complete():
    assert len(J("/api/boundaries/state")["features"]) == 37 and len(J("/api/boundaries/lga")["features"]) == 774
    assert all(f["properties"]["area_code"].startswith("NG025-") for f in J("/api/boundaries/lga?state=NG025")["features"])

def test_every_brief_is_verified():
    for s in J("/api/meta")["states"]: assert J("/api/profile/state/" + s["area_code"])["brief"]["verified"], s["name"]
    assert J("/api/profile/lga/NG025-001")["brief"]["verified"] and J("/api/brief/national")["verified"]

def test_approval_needs_token_and_marks_approved():
    assert C.post("/api/brief/approve", json={"key": "national:monthly", "reviewer": "A"}).status_code == 401
    assert C.post("/api/brief/approve", json={"key": "national:monthly", "reviewer": "A"}, headers=ADMIN).json["status"] == "APPROVED"
    assert J("/api/brief/national")["status"] == "APPROVED"

def test_ask_refuses_unsupported_levels():
    r = J("/api/ask?q=cholera cases by LGA"); assert not r["ok"] and "state level" in r["reason"]
    r = J("/api/ask?q=highest flood exposure for under-fives"); assert r["ok"] and len(r["table"]) == 10 and "select" in r["sql"]
    assert not J("/api/ask?q=tell me a joke")["ok"]

def test_watchlist_rules():
    w = J("/api/watchlist"); assert "not a forecast" in w["label"]
    assert all(x["kind"] in ("lagged", "post_flood") for x in w["rows"]) and all(x.get("seasons_available", 3) >= 3 for x in w["rows"])

def test_review_queue_publishes_only_after_approval():
    assert J("/api/review")["batches"]; before = len(J("/api/ranking?indicator=flood_displaced")["rows"])
    assert C.post("/api/review/nema-2026-early/approve", json={"reviewer": "A"}).status_code == 401
    assert C.post("/api/review/nema-2026-early/approve", json={"reviewer": "A"}, headers=ADMIN).json["status"] == "published"
    assert not J("/api/review")["batches"] and len(J("/api/ranking?indicator=flood_displaced")["rows"]) == before

def test_gaps_and_export():
    g = J("/api/gaps"); sm = {r["indicator_id"]: r for r in g["rows"]}
    assert [c["level"] for c in sm["stunting"]["coverage"]] == ["state"] and [c["level"] for c in sm["pop_total"]["coverage"]] == ["state", "lga"]
    assert "food_insecure_ph3" in g["missing"]
    assert C.get("/api/export/indicator_value.csv").data.startswith(b"area_code")

if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("PASS", n)
