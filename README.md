# Nigeria Climate-Health Risk Atlas

A two-level climate-health dashboard built from the technical specification: a **State Climate-Health Risk Index** (37 states)
and **LGA exposure and access profiles** (774 LGAs) that are never combined into one score.

- `backend/`  Flask JSON API, database, models, data pipelines, tests (port 8000)
- `frontend/` static dashboard, no build step: 11 pages, maps, charts, sortable tables, CSV export (port 5173)

## Run
    make setup && make seed        # or: cd backend && pip install -r requirements.txt && python -m atlas.seed
    make api                       # terminal 1: http://localhost:8000  (API docs at /api/docs)
    make web                       # terminal 2: http://localhost:5173
    make test                      # or: docker compose up --build

## What works today (on default data)
Every page in the spec, running end to end: risk index map and ranking; season-ahead outlook (NIHSA flags + NiMet categories, with people,
under-fives and facilities per flagged LGA); hazard, flood-forecast and observed flood-extent layers; weekly NCDC trends with report week, publication date and
version; climate-disease watch list (rainfall and heat at 0-8 week lags, post-flood comparison, 3-season rule); LGA and state maps and printable profiles;
impact and assessed-location tables; data-gap coverage; methods, sensitivity ranks and downloads. Guardrails: the database trigger refuses indicators at the
wrong level; briefs are written only from database numbers, every number is re-checked against the database, and a person approves them; Ask the Atlas
queries approved tables only, shows its SQL and refuses unsupported levels; a review queue holds every new data batch until a person approves it.

## Default data (read this)
All figures are **synthetic**. The state and LGA boundaries are **approximate** (generated from state centres so the maps work), LGA names are
placeholders and area codes are demo codes. The screen says "Default data" at all times. Nothing here may be used for decisions.

## Replace defaults with real data
1. Boundaries: put official GRID3/OCHA files at `backend/data/boundaries/states.geojson` and `lgas.geojson` (property `area_code`). Maps use them automatically. Replace `backend/atlas/geo.py` with the real master list and P-codes.
2. Indicators: replace each block in `backend/atlas/seed.py` with a loader in `backend/pipeline/` (raster zonal statistics for CHIRPS, ERA5, GloFAS, WorldPop, flood extents; GRID3 facilities; PDF extraction for NCDC, NIHSA, NiMet, DTM; manual NEMA entry). Load rows as `raw`/`checked`; they reach the dashboard only after approval in the Review queue.
3. Database: move SQLite to PostgreSQL/PostGIS (note in `backend/db/schema.sql`), schedule updates (Prefect, Airflow or cron).
4. Ask the Atlas: swap `parse()` in `backend/atlas/ask.py` for a hosted language model that returns the same structure; keep the level and table guardrails.
5. Security: replace the shared admin token with real authentication, set `ATLAS_CORS_ORIGIN`, serve over HTTPS, run with gunicorn, point `frontend/config.js` at the API.
