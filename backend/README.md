# Atlas backend (Flask JSON API)
    pip install -r requirements.txt
    python -m atlas.seed      # SYNTHETIC demo database -> data/atlas.db
    python -m atlas.api       # http://localhost:8000  (PORT env var to change)
    python -m pytest tests
Env: `ATLAS_CORS_ORIGIN` = frontend URL (default `*`, demo only). Health check: `/health`. Endpoints: `/api/{meta,index,ranking,lgas,profile/state/<code>,profile/lga/<code>,disease/<name>,watchlist,impact,gaps,sensitivity,ask,boundaries/<level>,export/<table>.csv}`.
Layout: `atlas/` model, seed, API, ask | `db/schema.sql` | `pipeline/` loaders | `tests/`. Go-live steps are in the root README.
