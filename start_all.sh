#!/usr/bin/env bash
# Arranque idempotente (alternativa a systemd --user): API :8001, watcher y dashboard :8501.
cd "$(dirname "$0")" || exit 1
mkdir -p logs data/auto_ingest/processed data/auto_ingest/failed
start() { # nombre patrón comando...
  local name=$1 pat=$2; shift 2
  pgrep -f "$pat" >/dev/null && { echo "✔ $name ya activo"; return; }
  setsid nohup "$@" > "logs/$name.log" 2>&1 < /dev/null & echo "▶ $name iniciado"
}
start api ".venv/bin/uvicorn main:app --app-dir" .venv/bin/uvicorn main:app --app-dir src/backend --host 0.0.0.0 --port 8001
start watcher "src/backend/auto_watcher.py" .venv/bin/python -u src/backend/auto_watcher.py
start dashboard "streamlit run src/app/dashboard.py" .venv/bin/streamlit run src/app/dashboard.py --server.headless true --server.port 8501 --browser.gatherUsageStats false
