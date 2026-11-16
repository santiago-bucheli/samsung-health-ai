"""Dashboard Streamlit: briefing matutino, telemetría (PostgreSQL + Plotly) y copiloto (LangGraph + MCP + RAG)."""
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

import importlib, charts
importlib.reload(charts)  # noqa: E402
import styles  # noqa: E402

st.set_page_config(page_title="Biometric Copilot", page_icon="🫀", layout="wide")
styles.inject()
TZ = "Europe/Madrid"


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
    return runs, sleep, daily, nut, nut_d


def num(df, col):
    return pd.to_numeric(df[col], errors="coerce") if col in df.columns else pd.Series(dtype="float64")


def split_delta(series: pd.Series) -> float:
    s = pd.to_numeric(series, errors="coerce").dropna()
    h = max(1, len(s) // 2)
    return s.iloc[-h:].mean() - (s.iloc[:-h].mean() if len(s) > h else s.mean())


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


# ------------------------------------------------------------------ sidebar
def sidebar():
    with st.sidebar:
        st.header("📡 Sincronización")
        ts = last_sync()
        if ts:
            age = datetime.now(ts.tzinfo) - ts
            mins = int(age.total_seconds() // 60)
            ago = f"{mins} min" if mins < 120 else f"{mins // 60} h" if mins < 2880 else f"{mins // 1440} d"
            st.metric("Última sincronización del reloj", ts.astimezone().strftime("%d/%m %H:%M"), f"hace {ago}", delta_color="off")
        else:
            st.warning("Sin sincronizaciones todavía")
        ip = local_ip()
        st.markdown("**IP local del portátil (para el móvil)**")
        st.code(f"http://{ip}:8001/api/v1/ingest/health-connect", language="text")
        st.caption(f"Export Samsung: `http://{ip}:8001/api/v1/ingest/samsung-export`  ·  o suelta archivos en `data/auto_ingest/`")
        st.divider()
        st.markdown("**📥 Importación histórica puntual**")
        up = st.file_uploader("CSV / JSON / ZIP de Samsung Health", type=["csv", "json", "zip"])
        if up and st.button("Importar archivo", use_container_width=True):
            try:
                from main import HealthConnectBatch, ingest_batch
                from samsung_parser import parse_bytes
                counts = ingest_batch(HealthConnectBatch(**parse_bytes(up.getvalue(), up.name)))
                st.success(f"Importado: {counts}")
                q.clear()
            except Exception as e:  # noqa: BLE001
                st.error(f"Error: {e}")


# ------------------------------------------------------------------ briefing
def briefing_card():
    from health_agent import generate_morning_briefing, get_briefing, last_sleep_date
    target = last_sleep_date()
    if target is None:
        return
    if st.session_state.pop("regen", False):
        with st.spinner("Regenerando análisis (LangGraph → MCP → pgvector)…"):
            generate_morning_briefing(force=True)
    b = get_briefing(target)
    if b is None:
        with st.spinner("Generando tu Briefing Fisiológico del día (primera vez)…"):
            generate_morning_briefing()
        b = get_briefing(target)
    if not b:
        return
    color = styles.readiness_color(b["readiness_score"])
    with st.container(border=True):
        st.markdown("### ☀️ Briefing Fisiológico del Día (Generado Automáticamente)")
        c1, c2 = st.columns([1, 4])
        with c1:
            st.markdown(f"<div class='readiness' style='color:{color}'>{b['readiness_score']}<span class='muted'>/100</span></div>"
                        f"<div class='muted'>Readiness · {b['date']}</div>", unsafe_allow_html=True)
            st.caption("Generado: " + datetime.fromisoformat(b["created_at"]).astimezone().strftime("%d/%m %H:%M"))
            if st.button("🔄 Regenerar análisis", use_container_width=True):
                st.session_state["regen"] = True
                st.rerun()
        with c2:
            st.markdown(b["summary_md"])
        with st.expander("Trazas del briefing (MCP + RAG)"):
            for t in b["mcp_traces"]:
                st.markdown(f"- `{t['tool_name']}` · {t['latency_ms']} ms")
            for s in b["rag_sources"]:
                st.markdown(f"- `{s['source']}` #{s['chunk_index']} · similitud **{s['similarity']}**")


# ------------------------------------------------------------------ telemetría
def telemetry_view():
    runs, sleep, daily, nut, nut_d = load()
    if runs.empty:
        st.warning("Sin datos: ejecuta sample_data/seed_mock_data.py")
        return
    for col in ("pace", "avg_cadence", "avg_hr", "vo2max", "km"):
        runs[col] = num(runs, col)
    for col in ("deep", "rem", "light", "awake"):
        sleep[col] = num(sleep, col)
    sleep["total_h"] = (sleep.deep + sleep.rem + sleep.light) / 60
    sleep["deep_rem_pct"] = 100 * (sleep.deep + sleep.rem) / (sleep.deep + sleep.rem + sleep.light + sleep.awake)
    k = st.columns(5)
    vo = runs.vo2max.dropna()
    k[0].metric("VO2max actual (mL/kg/min)", f"{vo.iloc[-1]:.1f}" if len(vo) else "N/D", f"{vo.iloc[-1] - vo.iloc[0]:+.1f} vs inicio" if len(vo) > 1 else None)
    k[1].metric("Cadencia media (spm)", f"{runs.avg_cadence.dropna().iloc[-1]:.0f}" if len(runs.avg_cadence.dropna()) else "N/D", f"{runs.avg_cadence.dropna().mean() - 170:+.1f} vs 170" if len(runs.avg_cadence.dropna()) else None)
    k[2].metric("RHR / HRV (bpm / ms)", f"{num(daily, 'resting_hr').mean():.0f} / {num(daily, 'avg_hrv_ms').mean():.0f}",
                f"RHR {split_delta(daily.resting_hr):+.1f} · HRV {split_delta(daily.avg_hrv_ms):+.1f}", delta_color="off")
    k[3].metric("Sueño total · Deep+REM", f"{sleep.total_h.mean():.1f} h · {sleep.deep_rem_pct.mean():.0f}%", f"{split_delta(sleep.total_h):+.2f} h")
    k[4].metric("Kcal / Proteína diaria", f"{num(nut_d, 'kcal').mean():.0f} / {num(nut_d, 'prot').mean():.0f} g", f"{split_delta(nut_d.kcal):+.0f} kcal")

    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader("Biomecánica y capacidad aeróbica")
        st.plotly_chart(charts.biomechanics_chart(runs), use_container_width=True)
    with c2:
        st.subheader("Distribución de zonas FC")
        st.plotly_chart(charts.hr_zones_donut(runs), use_container_width=True)

    st.subheader("Arquitectura del sueño y recuperación (RHR / HRV)")
    st.plotly_chart(charts.sleep_architecture_chart(sleep.merge(daily, on="date", how="left")), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Sueño → Running (correlación)")
        try:
            from server import get_sleep_to_running_correlation
            corr = get_sleep_to_running_correlation(30)
            st.plotly_chart(charts.correlation_scatter(pd.DataFrame(corr["data"])), use_container_width=True)
            pc = {k: v for k, v in corr["pearson_correlations"].items() if k != "n"}
            st.caption(f"Pearson (n={corr['pearson_correlations']['n']}): " + " · ".join(f"{k}={v}" for k, v in pc.items()))
        except Exception as e:  # noqa: BLE001
            st.info(f"Correlación no disponible: {e}")
    with c4:
        st.subheader("Nutrición y suplementación reciente")
        st.dataframe(nut, use_container_width=True, height=330, hide_index=True)


# ------------------------------------------------------------------ chat
QUICK = [
    "Cruza mi sueño profundo y RHR con mi cadencia y VO2max: ¿qué dice la ciencia sobre mi recuperación?",
    "Evalúa mi distribución de zonas Z1-Z5 y recomiéndame ajustes fisiológicos para subir mi VO2max.",
    "Registra hoy 2550 kcal, 145g proteína, 320g carbos, 75g grasa y 'Creatina 5g + Colina/Lecitina 8g', y analiza mi estrategia nutricional.",
]


def inspector(r: dict):
    with st.expander("🔍 Inspector de Arquitectura: Grafo LangGraph, Llamadas MCP (stdio) y Chunks RAG (pgvector)", expanded=True):
        st.caption(f"Modelo: `{r['model_used']}`")
        st.markdown("**Nodos LangGraph recorridos**")
        for s in r["langgraph_steps"]:
            st.markdown(f"- `{s}`")
        st.markdown("**Llamadas MCP (stdio)**")
        for t in r["mcp_traces"]:
            st.markdown(f"- `{t['tool_name']}` · **{t['latency_ms']} ms** {'❌' if t['is_error'] else '✅'}")
            st.json(t["args"], expanded=False)
        st.markdown("**Chunks RAG (pgvector, similitud coseno)**")
        for s in r["rag_sources"]:
            st.markdown(f"- `{s['source']}` #{s['chunk_index']} · similitud **{s['similarity']}**")
            st.caption(s["content"][:400] + "…")


def chat_view():
    from health_agent import run_health_agent
    st.session_state.setdefault("messages", [])
    cols = st.columns(3)
    pending = None
    for i, (c, text) in enumerate(zip(cols, QUICK)):
        if c.button(f"⚡ Consulta {i + 1}", help=text, use_container_width=True):
            pending = text
    st.caption("1 · Sueño/RHR ↔ cadencia/VO2max · 2 · Zonas Z1-Z5 y VO2max · 3 · Registrar nutrición del día")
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
sidebar()
st.title("🫀 Biometric Copilot · Galaxy Watch 7")
tab1, tab2 = st.tabs(["📊 Telemetría y Fisiología", "🧠 Copiloto (LangGraph + MCP + RAG)"])
with tab1:
    try:
        briefing_card()
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudo generar el briefing: {e}")
    telemetry_view()
with tab2:
    chat_view()
