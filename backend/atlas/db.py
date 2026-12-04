import sqlite3, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "atlas.db"

def conn():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init():
    DB.parent.mkdir(exist_ok=True)
    if DB.exists(): DB.unlink()
    c = conn(); c.executescript((ROOT / "db" / "schema.sql").read_text()); return c

def rows(sql, args=()):
    c = conn()
    try: return [dict(r) for r in c.execute(sql, args).fetchall()]
    finally: c.close()

# Latest published value per (area, indicator): newest period, then newest version.
LATEST = """v.status='published' AND v.period_end=(SELECT MAX(x.period_end) FROM indicator_value x WHERE x.area_code=v.area_code AND x.indicator_id=v.indicator_id AND x.status='published')
 AND v.version=(SELECT MAX(x.version) FROM indicator_value x WHERE x.area_code=v.area_code AND x.indicator_id=v.indicator_id AND x.period_end=v.period_end AND x.status='published')"""
