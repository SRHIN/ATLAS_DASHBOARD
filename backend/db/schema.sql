-- Atlas schema (SQLite flavour, mirrors the spec's data model).
-- For PostgreSQL/PostGIS: add `geometry geometry(MultiPolygon,4326)` to admin_area and facility,
-- and replace the trigger with a CHECK/trigger function. Logic is identical.
CREATE TABLE admin_area (area_code TEXT PRIMARY KEY, name TEXT NOT NULL, level TEXT NOT NULL CHECK(level IN ('national','state','lga')), parent_code TEXT, lat REAL, lon REAL);
CREATE TABLE area_alias (alias TEXT, area_code TEXT, source TEXT, PRIMARY KEY(alias, source));
CREATE TABLE alias_review_queue (alias TEXT, source TEXT, seen_at TEXT);
CREATE TABLE source (source_id TEXT PRIMARY KEY, publisher TEXT, dataset TEXT, licence TEXT, native_level TEXT, url TEXT);
CREATE TABLE release (release_id TEXT PRIMARY KEY, source_id TEXT REFERENCES source, title TEXT, period_covered TEXT, published_date TEXT, loaded_date TEXT, checked_by TEXT);
CREATE TABLE indicator (indicator_id TEXT PRIMARY KEY, name TEXT, unit TEXT, dimension TEXT, direction TEXT CHECK(direction IN ('higher_worse','higher_better','context')), allowed_levels TEXT NOT NULL, in_index INTEGER DEFAULT 0, source_id TEXT);
CREATE TABLE indicator_value (area_code TEXT REFERENCES admin_area, indicator_id TEXT REFERENCES indicator, period_start TEXT, period_end TEXT, value REAL, release_id TEXT REFERENCES release, status TEXT CHECK(status IN ('raw','checked','published','rejected')), version INTEGER DEFAULT 1, PRIMARY KEY(area_code, indicator_id, period_start, version));
-- The design rule, enforced by the database itself:
CREATE TRIGGER enforce_allowed_levels BEFORE INSERT ON indicator_value
WHEN NOT EXISTS (SELECT 1 FROM admin_area a, indicator i WHERE a.area_code=NEW.area_code AND i.indicator_id=NEW.indicator_id AND instr(','||i.allowed_levels||',', ','||a.level||',')>0)
BEGIN SELECT RAISE(ABORT,'indicator not allowed at this level'); END;
CREATE TABLE disease_report (disease TEXT, epi_week INTEGER, year INTEGER, area_code TEXT, suspected INTEGER, confirmed INTEGER, deaths INTEGER, release_id TEXT, version INTEGER DEFAULT 1);
CREATE TABLE climate_weekly (area_code TEXT, year INTEGER, epi_week INTEGER, rain_mm REAL, heat_idx REAL);
CREATE TABLE flood_event (area_code TEXT, year INTEGER, epi_week INTEGER, source TEXT);
CREATE TABLE brief_approval (brief_key TEXT, text_hash TEXT, status TEXT, approved_by TEXT, approved_at TEXT, PRIMARY KEY(brief_key, text_hash));
CREATE TABLE facility (facility_id TEXT PRIMARY KEY, name TEXT, type TEXT, ownership TEXT, lat REAL, lon REAL, area_code TEXT, in_flood_area INTEGER, release_id TEXT);
CREATE TABLE dtm_assessment (state_code TEXT, location TEXT, people_affected INTEGER, urgent_need TEXT, report_date TEXT, release_id TEXT);
CREATE TABLE run (run_id INTEGER PRIMARY KEY AUTOINCREMENT, model_version TEXT, weights TEXT, inputs_used TEXT, run_date TEXT);
CREATE TABLE index_result (area_code TEXT, run_id INTEGER REFERENCES run, period TEXT, hazard REAL, exposure REAL, vulnerability REAL, coping REAL, risk REAL, completeness REAL, is_outlook INTEGER, flags TEXT);
