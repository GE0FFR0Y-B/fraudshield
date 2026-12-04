PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: install seed run test train frontend frontend-test e2e docker schema
install:           ## crée l'environnement Python et installe les dépendances
	$(PY) -m venv $(VENV) && $(BIN)/pip install -r backend/requirements-dev.txt
seed:              ## applique les migrations + crée comptes et données de démonstration
	cd backend && ../$(BIN)/python -m app.cli seed
run:               ## lance l'application (API + interface si frontend/dist existe) sur http://localhost:8000
	cd backend && SEED_DEMO_DATA=true ../$(BIN)/uvicorn app.main:app --port 8000
test:              ## tests backend + ML
	cd backend && ../$(BIN)/python -m pytest -q
train:             ## régénère les données synthétiques et entraîne un nouveau modèle candidat
	$(BIN)/python -m ml.data.generate_synthetic --n 20000 --out ml/data/synthetic_transactions.csv
	$(BIN)/python -m ml.training.train --data ml/data/synthetic_transactions.csv --version $(VERSION)
frontend:          ## installe et compile l'interface (Node.js 20+)
	cd frontend && npm install && npm run build
frontend-test:
	cd frontend && npm run typecheck && npm test
e2e:               ## tests Playwright (serveur lancé sur :8000)
	cd frontend && npx playwright install chromium && npm run e2e
schema:            ## régénère database/schema.sql (PostgreSQL)
	PYTHONPATH=backend $(BIN)/python scripts/generate_schema_sql.py
docker:
	docker compose up --build
