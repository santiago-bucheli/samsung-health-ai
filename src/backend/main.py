import os
import socket
import sys
from pathlib import Path
from datetime import date, datetime
from typing import List, Literal, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

try:  # carga .env cuando corre fuera de Docker
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass


def _db_host_port() -> tuple[str, str]:
    """Dentro de Docker usa POSTGRES_HOST (db); fuera (o si 'db' no resuelve) cae a localhost:DB_HOST_PORT."""
    host = os.getenv("POSTGRES_HOST", "db")
    in_docker = os.path.exists("/.dockerenv")
    try:
        socket.gethostbyname(host)
        if in_docker or host in ("localhost", "127.0.0.1"):
            return host, os.getenv("POSTGRES_PORT", "5432")
    except OSError:
        pass
    return "localhost", os.getenv("DB_HOST_PORT", "5432")


try:
    import psycopg2  # noqa: F401
    _DRIVER = "psycopg2"
except ImportError:  # entorno local .venv (Python 3.14) usa psycopg 3
    _DRIVER = "psycopg"
_h, _p = _db_host_port()
DB_URL = "postgresql+{drv}://{u}:{pw}@{h}:{port}/{d}".format(
    drv=_DRIVER, u=os.getenv("POSTGRES_USER", "health_user"), pw=os.getenv("POSTGRES_PASSWORD", "health_pass"),
    h=_h, port=_p, d=os.getenv("POSTGRES_DB", "health_db"))
engine = create_engine(DB_URL, pool_pre_ping=True)
app = FastAPI(title="Samsung Health AI Backend", version="0.1.0")


# ---------- Schemas ----------
class SleepStage(BaseModel):
    start: datetime
    end: datetime
    stage: Literal["awake", "light", "deep", "rem"]


class SleepSession(BaseModel):
    session_id: Optional[str] = None
    stages: List[SleepStage]


class HRZones(BaseModel):
    zone1_s: int = 0
    zone2_s: int = 0
    zone3_s: int = 0
    zone4_s: int = 0
    zone5_s: int = 0


class RunningSession(BaseModel):
    started_at: datetime
    ended_at: datetime
    duration_s: int = Field(gt=0)
    distance_m: float = Field(ge=0)
    avg_hr: Optional[int] = Field(None, ge=30, le=230)
    max_hr: Optional[int] = Field(None, ge=30, le=250)
    avg_cadence: Optional[int] = Field(None, ge=0, le=300)
    vo2max: Optional[float] = Field(None, ge=10, le=90)
    calories: Optional[float] = None
    hr_zones: HRZones = HRZones()


class DailyMetric(BaseModel):
    date: date
    steps: Optional[int] = Field(None, ge=0)
    resting_hr: Optional[int] = Field(None, ge=20, le=150)
    avg_hrv_ms: Optional[float] = None
    active_calories: Optional[float] = None
    distance_m: Optional[float] = None
    vo2max: Optional[float] = None
    weight_kg: Optional[float] = None
    spo2_avg: Optional[float] = None


class NutritionLog(BaseModel):
    logged_at: datetime
    meal_type: str = "unknown"
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    carbs_g: Optional[float] = None
    fat_g: Optional[float] = None
    water_ml: Optional[float] = None


class HealthConnectBatch(BaseModel):
    sleep: List[SleepSession] = []
    running: List[RunningSession] = []
    daily_metrics: List[DailyMetric] = []
    nutrition: List[NutritionLog] = []


# ---------- Endpoints ----------
@app.get("/health")
def health():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
            ext = c.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='vector'")
            ).scalar()
    except Exception as e:
        raise HTTPException(503, detail=f"Database unavailable: {e}")
    if not ext:
        raise HTTPException(503, detail="pgvector extension not active")
    return {"status": "ok", "database": "connected", "pgvector": ext}


SQL_RUN = text("""
INSERT INTO telemetry.running_sessions
 (started_at, ended_at, duration_s, distance_m, avg_pace_s_km, avg_hr, max_hr, avg_cadence,
  vo2max, calories, hr_zone1_s, hr_zone2_s, hr_zone3_s, hr_zone4_s, hr_zone5_s)
VALUES (:started_at, :ended_at, :duration_s, :distance_m, :pace, :avg_hr, :max_hr, :avg_cadence,
  :vo2max, :calories, :z1, :z2, :z3, :z4, :z5)
ON CONFLICT (started_at) DO UPDATE SET
  ended_at=EXCLUDED.ended_at, duration_s=EXCLUDED.duration_s, distance_m=EXCLUDED.distance_m,
  avg_pace_s_km=EXCLUDED.avg_pace_s_km, avg_hr=EXCLUDED.avg_hr, max_hr=EXCLUDED.max_hr,
  avg_cadence=EXCLUDED.avg_cadence, vo2max=EXCLUDED.vo2max, calories=EXCLUDED.calories,
  hr_zone1_s=EXCLUDED.hr_zone1_s, hr_zone2_s=EXCLUDED.hr_zone2_s, hr_zone3_s=EXCLUDED.hr_zone3_s,
  hr_zone4_s=EXCLUDED.hr_zone4_s, hr_zone5_s=EXCLUDED.hr_zone5_s, updated_at=now()
""")
SQL_SLEEP = text("""
INSERT INTO telemetry.sleep_stages (session_id, stage_start, stage_end, stage)
VALUES (:sid, :s, :e, :stage)
ON CONFLICT (stage_start) DO UPDATE SET
  stage_end=EXCLUDED.stage_end, stage=EXCLUDED.stage, session_id=EXCLUDED.session_id, updated_at=now()
""")
SQL_DAILY = text("""
INSERT INTO telemetry.daily_metrics
 (date, steps, resting_hr, avg_hrv_ms, active_calories, distance_m, vo2max, weight_kg, spo2_avg)
VALUES (:date, :steps, :resting_hr, :avg_hrv_ms, :active_calories, :distance_m, :vo2max, :weight_kg, :spo2_avg)
ON CONFLICT (date) DO UPDATE SET
  steps=EXCLUDED.steps, resting_hr=EXCLUDED.resting_hr, avg_hrv_ms=EXCLUDED.avg_hrv_ms,
  active_calories=EXCLUDED.active_calories, distance_m=EXCLUDED.distance_m, vo2max=EXCLUDED.vo2max,
  weight_kg=EXCLUDED.weight_kg, spo2_avg=EXCLUDED.spo2_avg, updated_at=now()
""")
SQL_DAILY_PARTIAL = text("""
INSERT INTO telemetry.daily_metrics
 (date, steps, resting_hr, avg_hrv_ms, active_calories, distance_m, vo2max, weight_kg, spo2_avg)
VALUES (:date, :steps, :resting_hr, :avg_hrv_ms, :active_calories, :distance_m, :vo2max, :weight_kg, :spo2_avg)
ON CONFLICT (date) DO UPDATE SET
  steps=COALESCE(EXCLUDED.steps, telemetry.daily_metrics.steps),
  resting_hr=COALESCE(EXCLUDED.resting_hr, telemetry.daily_metrics.resting_hr),
  avg_hrv_ms=COALESCE(EXCLUDED.avg_hrv_ms, telemetry.daily_metrics.avg_hrv_ms),
  active_calories=COALESCE(EXCLUDED.active_calories, telemetry.daily_metrics.active_calories),
  distance_m=COALESCE(EXCLUDED.distance_m, telemetry.daily_metrics.distance_m),
  vo2max=COALESCE(EXCLUDED.vo2max, telemetry.daily_metrics.vo2max),
  weight_kg=COALESCE(EXCLUDED.weight_kg, telemetry.daily_metrics.weight_kg),
  spo2_avg=COALESCE(EXCLUDED.spo2_avg, telemetry.daily_metrics.spo2_avg), updated_at=now()
""")
SQL_NUT = text("""
INSERT INTO telemetry.nutrition_logs (logged_at, meal_type, calories, protein_g, carbs_g, fat_g, water_ml)
VALUES (:logged_at, :meal_type, :calories, :protein_g, :carbs_g, :fat_g, :water_ml)
ON CONFLICT (logged_at, meal_type) DO UPDATE SET
  calories=EXCLUDED.calories, protein_g=EXCLUDED.protein_g, carbs_g=EXCLUDED.carbs_g,
  fat_g=EXCLUDED.fat_g, water_ml=EXCLUDED.water_ml, updated_at=now()
""")


def ingest_batch(batch: HealthConnectBatch) -> dict:
    """UPSERT idempotente de un lote (usado por los endpoints, el watcher y el dashboard)."""
    with engine.begin() as c:
        for r in batch.running:
            p = r.model_dump()
            z = p.pop("hr_zones")
            p.update(
                pace=(r.duration_s / (r.distance_m / 1000)) if r.distance_m > 0 else None,
                z1=z["zone1_s"], z2=z["zone2_s"], z3=z["zone3_s"], z4=z["zone4_s"], z5=z["zone5_s"],
            )
            c.execute(SQL_RUN, p)
        n_stages = 0
        for s in batch.sleep:
            for st in s.stages:
                c.execute(SQL_SLEEP, dict(sid=s.session_id, s=st.start, e=st.end, stage=st.stage))
                n_stages += 1
        for d in batch.daily_metrics:
            c.execute(SQL_DAILY_PARTIAL, d.model_dump())
        for n in batch.nutrition:
            c.execute(SQL_NUT, n.model_dump())
    return {"running": len(batch.running), "sleep_stages": n_stages,
            "daily_metrics": len(batch.daily_metrics), "nutrition": len(batch.nutrition)}


def touches_today(batch: HealthConnectBatch) -> bool:
    """True si el lote trae sueño (despertar) o running del día actual: dispara el Morning Briefing."""
    today = date.today()
    for s in batch.sleep:
        if any(st.end.astimezone().date() >= today for st in s.stages):
            return True
    return any(r.started_at.astimezone().date() >= today for r in batch.running)


def run_briefing_job() -> None:
    """Genera (forzando) el Morning Briefing; se ejecuta en background."""
    agent_dir = Path(__file__).resolve().parents[1] / "agent"
    try:
        sys.path.insert(0, str(agent_dir))
        from health_agent import generate_morning_briefing
        generate_morning_briefing(force=True)
    except Exception as e:  # noqa: BLE001
        print(f"[briefing] error: {e}", flush=True)


@app.on_event("startup")
def _startup():
    try:
        with engine.begin() as c:
            c.execute(text("""CREATE TABLE IF NOT EXISTS telemetry.daily_briefings (
                date DATE PRIMARY KEY, readiness_score INT, summary_md TEXT, mcp_traces JSONB, rag_sources JSONB,
                created_at TIMESTAMPTZ DEFAULT now())"""))
    except Exception as e:  # noqa: BLE001
        print(f"[startup] no se pudo asegurar daily_briefings: {e}", flush=True)


@app.post("/api/v1/ingest/health-connect")
def ingest(batch: HealthConnectBatch, background: BackgroundTasks):
    try:
        counts = ingest_batch(batch)
    except Exception as e:
        raise HTTPException(500, detail=f"Ingest failed: {e}")
    briefing = touches_today(batch)
    if briefing:
        background.add_task(run_briefing_job)
    return {"status": "ok", "processed": counts, "briefing_triggered": briefing}


@app.post("/api/v1/ingest/samsung-export")
async def ingest_samsung_export(request: Request, background: BackgroundTasks, filename: str = "export.json"):
    """Recibe una exportación de Samsung Health / Health Connect como cuerpo crudo.
    - JSON (Content-Type: application/json) o bytes de un .csv/.zip (indicar ?filename=nombre.csv|zip).
    No requiere multipart: `curl --data-binary @archivo.zip "http://IP:8001/api/v1/ingest/samsung-export?filename=archivo.zip"`."""
    from samsung_parser import parse_bytes
    raw = await request.body()
    if not raw:
        raise HTTPException(400, detail="Cuerpo vacío")
    if "json" in request.headers.get("content-type", "") and not filename.lower().endswith((".csv", ".zip")):
        filename = filename if filename.lower().endswith(".json") else "export.json"
    try:
        parsed = parse_bytes(raw, filename)
        batch = HealthConnectBatch(**parsed)
        counts = ingest_batch(batch)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, detail=f"No se pudo procesar {filename}: {e}")
    briefing = touches_today(batch)
    if briefing:
        background.add_task(run_briefing_job)
    return {"status": "ok", "file": filename, "processed": counts, "briefing_triggered": briefing}


@app.get("/api/v1/briefing/latest")
def latest_briefing():
    with engine.connect() as c:
        row = c.execute(text("SELECT date, readiness_score, summary_md, created_at FROM telemetry.daily_briefings "
                             "ORDER BY date DESC LIMIT 1")).mappings().first()
    if not row:
        raise HTTPException(404, detail="Aún no hay briefings")
    return dict(row)


# ---------- Agente biométrico (LangGraph + MCP + RAG) ----------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    history: List[dict] = []


@app.post("/api/v1/chat")
def chat(req: ChatRequest):
    """Ejecuta el agente LangGraph. Requiere src/agent y dependencias del .venv (no disponibles en la imagen ligera)."""
    agent_dir = Path(__file__).resolve().parents[1] / "agent"
    if not agent_dir.exists():
        raise HTTPException(503, detail="Agente no disponible en este entorno (ejecuta el backend desde .venv)")
    sys.path.insert(0, str(agent_dir))
    try:
        from health_agent import run_health_agent
    except ImportError as e:
        raise HTTPException(503, detail=f"Dependencias del agente no instaladas: {e}")
    try:
        return run_health_agent(req.message, req.history)
    except Exception as e:
        raise HTTPException(500, detail=f"Error del agente: {e}")
