#!/usr/bin/env bash
# Lancement local SANS Docker (Linux / macOS). Prérequis : Python 3.11+ (Node.js inutile : l'interface est déjà compilée).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || cp .env.example .env
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r backend/requirements.txt
cd backend
echo ">> FraudShield démarre sur http://localhost:8000  (Ctrl+C pour arrêter)"
SEED_DEMO_DATA=true ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
