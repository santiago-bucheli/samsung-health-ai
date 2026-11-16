"""Vigilante ligero (cada 30 s):
 a) data/auto_ingest/  → parsea .csv/.json/.zip del móvil, UPSERT en PostgreSQL y mueve a processed/ (o failed/).
 b) data/knowledge_base/ → vectoriza en pgvector los .pdf/.md/.txt nuevos o modificados.
Uso: .venv/bin/python src/backend/auto_watcher.py [--once]"""
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for sub in ("backend", "rag", "agent"):
    sys.path.insert(0, str(ROOT / "src" / sub))

from main import HealthConnectBatch, ingest_batch, run_briefing_job, touches_today  # noqa: E402
from samsung_parser import parse_file  # noqa: E402

INBOX = ROOT / "data" / "auto_ingest"
PROCESSED, FAILED = INBOX / "processed", INBOX / "failed"
KB = ROOT / "data" / "knowledge_base"
STATE = ROOT / "data" / ".watcher_kb_state.json"
INTERVAL = 30
DATA_EXT, KB_EXT = {".csv", ".json", ".zip"}, {".pdf", ".md", ".txt"}


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _move(path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / path.name
    if dest.exists():
        dest = dest_dir / f"{path.stem}.{datetime.now():%Y%m%d%H%M%S}{path.suffix}"
    shutil.move(str(path), str(dest))


def scan_inbox() -> None:
    INBOX.mkdir(parents=True, exist_ok=True)
    for f in sorted(INBOX.iterdir()):
        if not f.is_file() or f.suffix.lower() not in DATA_EXT or f.name.startswith("."):
            continue
        if time.time() - f.stat().st_mtime < 2:      # aún copiándose
            continue
        try:
            batch = HealthConnectBatch(**parse_file(f))
            counts = ingest_batch(batch)
            _move(f, PROCESSED)
            log(f"✔ {f.name} ingerido {counts} → processed/")
            if touches_today(batch):
                log("  datos de hoy: generando Morning Briefing…")
                run_briefing_job()
        except Exception as e:  # noqa: BLE001
            _move(f, FAILED)
            log(f"✖ {f.name} falló ({e}) → failed/")


def scan_knowledge() -> None:
    KB.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    changed = [f for f in sorted(KB.iterdir())
               if f.is_file() and f.suffix.lower() in KB_EXT and state.get(f.name) != f.stat().st_mtime_ns]
    if not changed:
        return
    from ingest_knowledge import ingest
    try:
        ingest(only=changed)
    except Exception as e:  # noqa: BLE001
        log(f"✖ vectorización falló: {e}")
        return
    for f in changed:
        state[f.name] = f.stat().st_mtime_ns
    STATE.write_text(json.dumps(state))
    log(f"✔ KB vectorizada: {', '.join(f.name for f in changed)}")


def main() -> None:
    once = "--once" in sys.argv
    log(f"Watcher iniciado (cada {INTERVAL}s): {INBOX} y {KB}")
    while True:
        for fn in (scan_inbox, scan_knowledge):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                log(f"error en {fn.__name__}: {e}")
        if once:
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
