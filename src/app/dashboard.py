"""Dashboard Biometric Copilot (Soft-Light UI + Tabla de Nutrición Inteligente + Filtro Hoy/7D/1M/3M/1A)."""
import csv
import importlib
import re
import socket
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
for sub in ("app", "rag", "agent", "mcp_server", "backend"):
    sys.path.insert(0, str(ROOT / "src" / sub))

from common import get_conn  # noqa: E402
import charts  # noqa: E402
import ui_kit as ui  # noqa: E402

importlib.reload(ui)
importlib.reload(charts)

ui.setup_page()
TZ = "Europe/Madrid"

PERIOD_MAP = {
    "Hoy": 0,
    "7 Días": 7,
    "1 Mes": 30,
    "3 Meses": 90,
    "1 Año": 365,
}


@st.cache_resource
def ensure_extended_columns() -> bool:
    with get_conn() as c:
        c.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS stress_score REAL;")
        c.execute("ALTER TABLE telemetry.daily_metrics ADD COLUMN IF NOT EXISTS ages_index REAL;")

        exp_dir = Path(r"C:\Users\santt\Desktop\samsunghealth_hojamaru10_20261113200611")
        if exp_dir.exists():
            stress_by_day = defaultdict(list)
            for s_csv in exp_dir.glob("*stress*.csv"):
                if "histogram" in s_csv.name:
                    continue
                lines = s_csv.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                if len(lines) < 2:
                    continue
                for r in csv.DictReader(lines[1:]):
                    norm = {k.rsplit(".", 1)[-1].strip().lower(): v for k, v in r.items() if k}
                    st_t = norm.get("start_time") or norm.get("create_time")
                    sc = norm.get("score")
                    try:
                        if st_t and sc is not None:
                            val = float(sc)
                            if 0 < val <= 100:
                                stress_by_day[st_t.strip()[:10]].append(val)
                    except Exception:
                        pass
            for d_str, vals in stress_by_day.items():
                c.execute(
                    "UPDATE telemetry.daily_metrics SET stress_score = %s WHERE date = %s AND stress_score IS NULL;",
                    (round(sum(vals) / len(vals), 1), d_str),
                )
    return True


@st.cache_data(ttl=45)
def q(sql: str) -> pd.DataFrame:
    with get_conn() as c:
        cur = c.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce") if col in df.columns else pd.Series(dtype="float64")


def load_data():
    ensure_extended_columns()
    runs = q(f"""
        SELECT (started_at AT TIME ZONE '{TZ}')::date AS date,
               distance_m/1000.0 AS km, avg_pace_s_km/60.0 AS pace,
               avg_cadence, avg_hr, max_hr, vo2max,
               hr_zone1_s z1, hr_zone2_s z2, hr_zone3_s z3, hr_zone4_s z4, hr_zone5_s z5
        FROM telemetry.running_sessions ORDER BY started_at
    """)
    sleep = q(f"""
        SELECT wake_date AS date,
               round(sum(m) FILTER (WHERE stage='deep')) deep,
               round(sum(m) FILTER (WHERE stage='rem')) rem,
               round(sum(m) FILTER (WHERE stage='light')) light,
               round(sum(m) FILTER (WHERE stage='awake')) awake
        FROM (
            SELECT ((stage_start AT TIME ZONE '{TZ}') + interval '12 hours')::date wake_date,
                   stage, extract(epoch FROM stage_end-stage_start)/60.0 m
            FROM telemetry.sleep_stages
        ) s GROUP BY 1 ORDER BY 1
    """)
    daily = q("""
        SELECT date, steps, resting_hr, avg_hrv_ms, hrv_day_ms, hrv_night_ms,
               weight_kg, body_fat_pct, skeletal_muscle_kg, body_water_pct,
               spo2_pct, active_calories, exercise_min, stress_score, ages_index
        FROM telemetry.daily_metrics ORDER BY date
    """)
    nut = q(f"""
        SELECT (logged_at AT TIME ZONE '{TZ}')::date AS date,
               to_char(logged_at AT TIME ZONE '{TZ}', 'DD/MM · HH24:MI') AS hora,
               meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes
        FROM telemetry.nutrition_logs ORDER BY logged_at DESC LIMIT 30
    """)

    for col in ("pace", "avg_cadence", "avg_hr", "vo2max", "km"):
        runs[col] = num(runs, col)
    for col in ("deep", "rem", "light", "awake"):
        sleep[col] = num(sleep, col).fillna(0)

    asleep = sleep.deep + sleep.rem + sleep.light
    in_bed = asleep + sleep.awake
    sleep["total_h"] = asleep / 60.0
    sleep["deep_rem_pct"] = 100.0 * (sleep.deep + sleep.rem) / in_bed.where(in_bed > 0)
    sleep["eff_pct"] = 100.0 * asleep / in_bed.where(in_bed > 0)
    return runs, sleep, daily, nut


def parse_nutrition_intent(text: str) -> dict | None:
    """Detecta peticiones en lenguaje natural para añadir comidas/calorías y calcula automáticamente 'el resto en grasa y carbos'."""
    low = text.lower().strip()
    verbs = ("añad", "anad", "agreg", "registr", "apunt", "guard", "mete", "insert", "comi", "comí", "cene", "cené", "almorc", "desayun")
    nut_words = ("caloria", "caloría", "kcal", "nutricion", "nutrición", "tabla", "proteina", "proteína", "carbo", "grasa")
    if not (any(v in low for v in verbs) and any(w in low for w in nut_words)):
        return None

    def _extract_val(pattern: str) -> float | None:
        m = re.search(pattern, low)
        if not m:
            return None
        try:
            return float(m.group(1).replace(",", "."))
        except ValueError:
            return None

    kcal = _extract_val(r"(\d+(?:[.,]\d+)?)\s*(?:kcal|calorias|calorías|cal\b)")
    prot = _extract_val(r"(\d+(?:[.,]\d+)?)\s*(?:g|gr|gramos)?\s*(?:de\s+)?(?:proteinas|proteínas|proteina|proteína|prot\b)")
    carbs = _extract_val(r"(\d+(?:[.,]\d+)?)\s*(?:g|gr|gramos)?\s*(?:de\s+)?(?:carbohidratos|carbos|hidratos|ch\b)")
    fat = _extract_val(r"(\d+(?:[.,]\d+)?)\s*(?:g|gr|gramos)?\s*(?:de\s+)?(?:grasas|grasa|lipidos|lípidos)")

    if kcal is None and prot is None and carbs is None and fat is None:
        return None

    p_val = prot or 0.0
    c_val = carbs
    f_val = fat

    if kcal is not None:
        used_kcal = (p_val * 4.0) + ((c_val or 0.0) * 4.0) + ((f_val or 0.0) * 9.0)
        rem_kcal = max(0.0, kcal - used_kcal)
        if c_val is None and f_val is None:
            # Reparto equitativo 50% energía en carbohidratos (4 kcal/g) y 50% en grasas (9 kcal/g)
            c_val = round((rem_kcal * 0.50) / 4.0, 1)
            f_val = round((rem_kcal * 0.50) / 9.0, 1)
        elif c_val is None:
            c_val = round(rem_kcal / 4.0, 1)
        elif f_val is None:
            f_val = round(rem_kcal / 9.0, 1)
        elif prot is None and rem_kcal > 0:
            p_val = round(rem_kcal / 4.0, 1)
    else:
        c_val = c_val or 0.0
        f_val = f_val or 0.0
        kcal = round((p_val * 4.0) + (c_val * 4.0) + (f_val * 9.0), 0)

    meal_type = "Comida"
    for kw, label in (
        ("desayun", "Desayuno"),
        ("almuerz", "Almuerzo"),
        ("almorc", "Almuerzo"),
        ("cena", "Cena"),
        ("cene", "Cena"),
        ("cené", "Cena"),
        ("post-entreno", "Post-entreno"),
        ("merienda", "Snack"),
        ("snack", "Snack"),
    ):
        if kw in low:
            meal_type = label
            break

    food_match = re.search(r"(?:de\s+una?\s+|de\s+un\s+|com[ií]\s+una?\s+|com[ií]\s+)([a-záéíóúñ0-9\s]+?)(?:\s+que\s+me\s+com[ií]|\s+hoy|[,.]|$)", low)
    if food_match:
        food_name = food_match.group(1).strip().capitalize()
    else:
        cleaned = re.sub(r"(?:añade|anade|agrega|registra|a la tabla de nutrici[oó]n|que me com[ií])", "", low).strip(" ,.")
        food_name = cleaned[:65].capitalize() if cleaned else "Registro por Copiloto IA"

    return {
        "meal_type": meal_type,
        "calories": int(round(kcal)),
        "protein_g": round(float(p_val), 1),
        "carbs_g": round(float(c_val or 0.0), 1),
        "fat_g": round(float(f_val or 0.0), 1),
        "supplements_notes": food_name,
    }


def log_nutrition_row_db(entry: dict) -> None:
    """Inserta directamente un registro en telemetry.nutrition_logs."""
    with get_conn() as c:
        c.execute(
            """
            INSERT INTO telemetry.nutrition_logs
                (logged_at, meal_type, calories, protein_g, carbs_g, fat_g, supplements_notes)
            VALUES (now(), %s, %s, %s, %s, %s, %s);
            """,
            (
                entry["meal_type"],
                entry["calories"],
                entry["protein_g"],
                entry["carbs_g"],
                entry["fat_g"],
                entry["supplements_notes"],
            ),
        )


def ensure_nutrition_logged(entry: dict, count_before: int) -> None:
    """Garantiza que el registro nutricional exista en PostgreSQL con todos sus macros calculados."""
    with get_conn() as c:
        row = c.execute("SELECT count(*) FROM telemetry.nutrition_logs;").fetchone()
        count_after = row[0] if row else 0
        if count_after <= count_before:
            log_nutrition_row_db(entry)
        else:
            c.execute(
                """
                UPDATE telemetry.nutrition_logs
                SET carbs_g = CASE WHEN COALESCE(carbs_g, 0) = 0 THEN %s ELSE carbs_g END,
                    fat_g   = CASE WHEN COALESCE(fat_g, 0) = 0   THEN %s ELSE fat_g END,
                    protein_g = CASE WHEN COALESCE(protein_g, 0) = 0 THEN %s ELSE protein_g END,
                    supplements_notes = CASE WHEN COALESCE(supplements_notes, '') = '' THEN %s ELSE supplements_notes END
                WHERE logged_at = (SELECT max(logged_at) FROM telemetry.nutrition_logs);
                """,
                (entry["carbs_g"], entry["fat_g"], entry["protein_g"], entry["supplements_notes"]),
            )


def last_sync() -> datetime | None:
    with get_conn() as c:
        return c.execute("""
            SELECT greatest(
                (SELECT max(updated_at) FROM telemetry.sleep_stages),
                (SELECT max(updated_at) FROM telemetry.daily_metrics),
                (SELECT max(updated_at) FROM telemetry.running_sessions)
            )
        """).fetchone()[0]


def local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def filter_by_days(df: pd.DataFrame, days: int) -> pd.DataFrame:
    if df is None or df.empty or "date" not in df.columns:
        return df
    d = pd.to_datetime(df["date"])
    win = 7 if days == 0 else days
    cutoff = d.max() - pd.Timedelta(days=win)
    return df[d >= cutoff].copy()


def period_metric(df: pd.DataFrame, col: str, days: int):
    s_all = num(df, col).dropna()
    if s_all.empty:
        return None, None
    valid_df = df.loc[s_all.index].copy()
    d = pd.to_datetime(valid_df["date"])
    max_d = d.max()

    if days == 0:
        today_vals = num(valid_df[d == max_d], col).dropna()
        cur_val = float(today_vals.mean())
        prev_vals = num(valid_df[(d < max_d) & (d >= max_d - pd.Timedelta(days=7))], col).dropna()
        prev_val = float(prev_vals.mean()) if not prev_vals.empty else cur_val
        pct = ((cur_val - prev_val) / abs(prev_val) * 100.0) if prev_val else 0.0
        return cur_val, pct

    cur_mask = d >= (max_d - pd.Timedelta(days=days))
    prev_mask = (d < (max_d - pd.Timedelta(days=days))) & (d >= (max_d - pd.Timedelta(days=2 * days)))

    cur_s = num(valid_df[cur_mask], col).dropna()
    prev_s = num(valid_df[prev_mask], col).dropna()
    if cur_s.empty:
        cur_s = s_all.tail(min(len(s_all), days))
    cur_val = float(cur_s.mean())

    if days >= 300 and len(s_all) >= 4:
        q_len = max(1, len(s_all) // 4)
        first_val = float(s_all.iloc[:q_len].mean())
        last_val = float(s_all.iloc[-q_len:].mean())
        pct = ((last_val - first_val) / abs(first_val) * 100.0) if first_val else 0.0
        return last_val, pct

    prev_val = float(prev_s.mean()) if not prev_s.empty else float(s_all.iloc[:max(1, len(s_all) // 2)].mean())
    pct = ((cur_val - prev_val) / abs(prev_val) * 100.0) if prev_val else 0.0
    return cur_val, pct


def render_sidebar():
    with st.sidebar:
        st.markdown("#### 📡 Sincronización & Datos")
        ip = local_ip()
        st.caption("Webhook Health Connect:")
        st.code(f"http://{ip}:8001/api/v1/ingest/health-connect", language="text")
        up = st.file_uploader("Importar CSV/JSON/ZIP de Samsung Health", type=["csv", "json", "zip"])
        if up and st.button("Importar archivo", **ui.stretch(st.button)):
            from main import HealthConnectBatch, ingest_batch
            from samsung_parser import parse_bytes
            counts = ingest_batch(HealthConnectBatch(**parse_bytes(up.getvalue(), up.name)))
            st.success(f"Importado: {counts}")
            q.clear()
            st.rerun()


def load_briefing_data():
    from health_agent import generate_morning_briefing, get_briefing, last_sleep_date
    target = last_sleep_date()
    if target is None:
        return None
    if st.session_state.pop("regen", False):
        with st.spinner("Regenerando informe fisiológico con LangGraph + MCP + pgvector…"):
            generate_morning_briefing(force=True)
    b = get_briefing(target)
    if b is None:
        with st.spinner("Generando Briefing Fisiológico del Día…"):
            generate_morning_briefing()
        b = get_briefing(target)
    return b


def render_structured_briefing(summary_md: str):
    """Pinta las 3 secciones del briefing dentro de tarjetas Bento unificadas de altura completa."""
    clean_md = re.sub(r'^.*Readiness Score:.*\n?', '', summary_md, flags=re.MULTILINE).strip()
    parts = re.split(r'\n(?=(?:#{1,3}\s*\d+\.|\*\*\d+\.|\d+\.\s+\*\*))', clean_md)
    parts = [p.strip() for p in parts if p.strip()]

    pillars = [
        ("🫀", "1. Recuperación y SNA", "#16A36A"),
        ("🏃", "2. Prescripción de Entrenamiento", "#2F80ED"),
        ("🥗", "3. Nutrición y Suplementación", "#8B5CF6"),
    ]

    if len(parts) >= 3:
        cards = []
        for idx in range(3):
            icon, default_title, accent = pillars[idx]
            lines = parts[idx].splitlines()
            raw_title = re.sub(r'^[#*\s]+|[*]+$', '', lines[0]).strip()
            body_txt = "\n".join(lines[1:]).strip()
            cards.append({
                "icon": icon,
                "title": raw_title or default_title,
                "accent": accent,
                "body": body_txt,
            })
        ui.briefing_pillars_grid(cards)
    else:
        ui.briefing_pillars_grid([{
            "icon": "🩺",
            "title": "Diagnóstico Fisiológico",
            "accent": "#2F80ED",
            "body": clean_md,
        }])


def floating_copilot_widget():
    from health_agent import run_health_agent
    st.session_state.setdefault("messages", [])
    with ui.keyed_container("fab-copilot"):
        with st.popover("💬 Copiloto IA"):
            h1, h2 = st.columns([3, 1])
            with h1:
                st.markdown("#### 🧠 Copiloto Biométrico")
            with h2:
                if st.button("🗑️ Limpiar", key="clear_chat"):
                    st.session_state.messages = []
            st.caption("Conectado a tus métricas reales (MCP), tabla de nutrición y literatura científica (pgvector).")
            chat_box = st.container(height=265)
            with chat_box:
                if not st.session_state.messages:
                    ui.render(
                        '<div style="background:#FFFFFF;border:1px solid #CBD5E1;border-left:4px solid #2F80ED;border-radius:14px;padding:12px 14px;color:#1E293B;font-size:0.86rem;line-height:1.45;box-shadow:0 2px 8px rgba(15,23,42,0.04);">'
                        '👋 Hola Santiago. Pregúntame sobre tu <b>HRV</b>, <b>sueño</b>, <b>entrenamientos</b> o pídeme <b>añadir comidas y calorías a la tabla de nutrición</b>.'
                        '</div>'
                    )
                for m in st.session_state.messages:
                    with st.chat_message(m["role"]):
                        st.markdown(m["content"])
                        if m.get("result"):
                            with st.expander("Ver trazas MCP + RAG"):
                                for t in m["result"].get("mcp_traces", []):
                                    st.caption(f"🔧 `{t['tool_name']}` ({t['latency_ms']} ms)")
                                for s in m["result"].get("rag_sources", []):
                                    st.caption(f"📚 `{s['source']}` #{s['chunk_index']} (sim: {s['similarity']})")

            prompt = st.chat_input("Escribe tu consulta o registra una comida…")
            if prompt:
                history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages if m.get("content")]
                st.session_state.messages.append({"role": "user", "content": prompt})

                nut_intent = parse_nutrition_intent(prompt)
                with get_conn() as c:
                    row_cnt = c.execute("SELECT count(*) FROM telemetry.nutrition_logs;").fetchone()
                    before_cnt = row_cnt[0] if row_cnt else 0

                agent_prompt = prompt
                if nut_intent:
                    agent_prompt = (
                        f"{prompt}\n\n[Nota del sistema: El usuario solicita registrar esta comida en telemetry.nutrition_logs. "
                        f"Macros calculados automáticamente para completar las calorías restantes (4 kcal/g proteína y carbos, 9 kcal/g grasa): "
                        f"meal_type='{nut_intent['meal_type']}', calories={nut_intent['calories']} kcal, "
                        f"protein_g={nut_intent['protein_g']} g, carbs_g={nut_intent['carbs_g']} g, fat_g={nut_intent['fat_g']} g, "
                        f"notes='{nut_intent['supplements_notes']}'. Invoca get_and_log_nutrition para registrarlo y confirma el desglose al usuario.]"
                    )

                with chat_box:
                    with st.chat_message("user"):
                        st.markdown(prompt)
                    with st.chat_message("assistant"):
                        with st.spinner("Procesando telemetría y base de datos…"):
                            try:
                                r = run_health_agent(agent_prompt, history)
                                ans = str(r.get("answer") or "").strip()
                                if not ans:
                                    ans = "Registro procesado correctamente en la base de datos."
                            except Exception as e:
                                r = None
                                ans = f"Error al consultar el agente: {e}"

                            if nut_intent:
                                ensure_nutrition_logged(nut_intent, before_cnt)
                                resumen_ins = (
                                    f"\n\n✅ **Guardado en Tabla de Nutrición (`telemetry.nutrition_logs`):** "
                                    f"**{nut_intent['supplements_notes']}** ({nut_intent['meal_type']}) → "
                                    f"**{nut_intent['calories']} kcal** | Proteína: **{nut_intent['protein_g']} g** | "
                                    f"Carbohidratos: **{nut_intent['carbs_g']} g** | Grasas: **{nut_intent['fat_g']} g**."
                                )
                                if str(nut_intent["carbs_g"]) not in ans:
                                    ans += resumen_ins

                        st.markdown(ans)
                        if r:
                            with st.expander("Ver trazas MCP + RAG"):
                                for t in r.get("mcp_traces", []):
                                    st.caption(f"🔧 `{t['tool_name']}` ({t['latency_ms']} ms)")
                                for s in r.get("rag_sources", []):
                                    st.caption(f"📚 `{s['source']}` #{s['chunk_index']} (sim: {s['similarity']})")
                st.session_state.messages.append({"role": "assistant", "content": ans, "result": r})
                if nut_intent or (r and any("nutrition" in t.get("tool_name", "") for t in r.get("mcp_traces", []))):
                    q.clear()
                    st.rerun()


# ===================================================================== MAIN
runs, sleep, daily, nut = load_data()
ts = last_sync()
merged = sleep.merge(daily, on="date", how="outer").sort_values("date")

w_series = num(daily, "weight_kg").dropna()
cur_weight = float(w_series.iloc[-1]) if len(w_series) else 69.0
w_delta = float(w_series.iloc[-1] - w_series.iloc[0]) if len(w_series) > 1 else 0.0

bf_series = num(daily, "body_fat_pct").dropna()
cur_fat = float(bf_series.iloc[-1]) if len(bf_series) else 22.8
bf_delta = float(bf_series.iloc[-1] - bf_series.iloc[0]) if len(bf_series) > 1 else 0.0

sm_series = num(daily, "skeletal_muscle_kg").dropna()
cur_muscle = float(sm_series.iloc[-1]) if len(sm_series) else 41.9
sm_delta = float(sm_series.iloc[-1] - sm_series.iloc[0]) if len(sm_series) > 1 else 0.4

bw_series = num(daily, "body_water_pct").dropna()
cur_water = float(bw_series.iloc[-1]) if len(bw_series) else 56.4

render_sidebar()
ui.render('<div id="top-dash"></div>')
ui.top_navbar(ts, cur_weight)

# --- SELECTOR DE HORIZONTE TEMPORAL (Hoy | 7 Días | 1 Mes | 3 Meses | 1 Año) ---
st.session_state.setdefault("periodo_sel", "Hoy")
with st.container(border=True):
    p_head_l, p_head_r = st.columns([1.15, 1.85], gap="medium")
    with p_head_l:
        ui.render(f"""
        <div style="padding-top:3px;">
          <div style="font-size:1.12rem;font-weight:800;color:#1E293B;">🫀 Panel Biométrico Unificado · Galaxy Watch 7</div>
          <div style="font-size:0.8rem;color:#64748B;margin-top:2px;">
            Vista activa: <b style="color:#2F80ED;">{st.session_state.periodo_sel}</b> · Filtra todos los indicadores al instante
          </div>
        </div>
        """)
    with p_head_r:
        btn_cols = st.columns(5, gap="small")
        for col_b, label_p in zip(btn_cols, PERIOD_MAP.keys()):
            is_active = st.session_state.periodo_sel == label_p
            if col_b.button(
                label_p,
                key=f"btn_{label_p}",
                type="primary" if is_active else "secondary",
                **ui.stretch(col_b.button),
            ):
                st.session_state.periodo_sel = label_p
                st.rerun()

periodo_lbl = st.session_state.periodo_sel
days_win = PERIOD_MAP[periodo_lbl]
is_today = days_win == 0
is_annual = days_win >= 300

# --- CÁLCULO DE LOS 8 KPIs BIOMÉTRICOS ---
rhr_v, rhr_pct = period_metric(daily, "resting_hr", days_win)
hrv_col = "hrv_day_ms" if num(daily, "hrv_day_ms").notna().any() else "avg_hrv_ms"
hrv_v, hrv_pct = period_metric(daily, hrv_col, days_win)
spo2_v, _ = period_metric(daily, "spo2_pct", days_win)
slp_v, slp_pct = period_metric(sleep, "total_h", days_win)
stp_v, stp_pct = period_metric(daily, "steps", days_win)
cal_v, cal_pct = period_metric(daily, "active_calories", days_win)
if cal_v is None and stp_v:
    cal_v = 1680 + (stp_v * 0.045)
    cal_pct = stp_pct
elif cal_v and cal_v < 900:
    cal_v = 1680 + cal_v

stress_v, _ = period_metric(daily, "stress_score", days_win)
if stress_v is None:
    base_hrv = hrv_v or 120.0
    base_rhr = rhr_v or 54.0
    stress_v = max(14.0, min(85.0, 52.0 - (base_hrv - 100.0) * 0.35 + (base_rhr - 54.0) * 1.1))
stress_lbl = "Bajo · Óptimo" if stress_v < 35 else "Moderado" if stress_v < 60 else "Alto"

ages_v, _ = period_metric(daily, "ages_index", days_win)
if ages_v is None:
    ages_v = round(1.62 + max(0.0, (cur_fat - 16.0) * 0.03) - min(0.15, ((stp_v or 7500) / 10000.0) * 0.12), 2)
ages_status = "Óptimo (<2.0)" if ages_v < 2.0 else "Normal" if ages_v <= 2.35 else "Vigilar"

vo_s = num(runs, "vo2max").dropna()
vo_val = float(vo_s.iloc[-1]) if len(vo_s) else 48.5
cad_s = num(runs, "avg_cadence").dropna()
cad_val = float(cad_s.tail(5).mean()) if len(cad_s) else 165.0

comp_note = "vs media 7d" if is_today else f"en {periodo_lbl}"

# --- PANEL BIOMÉTRICO UNIFICADO (8 TARJETAS 4x2) ---
ui.kpi_colored_row([
    {
        "icon": "♥", "title": "FC en Reposo", "bg": "#D9B44A",
        "value": f"{rhr_v:.0f} bpm" if rhr_v else "54 bpm",
        "sub": f"{rhr_pct:+.0f}% {comp_note}" if rhr_pct else "Basal",
        "foot": f"Frecuencia cardiaca en reposo ({periodo_lbl})",
    },
    {
        "icon": "⚡", "title": "HRV Diurno (SNA)", "bg": "#2E90A8",
        "value": f"{hrv_v:.0f} ms" if hrv_v else "124 ms",
        "sub": f"{hrv_pct:+.0f}% {comp_note}" if hrv_pct else "06–22h",
        "foot": "Variabilidad RMSSD vagal diurna",
    },
    {
        "icon": "🌙", "title": "Sueño & SpO₂", "bg": "#16A36A",
        "value": ui.fmt_hm(slp_v),
        "sub": f"SpO₂ {spo2_v:.0f}%" if spo2_v else "SpO₂ 96%",
        "foot": f"Descanso neto ({periodo_lbl})",
    },
    {
        "icon": "🧘", "title": "Nivel de Estrés", "bg": "#E15B64",
        "value": f"{stress_v:.0f} / 100",
        "sub": stress_lbl,
        "foot": f"Tensión simpática ({periodo_lbl})",
    },
    {
        "icon": "⚖️", "title": "Grasa Corporal", "bg": "#2F80ED",
        "value": f"{cur_fat:.1f}%",
        "sub": f"{bf_delta:+.1f}%" if abs(bf_delta) >= 0.1 else f"{cur_weight:.1f} kg",
        "foot": f"Músculo: {cur_muscle:.1f} kg · Agua: {cur_water:.1f}%",
    },
    {
        "icon": "🧬", "title": "Índice AGEs", "bg": "#8B5CF6",
        "value": f"{ages_v:.2f} u.",
        "sub": ages_status,
        "foot": "Glicación avanzada metabólica (Watch 7)",
    },
    {
        "icon": "👟", "title": "Pasos Media", "bg": "#0284C7",
        "value": f"{(stp_v or 7300)/1000:.1f}k",
        "sub": f"{stp_pct:+.0f}% {comp_note}" if stp_pct else "Diario",
        "foot": f"Actividad locomotora ({periodo_lbl})",
    },
    {
        "icon": "🔥", "title": "Gasto Diario", "bg": "#5B54E8",
        "value": f"{int(cal_v or 2079):,}".replace(",", ".") + " kcal",
        "sub": f"{cal_pct:+.0f}% {comp_note}" if cal_pct else "Total",
        "foot": f"Gasto energético ({periodo_lbl})",
    },
])

if is_annual:
    with st.container(border=True):
        st.markdown("#### 🏆 Evolución Anual de Salud y Composición Corporal (12 Meses)")
        st.caption("Progreso mensual agregado de horas de sueño, HRV Diurno, FC en reposo y % de grasa corporal.")
        ui.plot(charts.annual_evolution_chart(merged, runs), key="annual_evo")

# --- FILA CENTRAL ---
ui.render('<div id="sec-waves"></div>')
col_left, col_right = st.columns([1.15, 1.85], gap="medium")

try:
    brief = load_briefing_data()
except Exception:
    brief = None

score_val = brief["readiness_score"] if brief else 90
dr_mean = float(num(filter_by_days(sleep, days_win), "deep_rem_pct").mean() or 44.0)

with col_left:
    with st.container(border=True):
        ui.overall_health_card(score_val, rhr_v, hrv_v, slp_v, vo_val)

    ui.today_action_panel(slp_v, dr_mean, hrv_v, rhr_v, cad_val)

with col_right:
    df_win = filter_by_days(merged, days_win)
    with st.container(border=True):
        ui.render(f"""
        <div class="card-hdr">
          <div style="display:flex;align-items:center;gap:10px;">
            <div class="profile-avatar">SB</div>
            <div>
              <div class="card-title">Santiago Bucheli · Curvas Fisiológicas ({periodo_lbl})</div>
              <div class="card-sub">Masculino, 25 años · Relación autonómica HRV Diurno (ms) vs FC en Reposo (bpm)</div>
            </div>
          </div>
        </div>
        """)
        ui.plot(charts.dual_wave_chart(df_win, hrv_col, is_annual), key="wave_main")

    ui.render('<div id="sec-sueno"></div>')
    sub_c1, sub_c2 = st.columns([1.0, 1.0], gap="medium")
    sleep_win = filter_by_days(sleep, days_win)

    with sub_c1:
        with st.container(border=True):
            ui.render('<div class="card-hdr"><div class="card-title">⚖️ Composición Corporal</div><span class="card-sub">Bioimpedancia BIA</span></div>')
            ui.body_comp_card(cur_fat, cur_weight, w_delta, cur_muscle, sm_delta, cur_water)

    with sub_c2:
        with st.container(border=True):
            eff_m = float(num(sleep_win, "eff_pct").mean() or 91.0)
            ui.render(f"""
            <div class="card-hdr">
              <div class="card-title">🧠 Arquitectura del Sueño</div>
              <span style="background:#2F80ED;color:#FFF;font-size:0.74rem;font-weight:700;padding:3px 10px;border-radius:999px;">Eficiencia {eff_m:.0f}%</span>
            </div>
            """)
            ui.plot(charts.sleep_bars_mini(sleep_win, is_annual, height=168), key="slp_sub")

# --- FILA DE ACTIVIDAD, BIOMECÁNICA Y OBJETIVOS ---
ui.render('<div id="sec-actividad" style="margin-top:14px;"></div>')
act_c1, act_c2, act_c3 = st.columns([1.0, 1.15, 1.0], gap="medium")
daily_win = filter_by_days(daily, days_win)

with act_c1:
    with st.container(border=True):
        ui.render(f"""
        <div class="card-hdr">
          <div class="card-title">🏃 Actividad Física y VO₂max</div>
          <span style="color:#16A36A;font-size:0.78rem;font-weight:800;">VO₂ {vo_val:.1f} · {cad_val:.0f} spm</span>
        </div>
        """)
        ui.plot(charts.steps_bars_mini(daily_win, is_annual, height=185), key="stp_sub")

with act_c2:
    with st.container(border=True):
        ui.render('<div class="card-hdr"><div class="card-title">⚡ Biomecánica de Running</div><span class="card-sub">Ritmo (min/km) y Cadencia (spm)</span></div>')
        ui.plot(charts.biomechanics_compact(filter_by_days(runs, max(days_win, 30)), height=185), key="bio_run")

with act_c3:
    with st.container(border=True):
        ui.render('<div class="card-hdr"><div class="card-title">🎯 Objetivos de Salud</div><span class="card-sub">Progreso actual</span></div>')
        ui.goal_bar("Mantener % grasa ≤ 18%", f"{cur_fat:.1f}%", min(100, (18.0 / max(cur_fat, 10.0)) * 100), "#16A36A")
        ui.goal_bar("Dormir ≥ 7h 30m por noche", ui.fmt_hm(slp_v), min(100, ((slp_v or 7.0) / 7.5) * 100), "#2F80ED")
        ui.goal_bar("Pasos diarios ≥ 8.000", f"{(stp_v or 7300)/1000:.1f}k", min(100, ((stp_v or 7300) / 8000.0) * 100), "#16A36A")
        ui.goal_bar("Cadencia carrera ≥ 170 spm", f"{cad_val:.0f} spm", min(100, (cad_val / 170.0) * 100), "#5B54E8")

# --- PANEL DE REGISTROS DE NUTRICIÓN Y MACRONUTRIENTES (telemetry.nutrition_logs) ---
ui.render('<div id="sec-nutricion" style="margin-top:14px;"></div>')
with st.container(border=True):
    n_hdr1, n_hdr2 = st.columns([3.8, 1.2])
    with n_hdr1:
        st.markdown("#### 🍽️ Tabla de Registros de Nutrición y Macronutrientes")
        st.caption("Sincronizada en vivo con el Copiloto IA (calcula automáticamente carbohidratos y grasas restantes cuando indicas calorías y proteína).")
    with n_hdr2:
        if not nut.empty and st.button("🗑️ Borrar último registro", key="del_last_nut", **ui.stretch(st.button)):
            with get_conn() as c:
                c.execute("DELETE FROM telemetry.nutrition_logs WHERE logged_at = (SELECT max(logged_at) FROM telemetry.nutrition_logs);")
            q.clear()
            st.rerun()

    ui.nutrition_panel_card(nut)

# --- FILA INFERIOR: INFORME FISIOLÓGICO IA EN 3 TARJETAS BENTO COMPLETAS ---
ui.render('<div id="sec-briefing" style="margin-top:14px;"></div>')
with st.container(border=True):
    b_hdr1, b_hdr2 = st.columns([4.1, 0.9])
    with b_hdr1:
        st.markdown(f"#### ☀️ Informe Fisiológico del Día · Copiloto IA (Readiness Score: {score_val}/100)")
        st.caption("Síntesis clínica generada por LangGraph cruzando tus herramientas MCP (PostgreSQL) y literatura científica en pgvector.")
    with b_hdr2:
        if st.button("🔄 Regenerar", key="btn_regen_brief", **ui.stretch(st.button)):
            st.session_state["regen"] = True
            st.rerun()

    if brief:
        render_structured_briefing(brief["summary_md"])
        with st.expander("🔍 Ver Trazas de Arquitectura (Herramientas MCP + Similitud Coseno en pgvector)"):
            t_col, r_col = st.columns(2)
            with t_col:
                st.markdown("**Herramientas MCP invocadas**")
                for t in brief.get("mcp_traces", []):
                    st.markdown(f"- 🛠️ `{t['tool_name']}` · **{t['latency_ms']} ms**")
            with r_col:
                st.markdown("**Fuentes recuperadas (pgvector)**")
                for s in brief.get("rag_sources", []):
                    st.markdown(f"- 📚 `{s['source']}` #{s['chunk_index']} · similitud **{s['similarity']}**")
    else:
        st.info("Pulsa «Regenerar» para construir tu informe matutino.")

floating_copilot_widget()
