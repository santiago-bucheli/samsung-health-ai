@echo off
cd /d "%~dp0"
docker compose up -d db
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    timeout /t 5 /nobreak >nul
    .venv\Scripts\python.exe src/rag/ingest_knowledge.py
)
start "HealthAPI" /B .venv\Scripts\python.exe -m uvicorn src.backend.main:app --host 0.0.0.0 --port 8001
timeout /t 3 /nobreak >nul
curl -s -X POST http://localhost:8001/api/v1/ingest/seed >nul 2>&1
start "HealthWatcher" /B .venv\Scripts\python.exe src/backend/auto_watcher.py
start "HealthDashboard" /B .venv\Scripts\streamlit.exe run src/app/dashboard.py --server.port 8501 --server.address 0.0.0.0 --server.headless true
