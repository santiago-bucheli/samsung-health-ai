"""Servidor MCP analítico (FastMCP) sobre telemetry.* y knowledge.* en PostgreSQL."""
import sys
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rag"))
from common import embed, get_conn, vec_literal  # noqa: E402

TZ = "Europe/Madrid"
mcp = FastMCP("samsung-health-ai")


def _ensure_schema() -> None:
    with get_conn() as c:
        c.execute("ALTER TABLE telemetry.nutrition_logs ADD COLUMN IF NOT EXISTS supplements_notes TEXT")


def _rows(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with get_conn() as c:
        cur = c.execute(sql, params)
        cols = [d.name for d in cur.description]
        return [_clean(dict(zip(cols, r))) for r in cur.fetchall()]


def _clean(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if hasattr(v, "isoformat"):
            v = v.isoformat()
        elif hasattr(v, "as_integer_ratio") and not isinstance(v, (int, float)):
            v = float(v)  # Decimal
        if isinstance(v, float):
            v = round(v, 2)
        out[k] = v
    return out


@mcp.tool()
def get_running_analytics(days: int = 30) -> dict:
    """Analiza los entrenamientos de running de los últimos `days` días (telemetry.running_sessions).

    Devuelve: `summary` (nº sesiones, km totales, ritmo medio min/km, cadencia media spm, FC media y máxima,
    % de tiempo en cada zona de FC Z1-Z5, VO2max inicial/final/variación) y `sessions` (serie temporal
    con fecha, distancia km, ritmo, cadencia, FC media/máx, VO2max y segundos por zona).
    Úsala para preguntas sobre volumen, intensidad, evolución de forma física y tendencia del VO2max.

    Args:
        days: ventana temporal en días hacia atrás desde hoy (por defecto 30).
    """
    sessions = _rows(
        f"""SELECT (started_at AT TIME ZONE '{TZ}')::date AS date, round((distance_m/1000)::numeric,2) AS distance_km,
                   round((duration_s/60.0)::numeric,1) AS duration_min,
                   round((avg_pace_s_km/60.0)::numeric,2) AS pace_min_km, avg_cadence, avg_hr, max_hr, vo2max,
                   hr_zone1_s, hr_zone2_s, hr_zone3_s, hr_zone4_s, hr_zone5_s
            FROM telemetry.running_sessions WHERE started_at >= now() - make_interval(days => %s)
            ORDER BY started_at""", (days,))
    if not sessions:
        return {"days": days, "summary": None, "sessions": []}
    n = len(sessions)
    zones = [sum(s[f"hr_zone{i}_s"] or 0 for s in sessions) for i in range(1, 6)]
    zt = sum(zones) or 1
    avg = lambda k: round(sum(s[k] for s in sessions if s[k] is not None) / max(1, sum(1 for s in sessions if s[k] is not None)), 2)
    vo = [s["vo2max"] for s in sessions if s["vo2max"] is not None]
    summary = {
        "sessions": n, "total_km": round(sum(s["distance_km"] for s in sessions), 1),
        "avg_pace_min_km": avg("pace_min_km"), "avg_cadence_spm": avg("avg_cadence"),
        "avg_hr": avg("avg_hr"), "max_hr": max(s["max_hr"] for s in sessions if s["max_hr"]),
        "hr_zone_pct": {f"Z{i+1}": round(100 * z / zt, 1) for i, z in enumerate(zones)},
        "vo2max_first": vo[0] if vo else None, "vo2max_last": vo[-1] if vo else None,
        "vo2max_trend": round(vo[-1] - vo[0], 2) if vo else None,
    }
    return {"days": days, "summary": summary, "sessions": sessions}


@mcp.tool()
def get_sleep_and_recovery(days: int = 14) -> dict:
    """Analiza sueño y recuperación de los últimos `days` días (telemetry.sleep_stages + telemetry.daily_metrics).

    Por cada noche devuelve horas totales dormidas, minutos y % por fase (deep, rem, light, awake), junto con
    la FC en reposo, HRV y pasos del día de despertar. Incluye también promedios del periodo.
    Úsala para evaluar calidad del sueño, déficit de sueño profundo/REM y estado de recuperación.

    Args:
        days: ventana temporal en días hacia atrás (por defecto 14).
    """
    nights = _rows(
        f"""WITH n AS (
              SELECT ((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date AS wake_date, stage,
                     sum(extract(epoch FROM stage_end-stage_start))/60.0 AS mins
              FROM telemetry.sleep_stages WHERE stage_start >= now() - make_interval(days => %s)
              GROUP BY 1,2),
            p AS (SELECT wake_date,
                    sum(mins) FILTER (WHERE stage<>'awake') AS asleep_min,
                    sum(mins) AS in_bed_min,
                    coalesce(sum(mins) FILTER (WHERE stage='deep'),0) AS deep_min,
                    coalesce(sum(mins) FILTER (WHERE stage='rem'),0) AS rem_min,
                    coalesce(sum(mins) FILTER (WHERE stage='light'),0) AS light_min,
                    coalesce(sum(mins) FILTER (WHERE stage='awake'),0) AS awake_min
                  FROM n GROUP BY 1)
            SELECT p.wake_date AS date, round((asleep_min/60)::numeric,2) AS sleep_hours,
                   round(deep_min::numeric,0) AS deep_min, round(rem_min::numeric,0) AS rem_min,
                   round(light_min::numeric,0) AS light_min, round(awake_min::numeric,0) AS awake_min,
                   round((100*deep_min/in_bed_min)::numeric,1) AS deep_pct, round((100*rem_min/in_bed_min)::numeric,1) AS rem_pct,
                   round((100*light_min/in_bed_min)::numeric,1) AS light_pct, round((100*awake_min/in_bed_min)::numeric,1) AS awake_pct,
                   d.resting_hr, d.avg_hrv_ms, d.steps
            FROM p LEFT JOIN telemetry.daily_metrics d ON d.date = p.wake_date ORDER BY p.wake_date""", (days,))
    if not nights:
        return {"days": days, "averages": None, "nights": []}
    keys = ["sleep_hours", "deep_pct", "rem_pct", "light_pct", "awake_pct", "resting_hr", "avg_hrv_ms", "steps"]
    averages = {}
    for k in keys:
        vals = [float(x[k]) for x in nights if x[k] is not None]
        averages[k] = round(sum(vals) / len(vals), 2) if vals else None
    return {"days": days, "nights_count": len(nights), "averages": averages, "nights": nights}


@mcp.tool()
def get_sleep_to_running_correlation(days: int = 30) -> dict:
    """Cruza (SQL JOIN) el sueño de la noche previa con la sesión de running del día y las métricas diarias.

    Para cada día con carrera devuelve: minutos de sueño profundo/REM y horas totales de la noche anterior, FC en
    reposo y HRV de ese día, y los resultados de la carrera (cadencia, FC media, VO2max, ritmo). Además calcula
    coeficientes de correlación de Pearson (corr) entre sueño profundo/REM/RHR y cadencia, FC de carrera y VO2max.
    Valores cercanos a ±1 indican relación fuerte; con pocas sesiones interprétalos con cautela.

    Args:
        days: ventana temporal en días hacia atrás (por defecto 30).
    """
    base = f"""
      WITH sl AS (
        SELECT ((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date AS d,
               sum(extract(epoch FROM stage_end-stage_start)) FILTER (WHERE stage='deep')/60.0 AS deep_min,
               sum(extract(epoch FROM stage_end-stage_start)) FILTER (WHERE stage='rem')/60.0 AS rem_min,
               sum(extract(epoch FROM stage_end-stage_start)) FILTER (WHERE stage<>'awake')/3600.0 AS sleep_h
        FROM telemetry.sleep_stages GROUP BY 1),
      j AS (
        SELECT (r.started_at AT TIME ZONE '{TZ}')::date AS run_date, sl.deep_min, sl.rem_min, sl.sleep_h,
               dm.resting_hr, dm.avg_hrv_ms, r.avg_cadence, r.avg_hr AS run_avg_hr, r.vo2max,
               r.avg_pace_s_km/60.0 AS pace_min_km
        FROM telemetry.running_sessions r
        JOIN sl ON sl.d = (r.started_at AT TIME ZONE '{TZ}')::date
        JOIN telemetry.daily_metrics dm ON dm.date = (r.started_at AT TIME ZONE '{TZ}')::date
        WHERE r.started_at >= now() - make_interval(days => %s))
    """
    rows = _rows(base + """SELECT run_date, round(sleep_h::numeric,2) AS sleep_h_prev_night, round(deep_min::numeric,0) AS deep_min,
                 round(rem_min::numeric,0) AS rem_min, resting_hr, avg_hrv_ms, avg_cadence, run_avg_hr, vo2max,
                 round(pace_min_km::numeric,2) AS pace_min_km FROM j ORDER BY run_date""", (days,))
    corr = _rows(base + """SELECT count(*) AS n,
        corr(deep_min, avg_cadence) AS deep_vs_cadence, corr(deep_min, run_avg_hr) AS deep_vs_run_hr, corr(deep_min, vo2max) AS deep_vs_vo2max,
        corr(rem_min, avg_cadence) AS rem_vs_cadence, corr(rem_min, run_avg_hr) AS rem_vs_run_hr, corr(rem_min, vo2max) AS rem_vs_vo2max,
        corr(resting_hr, avg_cadence) AS rhr_vs_cadence, corr(resting_hr, run_avg_hr) AS rhr_vs_run_hr, corr(resting_hr, vo2max) AS rhr_vs_vo2max
        FROM j""", (days,))
    return {"days": days, "paired_sessions": len(rows), "pearson_correlations": corr[0] if corr else None, "data": rows}


@mcp.tool()
def get_and_log_nutrition(
    days: int = 14,
    new_entry_date: str | None = None,
    calories: int | None = None,
    protein_g: float | None = None,
    carbs_g: float | None = None,
    fat_g: float | None = None,
    supplements_notes: str | None = None,
) -> dict:
    """Consulta y/o registra nutrición y suplementación (telemetry.nutrition_logs). Herramienta bidireccional.

    Siempre devuelve los registros de los últimos `days` días y totales diarios de macros. Si se pasa
    `new_entry_date` (YYYY-MM-DD) junto con calorías/macros y/o `supplements_notes` (p. ej. "creatina 5 g, lecitina
    de soja 8 g"), hace UPSERT de una entrada 'chat_entry' para ese día (re-enviar el mismo día actualiza, no duplica;
    los campos omitidos conservan su valor anterior).

    Args:
        days: ventana de consulta en días hacia atrás (por defecto 14).
        new_entry_date: fecha ISO (YYYY-MM-DD) de la nueva entrada; None para solo consultar.
        calories: kcal totales de la entrada.
        protein_g: gramos de proteína.
        carbs_g: gramos de carbohidratos.
        fat_g: gramos de grasa.
        supplements_notes: texto libre con suplementos tomados (creatina, colina, etc.).
    """
    _ensure_schema()
    logged = None
    if new_entry_date:
        d = date.fromisoformat(new_entry_date)
        with get_conn() as c:
            c.execute(
                f"""INSERT INTO telemetry.nutrition_logs (logged_at, meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes)
                    VALUES (((%s::date + time '12:00') AT TIME ZONE '{TZ}'), 'chat_entry', %s, %s, %s, %s, %s)
                    ON CONFLICT (logged_at, meal_type) DO UPDATE SET
                      calories=COALESCE(EXCLUDED.calories, telemetry.nutrition_logs.calories),
                      protein_g=COALESCE(EXCLUDED.protein_g, telemetry.nutrition_logs.protein_g),
                      carbs_g=COALESCE(EXCLUDED.carbs_g, telemetry.nutrition_logs.carbs_g),
                      fat_g=COALESCE(EXCLUDED.fat_g, telemetry.nutrition_logs.fat_g),
                      supplements_notes=COALESCE(EXCLUDED.supplements_notes, telemetry.nutrition_logs.supplements_notes),
                      updated_at=now()""",
                (d, calories, protein_g, carbs_g, fat_g, supplements_notes))
        logged = {"upserted_for": d.isoformat(), "calories": calories, "protein_g": protein_g,
                  "carbs_g": carbs_g, "fat_g": fat_g, "supplements_notes": supplements_notes}
    daily = _rows(
        f"""SELECT (logged_at AT TIME ZONE '{TZ}')::date AS date, round(sum(calories)::numeric,0) AS kcal,
                   round(sum(protein_g)::numeric,1) AS protein_g, round(sum(carbs_g)::numeric,1) AS carbs_g,
                   round(sum(fat_g)::numeric,1) AS fat_g, string_agg(supplements_notes, '; ') AS supplements
            FROM telemetry.nutrition_logs WHERE logged_at >= now() - make_interval(days => %s)
            GROUP BY 1 ORDER BY 1""", (days,))
    recent = _rows(
        """SELECT logged_at, meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes
           FROM telemetry.nutrition_logs WHERE logged_at >= now() - make_interval(days => %s)
           ORDER BY logged_at DESC LIMIT 15""", (days,))
    avgs = {}
    if daily:
        for k in ("kcal", "protein_g", "carbs_g", "fat_g"):
            vals = [float(x[k]) for x in daily if x[k] is not None]
            avgs[k] = round(sum(vals) / len(vals), 1) if vals else None
    return {"days": days, "logged": logged, "daily_avg": avgs, "daily_totals": daily, "latest_entries": recent}


@mcp.tool()
def search_scientific_knowledge(query: str, top_k: int = 4) -> dict:
    """Búsqueda semántica (RAG) en la base de conocimiento científica (knowledge.scientific_chunks, pgvector).

    Vectoriza la consulta con Gemini (task_type RETRIEVAL_QUERY, 768 dims) y recupera los `top_k` fragmentos más
    similares por distancia coseno (operador <=>, índice HNSW). Cubre fisiología del VO2max, zonas de FC, cadencia,
    arquitectura del sueño, creatina, colina/lecitina, avena, polifenoles y nutrición post-entreno.
    Cita siempre `source` al responder. `similarity` = 1 - distancia coseno (más alto = más relevante).

    Args:
        query: pregunta o tema en lenguaje natural.
        top_k: número de fragmentos a devolver (1-20, por defecto 4).
    """
    top_k = max(1, min(top_k, 20))
    vec = vec_literal(embed([query], "RETRIEVAL_QUERY")[0])
    results = _rows(
        """SELECT source, chunk_index, round((1 - (embedding <=> %s::vector))::numeric, 4) AS similarity, content
           FROM knowledge.scientific_chunks ORDER BY embedding <=> %s::vector LIMIT %s""", (vec, vec, top_k))
    return {"query": query, "top_k": top_k, "results": results}


if __name__ == "__main__":
    _ensure_schema()
    mcp.run()
