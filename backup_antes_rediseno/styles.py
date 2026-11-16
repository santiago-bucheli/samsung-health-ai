"""Paleta centralizada y CSS del dashboard. Cambia aquí colores/tipografías para personalizar la estética."""
import streamlit as st

PALETTE = {
    "bg": "#0b1020", "panel": "#111a33", "border": "#1e3a5f", "text": "#e2e8f0", "accent": "#7dd3fc",
    "vo2": "#22d3ee", "pace": "#f59e0b", "cadence": "#a3e635", "ref": "#ef4444",
    "deep": "#3b82f6", "rem": "#a855f7", "light": "#38bdf8", "awake": "#f97316",
    "rhr": "#f43f5e", "hrv": "#facc15",
    "zones": ["#94a3b8", "#22c55e", "#eab308", "#f97316", "#ef4444"],
    "good": "#22c55e", "warn": "#eab308", "bad": "#ef4444",
}
FONT_MONO = "'Courier New', monospace"
PLOTLY_TEMPLATE = "plotly_dark"


def readiness_color(score: int | None) -> str:
    if score is None:
        return PALETTE["border"]
    return PALETTE["good"] if score >= 70 else PALETTE["warn"] if score >= 50 else PALETTE["bad"]


def css() -> str:
    p = PALETTE
    return f"""<style>
.stApp {{background:{p['bg']};}}
h1,h2,h3 {{color:{p['accent']}; font-family:{FONT_MONO};}}
[data-testid="stMetric"] {{background:{p['panel']}; border:1px solid {p['border']}; border-radius:10px; padding:12px;}}
[data-testid="stMetricValue"] {{color:{p['text']}; font-size:1.5rem;}}
[data-testid="stSidebar"] {{background:{p['panel']};}}
.briefing-card {{background:linear-gradient(135deg,{p['panel']},#16264a); border:1px solid {p['border']};
  border-radius:14px; padding:18px 22px; margin-bottom:18px;}}
.readiness {{font-family:{FONT_MONO}; font-size:3rem; font-weight:700; line-height:1;}}
.muted {{color:#94a3b8; font-size:.8rem;}}
</style>"""


def inject() -> None:
    st.markdown(css(), unsafe_allow_html=True)
