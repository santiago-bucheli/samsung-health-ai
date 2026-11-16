"""Dashboard Streamlit v2: mismo contenido que dashboard.py con el nuevo diseño (ui_kit + charts).

Se guarda como archivo aparte para no tocar el que funciona:
    .\\.venv\\Scripts\\streamlit.exe run src\\app\\dashboard_v2.py --server.port 8502
Cuando estés conforme, renómbralo a dashboard.py.
"""
import socket
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
for sub in ("app", "rag", "agent", "mcp_server", "backend"):
    sys.path.insert(0, str(ROOT / "src" / sub))
from common import get_conn  # noqa: E402  (fallback automático db → localhost)

import charts  # noqa: E402
import ui_kit as ui  # noqa: E402

ui.setup_page()
TZ = "Europe/Madrid"

# Etiquetas legibles para las correlaciones que devuelve el servidor MCP
CORR_LABELS = {
    "deep_vs_cadence": "Sueño profundo y cadencia", "deep_vs_run_hr": "Sueño profundo y FC en carrera",
    "deep_vs_vo2max": "Sueño profundo y VO2max", "rem_vs_cadence": "REM y cadencia",
    "rem_vs_run_hr": "REM y FC en carrera", "rem_vs_vo2max": "REM y VO2max",
    "rhr_vs_cadence": "FC en reposo y cadencia", "rhr_vs_run_hr": "FC en reposo y FC en carrera",
    "rhr_vs_vo2max": "FC en reposo y VO2max",
}
MIN_N_CORR = 10


# ------------------------------------------------------------------ datos
@st.cache_data(ttl=60)
def q(sql: str) -> pd.DataFrame:
    with get_conn() as c:
        cur = c.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def load():
    runs = q(f"""SELECT (started_at AT TIME ZONE '{TZ}')::date AS date, distance_m/1000.0 AS km, avg_pace_s_km/60.0 AS pace,
                 avg_cadence, avg_hr, max_hr, vo2max, hr_zone1_s z1, hr_zone2_s z2, hr_zone3_s z3, hr_zone4_s z4, hr_zone5_s z5
                 FROM telemetry.running_sessions ORDER BY started_at""")
    sleep = q(f"""SELECT wake_date AS date, round(sum(m) FILTER (WHERE stage='deep')) deep, round(sum(m) FILTER (WHERE stage='rem')) rem,
                  round(sum(m) FILTER (WHERE stage='light')) light, round(sum(m) FILTER (WHERE stage='awake')) awake
                  FROM (SELECT ((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date wake_date, stage,
                        extract(epoch FROM stage_end-stage_start)/60.0 m FROM telemetry.sleep_stages) s GROUP BY 1 ORDER BY 1""")
    daily = q("SELECT date, steps, resting_hr, avg_hrv_ms, hrv_day_ms, hrv_night_ms FROM telemetry.daily_metrics ORDER BY date")
    nut = q(f"""SELECT (logged_at AT TIME ZONE '{TZ}')::date AS date, meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes
                FROM telemetry.nutrition_logs ORDER BY logged_at DESC LIMIT 20""")
    nut_d = q(f"""SELECT (logged_at AT TIME ZONE '{TZ}')::date AS date, sum(calories) kcal, sum(protein_g) prot
                  FROM telemetry.nutrition_logs GROUP BY 1 ORDER BY 1""")

    for col in ("pace", "avg_cadence", "avg_hr", "vo2max", "km"):
        runs[col] = num(runs, col)
    for col in ("deep", "rem", "light", "awake"):
        sleep[col] = num(sleep, col)
    asleep = sleep.deep + sleep.rem + sleep.light
    in_bed = asleep + sleep.awake
    sleep["total_h"] = asleep / 60
    sleep["deep_rem_pct"] = 100 * (sleep.deep + sleep.rem) / in_bed.where(in_bed > 0)
    return runs, sleep, daily, nut, nut_d


def num(df, col):
    return pd.to_numeric(df[col], errors="coerce") if col in df.columns else pd.Series(dtype="float64")


def recent(df, col, n=7):
    """(media de los últimos n datos, cambio frente a los n anteriores, serie de los últimos 2n)."""
    s = num(df, col).dropna()
    cur = s.tail(n).mean() if len(s) else None
    prev = s.iloc[-2 * n:-n].mean() if len(s) > n else None
    delta = None if cur is None or prev is None or pd.isna(prev) else cur - prev
    return cur, delta, s.tail(2 * n).tolist()


def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))     # no envía paquetes; solo elige la interfaz LAN
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def last_sync() -> datetime | None:
    with get_conn() as c:
        return c.execute("""SELECT greatest((SELECT max(updated_at) FROM telemetry.sleep_stages),
                                            (SELECT max(updated_at) FROM telemetry.daily_metrics),
                                            (SELECT max(updated_at) FROM telemetry.running_sessions))""").fetchone()[0]


# ------------------------------------------------------------------ barra lateral
def sidebar(ts):
    with st.sidebar:
        st.markdown("#### Estado")
        ui.render(ui.sync_pill(ts))
        ip = local_ip()
        with st.expander("Conectar el móvil"):
            st.caption("Dirección para Health Connect")
            st.code(f"http://{ip}:8001/api/v1/ingest/health-connect", language="text")
            st.caption("Dirección para la exportación de Samsung Health")
            st.code(f"http://{ip}:8001/api/v1/ingest/samsung-export", language="text")
            st.caption("También puedes soltar archivos en data/auto_ingest/")
        with st.expander("Importar historial"):
            up = st.file_uploader("CSV, JSON o ZIP de Samsung Health", type=["csv", "json", "zip"],
                                  label_visibility="collapsed")
            if up and st.button("Importar archivo", **ui.stretch(st.button)):
                try:
                    from main import HealthConnectBatch, ingest_batch
                    from samsung_parser import parse_bytes
                    counts = ingest_batch(HealthConnectBatch(**parse_bytes(up.getvalue(), up.name)))
                    st.success(f"Importado: {counts}")
                    q.clear()
                except Exception as e:  # noqa: BLE001
                    st.error(f"No se pudo importar: {e}")


# ------------------------------------------------------------------ pestaña "Hoy"
def load_briefing():
    from health_agent import generate_morning_briefing, get_briefing, last_sleep_date
    target = last_sleep_date()
    if target is None:
        return None
    if st.session_state.pop("regen", False):
        with st.spinner("Regenerando análisis (LangGraph → MCP → pgvector)…"):
            generate_morning_briefing(force=True)
    b = get_briefing(target)
    if b is None:
        with st.spinner("Generando tu briefing fisiológico del día (primera vez)…"):
            generate_morning_briefing()
        b = get_briefing(target)
    return b or None


def kpis(runs, sleep, daily):
    sl, sl_d, sl_sp = recent(sleep, "total_h")
    dr, dr_d, dr_sp = recent(sleep, "deep_rem_pct")
    hrv, hrv_d, hrv_sp = recent(daily, "avg_hrv_ms")
    rhr, rhr_d, rhr_sp = recent(daily, "resting_hr")
    vo = runs.vo2max.dropna()
    cad = runs.avg_cadence.dropna().tail(5)
    cad_m = cad.mean() if len(cad) else None
    ui.kpi_strip([
        {"label": "Sueño medio, 7 noches", "value": sl, "unit": "h", "delta": sl_d, "delta_unit": "h",
         "delta_label": "vs 7 previas", "good_when": "up", "spark": sl_sp},
        {"label": "Profundo + REM", "value": dr, "unit": "%", "nd": 0, "delta": dr_d, "delta_unit": "pp",
         "delta_label": "vs 7 previas", "good_when": "up", "spark": dr_sp},
        {"label": "HRV", "value": hrv, "unit": "ms", "nd": 0, "delta": hrv_d, "delta_label": "vs 7 previos",
         "good_when": "up", "spark": hrv_sp},
        {"label": "FC en reposo", "value": rhr, "unit": "lpm", "nd": 0, "delta": rhr_d,
         "delta_label": "vs 7 previos", "good_when": "down", "spark": rhr_sp, "spark_color": "#F0647D"},
        {"label": "Cadencia, últimas 5 carreras", "value": cad_m, "unit": "spm", "nd": 0,
         "delta": None if cad_m is None else cad_m - 170, "delta_label": "vs objetivo 170", "good_when": "up",
         "hint": "Sin carreras con cadencia"},
        {"label": "VO2max", "value": vo.iloc[-1] if len(vo) else None, "unit": "ml/kg/min",
         "delta": vo.iloc[-1] - vo.iloc[0] if len(vo) > 1 else None, "delta_label": "desde la primera medición",
         "good_when": "up", "hint": "El reloj no lo estimó en tus carreras"},
    ])


def today_tab(runs, sleep, daily, ts):
    try:
        b = load_briefing()
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudo generar el briefing: {e}")
        b = None

    if b:
        created = datetime.fromisoformat(b["created_at"]).astimezone()
        ui.hero(
            b["readiness_score"],
            b.get("headline") or "Tu readiness de hoy",
            f"Briefing generado el {created:%d/%m a las %H:%M} con los datos de la noche del {b['date']}.",
        )
        if ts is not None and ts.astimezone() > created:
            st.info("Hay datos nuevos del reloj desde que se generó este briefing. Pulsa «Regenerar análisis».")
        if st.button("Regenerar análisis"):
            st.session_state["regen"] = True
            st.rerun()

    kpis(runs, sleep, daily)

    if b:
        ui.section("Briefing del día", "Análisis del copiloto sobre tu sueño, recuperación y entrenamiento.")
        with ui.keyed_container("brief-md"):
            st.markdown(b["summary_md"])
        with st.expander("Trazas del briefing (MCP + RAG)"):
            for t in b["mcp_traces"]:
                st.markdown(f"- `{t['tool_name']}`: {t['latency_ms']} ms")
            for s in b["rag_sources"]:
                st.markdown(f"- `{s['source']}` #{s['chunk_index']}, similitud **{s['similarity']}**")


# ------------------------------------------------------------------ pestañas de detalle
def recovery_tab(sleep, daily):
    ui.section("Sueño, HRV y frecuencia cardiaca en reposo", "Arriba, horas por fase. Abajo, medias móviles de 7 días.")
    merged = sleep.merge(daily, on="date", how="left")
    ui.plot(charts.sleep_architecture_chart(ui.range_filter(merged, key="rng_sleep")), key="sleep")


def correlation_block():
    ui.section("Sueño y rendimiento", "Relación entre el sueño de la noche previa y cómo corres al día siguiente.")
    try:
        from server import get_sleep_to_running_correlation
        corr = get_sleep_to_running_correlation(30)
        ui.plot(charts.correlation_scatter(pd.DataFrame(corr["data"]), min_n=MIN_N_CORR), key="corr")
        pc = corr["pearson_correlations"]
        n = pc.get("n") or 0
        if n >= MIN_N_CORR:
            rows = [f"{CORR_LABELS.get(k, k)}: r = {ui.fmt(v, 2)}" for k, v in pc.items() if k != "n" and v is not None]
            st.caption(f"Correlación de Pearson con {n} carreras. " + " | ".join(rows))
    except Exception as e:  # noqa: BLE001
        ui.empty_state("Correlación no disponible", str(e))


def running_tab(runs):
    left, right = st.columns([3, 2], gap="large")
    with left:
        ui.section("Capacidad aeróbica y biomecánica")
        ui.plot(charts.biomechanics_chart(runs), key="bio")
    with right:
        ui.section("Tiempo por zona de FC")
        ui.plot(charts.hr_zones_donut(runs), key="zones")
    correlation_block()


def nutrition_tab(nut, nut_d):
    ui.section("Nutrición y suplementación")
    if nut.empty:
        ui.empty_state("Sin registros de nutrición",
                       "Registra una comida desde la pestaña Copiloto o importa food_intake desde Samsung Health.")
        return
    kc, kc_d, kc_sp = recent(nut_d, "kcal")
    pr, pr_d, pr_sp = recent(nut_d, "prot")
    ui.kpi_strip([
        {"label": "Calorías diarias, media", "value": kc, "unit": "kcal", "nd": 0, "delta": kc_d,
         "delta_label": "vs días previos", "spark": kc_sp},
        {"label": "Proteína diaria, media", "value": pr, "unit": "g", "nd": 0, "delta": pr_d,
         "delta_label": "vs días previos", "good_when": "up", "spark": pr_sp},
    ])
    ui.table(nut, height=330)


# ------------------------------------------------------------------ copiloto
QUICK = [
    "Cruza mi sueño profundo y RHR con mi cadencia y VO2max: ¿qué dice la ciencia sobre mi recuperación?",
    "Evalúa mi distribución de zonas Z1-Z5 y recomiéndame ajustes fisiológicos para subir mi VO2max.",
    "Registra hoy 2550 kcal, 145g proteína, 320g carbos, 75g grasa y 'Creatina 5g + Colina/Lecitina 8g', y analiza mi estrategia nutricional.",
]


def inspector(r: dict):
    with st.expander("Inspector de arquitectura: grafo LangGraph, llamadas MCP y chunks RAG"):
        st.caption(f"Modelo: `{r['model_used']}`")
        st.markdown("**Nodos LangGraph recorridos**")
        for s in r["langgraph_steps"]:
            st.markdown(f"- `{s}`")
        st.markdown("**Llamadas MCP (stdio)**")
        for t in r["mcp_traces"]:
            st.markdown(f"- `{t['tool_name']}`: **{t['latency_ms']} ms**, {'con error' if t['is_error'] else 'correcta'}")
            st.json(t["args"], expanded=False)
        st.markdown("**Chunks RAG (pgvector, similitud coseno)**")
        for s in r["rag_sources"]:
            st.markdown(f"- `{s['source']}` #{s['chunk_index']}, similitud **{s['similarity']}**")
            st.caption(s["content"][:400] + "…")


def chat_view():
    from health_agent import run_health_agent
    st.session_state.setdefault("messages", [])
    ui.section("Copiloto biométrico", "Pregunta sobre tus datos. El agente consulta tu base de datos y la literatura indexada.")
    cols = st.columns(3)
    pending = None
    for i, (c, text) in enumerate(zip(cols, QUICK)):
        if c.button(f"Consulta {i + 1}", help=text, **ui.stretch(st.button)):
            pending = text
    st.caption("1: sueño y RHR frente a cadencia y VO2max. 2: zonas Z1-Z5 y VO2max. 3: registrar la nutrición del día.")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("result"):
                inspector(m["result"])
    prompt = st.chat_input("Pregunta a tu copiloto biométrico…") or pending
    if prompt:
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages]
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("LangGraph → MCP → pgvector…"):
                try:
                    r = run_health_agent(prompt, history)
                except Exception as e:  # noqa: BLE001
                    st.error(f"Error del agente: {e}")
                    st.session_state.messages.append({"role": "assistant", "content": f"Error: {e}"})
                    return
            st.markdown(r["answer"])
            inspector(r)
        st.session_state.messages.append({"role": "assistant", "content": r["answer"], "result": r})
        q.clear()


# ------------------------------------------------------------------ main
try:
    ts = last_sync()
    runs, sleep, daily, nut, nut_d = load()
except Exception as e:  # noqa: BLE001
    ui.header("Biometric Copilot", "Galaxy Watch 7")
    st.error(f"No se pudo leer la base de datos: {e}")
    st.caption("Comprueba que PostgreSQL está en marcha (docker ps) y recarga la página.")
    st.stop()

sidebar(ts)
ui.header("Biometric Copilot", "Galaxy Watch 7", ts)
tab_today, tab_rec, tab_run, tab_nut, tab_chat = st.tabs(["Hoy", "Recuperación", "Running", "Nutrición", "Copiloto"])
with tab_today:
    today_tab(runs, sleep, daily, ts)
with tab_rec:
    recovery_tab(sleep, daily)
with tab_run:
    running_tab(runs)
with tab_nut:
    nutrition_tab(nut, nut_d)
with tab_chat:
    chat_view()
st.caption("Orientación para el entrenamiento. No sustituye el consejo de un profesional sanitario.")
