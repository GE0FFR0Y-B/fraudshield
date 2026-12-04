@echo off
REM Lancement local SANS Docker (Windows). Prerequis : Python 3.11+ installe et ajoute au PATH. Node.js inutile.
cd /d "%~dp0\.."
if not exist .env copy .env.example .env
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\python -m pip install -q -r backend\requirements.txt
cd backend
echo FraudShield demarre sur http://localhost:8000  (Ctrl+C pour arreter)
set SEED_DEMO_DATA=true
..\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
