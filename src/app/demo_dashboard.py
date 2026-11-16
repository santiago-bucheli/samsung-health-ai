"""Demo del nuevo diseño con DATOS SINTÉTICOS (no son tus datos).

    streamlit run demo_dashboard.py

Sirve de plantilla: cada bloque marcado con "# TU DATO" es lo que tienes que sustituir por tus
consultas a PostgreSQL / tu agente LangGraph. Los componentes visuales no cambian.
"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import streamlit as st

import charts
import ui_kit as ui

ui.setup_page()

# ------------------------------------------------------------------ datos sintéticos
rng = np.random.default_rng(7)
days = pd.date_range(end=pd.Timestamp.today().normalize(), periods=120)
total = rng.normal(430, 38, len(days))
sleep = pd.DataFrame({
    "date": days,
    "deep": total * rng.normal(0.20, 0.03, len(days)),
    "rem": total * rng.normal(0.22, 0.03, len(days)),
    "awake": rng.normal(28, 9, len(days)).clip(5),
})
sleep["light"] = total - sleep.deep - sleep.rem
trend = 6 * np.sin(np.arange(len(days)) / 9)
sleep["hrv_day_ms"] = (88 + trend + rng.normal(0, 7, len(days))).round(1)
sleep["hrv_night_ms"] = (104 + trend + rng.normal(0, 8, len(days))).round(1)
sleep["resting_hr"] = (52 - trend / 4 + rng.normal(0, 1.2, len(days))).round(0)
sleep.loc[rng.random(len(days)) < 0.3, "hrv_day_ms"] = np.nan          # días sin medición diurna

run_days = days[::9]
runs = pd.DataFrame({
    "date": run_days,
    "vo2max": [np.nan if i % 3 else 44.5 + i * 0.15 for i in range(len(run_days))],   # el reloj no siempre lo da
    "pace": rng.normal(5.55, 0.18, len(run_days)),
    "avg_cadence": rng.normal(164, 4, len(run_days)).round(0),
})
for z, share in enumerate((0.15, 0.45, 0.25, 0.12, 0.03), start=1):
    runs[f"z{z}"] = share * rng.normal(2700, 300, len(run_days))                    # segundos

corr = pd.DataFrame({                                                              # n = 3 a propósito
    "deep_min": [88, 95, 101], "avg_cadence": [164, 159, 169],
    "run_date": [str(x.date()) for x in run_days[-3:]], "run_avg_hr": [148, 152, 156], "vo2max": [np.nan] * 3,
})
last_sync = datetime.now() - timedelta(minutes=15)                                 # TU DATO

# ------------------------------------------------------------------ barra lateral
with st.sidebar:
    st.markdown("#### Estado")
    ui.render(ui.sync_pill(last_sync))
    with st.expander("Conectar el móvil"):
        st.caption("Dirección para la exportación de Samsung Health")
        st.code("http://192.168.1.39:8001/api/v1/ingest/samsung-export", language=None)
        st.caption("También puedes soltar archivos en data/auto_ingest/")
    with st.expander("Importar historial"):
        st.file_uploader("CSV, JSON o ZIP de Samsung Health", type=["csv", "json", "zip"],
                         label_visibility="collapsed")

# ------------------------------------------------------------------ cabecera y decisión del día
ui.header("Biometric Copilot", "Galaxy Watch 7", last_sync)

ui.hero(
    score=74,
    headline="Hoy puedes entrenar con calidad moderada",
    summary="Dormiste **6,5 h**, casi una hora menos que tu media semanal, pero el **51 %** fue sueño "
            "profundo y REM. No hay carga de carrera en los últimos 7 días.",
    contributors=[("Sueño", 78), ("HRV", 82), ("FC en reposo", 90), ("Carga reciente", 58)],   # TU DATO
)

h7 = sleep.tail(7)
prev = sleep.iloc[-14:-7]
ui.kpi_strip([
    {"label": "Sueño medio, 7 d", "value": (h7[["deep", "rem", "light"]].sum(axis=1) / 60).mean(), "unit": "h",
     "delta": (h7[["deep", "rem", "light"]].sum(axis=1).mean() - prev[["deep", "rem", "light"]].sum(axis=1).mean()) / 60,
     "delta_unit": "h", "delta_label": "vs semana anterior", "good_when": "up",
     "spark": (sleep.tail(14)[["deep", "rem", "light"]].sum(axis=1) / 60).tolist()},
    {"label": "HRV diurno", "value": h7.hrv_day_ms.mean(), "unit": "ms", "nd": 0,
     "delta": h7.hrv_day_ms.mean() - prev.hrv_day_ms.mean(), "delta_label": "vs semana anterior",
     "good_when": "up", "spark": sleep.tail(14).hrv_day_ms.tolist()},
    {"label": "FC en reposo", "value": h7.resting_hr.mean(), "unit": "lpm", "nd": 0,
     "delta": h7.resting_hr.mean() - prev.resting_hr.mean(), "delta_label": "vs semana anterior",
     "good_when": "down", "spark": sleep.tail(14).resting_hr.tolist(), "spark_color": "#F0647D"},
    {"label": "Cadencia media", "value": runs.avg_cadence.mean(), "unit": "spm", "nd": 0,
     "delta": runs.avg_cadence.mean() - 170, "delta_label": "vs objetivo 170", "good_when": "up"},
    {"label": "VO2max", "value": None, "unit": "ml/kg/min",
     "hint": "El reloj no lo estimó en tus últimas carreras"},
])

# ------------------------------------------------------------------ briefing
ui.section("Briefing del día", "Generado por el copiloto a las 19:29. Las fuentes del RAG van al pie de cada bloque.")
ui.briefing([
    {"title": "Recuperación", "source": "fisiologia_deportiva_y_suplementacion.md",
     "bullets": ["Dormiste **6,5 h** frente a una media de 7,3 h.",
                 "Profundo **102 min** y REM **112 min**: la calidad compensa parte del déficit de horas."]},
    {"title": "Entrenamiento", "source": "fisiologia_deportiva_y_suplementacion.md",
     "bullets": ["Sesión sugerida: **45 min en Z2** con 4 bloques de 3 min en Z3/Z4.",
                 "Z2: 130 a 148 lpm, ritmo de 5:15 a 5:45 min/km."]},
    {"title": "Nutrición", "source": "fisiologia_deportiva_y_suplementacion.md",
     "bullets": ["Sin comidas registradas hoy.",
                 "Tras entrenar: 1,0 a 1,2 g/kg/h de hidratos y 0,25 a 0,4 g/kg de proteína."]},
])
with st.expander("Trazas del briefing (MCP + RAG)"):
    st.caption("Aquí va el detalle técnico: consultas SQL, documentos recuperados y puntuación de similitud.")

# ------------------------------------------------------------------ detalle
tab_rec, tab_run, tab_corr, tab_nut = st.tabs(["Recuperación", "Running", "Correlaciones", "Nutrición"])

with tab_rec:
    ui.section("Sueño, HRV y frecuencia cardiaca en reposo",
               "Arriba, horas por fase. Abajo, medias móviles de 7 días.")
    ui.plot(charts.sleep_architecture_chart(ui.range_filter(sleep, key="rng_sleep")), key="sleep")

with tab_run:
    left, right = st.columns([3, 2], gap="large")
    with left:
        ui.section("Capacidad aeróbica y biomecánica")
        ui.plot(charts.biomechanics_chart(runs), key="bio")
    with right:
        ui.section("Tiempo por zona de FC")
        ui.plot(charts.hr_zones_donut(runs), key="zones")

with tab_corr:
    ui.section("Sueño y rendimiento", "Relación entre el sueño profundo de la noche previa y la cadencia.")
    ui.plot(charts.correlation_scatter(corr), key="corr")

with tab_nut:
    ui.section("Nutrición y suplementación")
    ui.empty_state("Sin registros de nutrición",
                   "Importa food_intake desde Samsung Health o registra tu primera comida para ver calorías y proteína por día.")

st.caption("Orientación para el entrenamiento. No sustituye el consejo de un profesional sanitario.")
