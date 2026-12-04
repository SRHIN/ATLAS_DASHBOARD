.PHONY: setup seed api web test up
setup: ; cd backend && pip install -r requirements.txt
seed:  ; cd backend && python -m atlas.seed
api:   ; cd backend && python -m atlas.api
web:   ; cd frontend && python serve.py
test:  ; cd backend && python -m pytest -q tests
up:    ; docker compose up --build
