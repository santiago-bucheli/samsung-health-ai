"""UI Kit Soft-Light Bento con tabla de Nutrición, contraste en Copiloto IA y tarjetas unificadas."""
from __future__ import annotations

import inspect
import math
import re
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st

BG_MAIN = "#EEF2F8"
CARD_BG = "#FFFFFF"
LINE = "#E2E8F0"
TEXT = "#1E293B"
MUTED = "#64748B"

GOLD = "#D9B44A"
TEAL = "#2E90A8"
EMERALD = "#16A36A"
CORAL = "#E15B64"
ROYAL = "#2F80ED"
VIOLET = "#8B5CF6"
SKY = "#0284C7"
INDIGO = "#5B54E8"

_FONTS = (
    "@import url('https://fonts.googleapis.com/css2?"
    "family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');"
)

_CSS = f"""
:root {{
  --bg: {BG_MAIN};
  --card: {CARD_BG};
  --line: {LINE};
  --text: {TEXT};
  --muted: {MUTED};
  --emerald: {EMERALD};
  --royal: {ROYAL};
}}

.stApp {{
  background: linear-gradient(135deg, #E6ECF5 0%, #F3F6FB 50%, #E8EEF7 100%) !important;
  color: var(--text) !important;
  font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif !important;
}}

.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp p, .stApp label {{
  color: var(--text);
}}

[data-testid="stSidebar"] {{
  background: rgba(255, 255, 255, 0.96) !important;
  border-right: 1px solid var(--line) !important;
}}
[data-testid="stSidebar"] * {{
  color: var(--text) !important;
}}

[data-testid="stToolbar"], [data-testid="stDeployButton"], #MainMenu, footer {{
  display: none !important;
}}
[data-testid="stHeader"] {{
  background: transparent !important;
}}

.block-container {{
  max-width: 1440px !important;
  padding-top: 1.0rem !important;
  padding-bottom: 5.5rem !important;
}}

/* Micro-animación de Zoom en GPU (60fps sin reflow) */
.bento-card,
.kpi-colored,
.action-today-card,
.brief-pillar,
.nut-macro-card,
.nav-shell,
[data-testid="stVerticalBlockBorderWrapper"] {{
  transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1),
              box-shadow 0.16s cubic-bezier(0.22, 1, 0.36, 1) !important;
  will-change: transform;
  backface-visibility: hidden;
  transform: translateZ(0);
}}

.bento-card:hover,
.kpi-colored:hover,
.action-today-card:hover,
.brief-pillar:hover,
.nut-macro-card:hover,
[data-testid="stVerticalBlockBorderWrapper"]:hover {{
  transform: translate3d(0, -3px, 0) scale(1.012) !important;
  box-shadow: 0 16px 34px rgba(15, 23, 42, 0.09) !important;
  z-index: 2;
}}

[data-testid="stVerticalBlockBorderWrapper"] {{
  background: #FFFFFF !important;
  border: 1px solid rgba(226, 232, 240, 0.95) !important;
  border-radius: 22px !important;
  padding: 18px 20px !important;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04) !important;
}}

/* Barra superior */
.nav-shell {{
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(10px);
  border: 1px solid #E2E8F0;
  border-radius: 24px;
  padding: 12px 20px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  margin-bottom: 14px;
  box-shadow: 0 6px 20px rgba(15, 23, 42, 0.03);
}}
.brand-box {{ display: flex; align-items: center; gap: 10px; }}
.brand-logo {{
  width: 38px; height: 38px; border-radius: 50%; background: {ROYAL}; color: #FFFFFF;
  display: flex; align-items: center; justify-content: center; font-size: 1.25rem; font-weight: 800;
  box-shadow: 0 4px 12px rgba(47, 128, 237, 0.35);
}}
.brand-name {{ font-size: 1.3rem; font-weight: 800; color: {TEXT}; letter-spacing: -0.02em; }}
.nav-pills {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
.nav-pill {{
  padding: 8px 16px; border-radius: 999px; background: #FFFFFF; color: {TEXT} !important;
  text-decoration: none !important; font-size: 0.84rem; font-weight: 600; border: 1px solid #CBD5E1;
}}
.nav-pill:hover {{ background: #F1F5F9; }}
.nav-pill.active {{ background: #181B22; color: #FFFFFF !important; border-color: #181B22; }}
.profile-pill {{
  display: flex; align-items: center; gap: 10px; background: #FFFFFF;
  padding: 6px 14px 6px 8px; border-radius: 999px; border: 1px solid #CBD5E1;
}}
.profile-avatar {{
  width: 32px; height: 32px; border-radius: 50%;
  background: linear-gradient(135deg, {ROYAL}, {EMERALD}); color: #FFFFFF;
  display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 0.8rem;
}}

/* Botones estándar y de horizonte temporal */
div[data-testid="stHorizontalBlock"] button[kind="secondary"] {{
  background: #FFFFFF !important;
  color: #1E293B !important;
  border: 1px solid #CBD5E1 !important;
  border-radius: 14px !important;
  font-weight: 700 !important;
  padding: 8px 12px !important;
  white-space: nowrap !important;
}}
div[data-testid="stHorizontalBlock"] button[kind="secondary"] * {{
  color: #1E293B !important;
  font-weight: 700 !important;
  font-size: 0.84rem !important;
}}
div[data-testid="stHorizontalBlock"] button[kind="secondary"]:hover {{
  background: #F1F5F9 !important;
  border-color: #94A3B8 !important;
}}
div[data-testid="stHorizontalBlock"] button[kind="primary"] {{
  background: linear-gradient(135deg, #2F80ED 0%, #1D4ED8 100%) !important;
  color: #FFFFFF !important;
  border: 1px solid #1D4ED8 !important;
  border-radius: 14px !important;
  font-weight: 800 !important;
  padding: 8px 12px !important;
  white-space: nowrap !important;
  box-shadow: 0 6px 16px rgba(47, 128, 237, 0.35) !important;
}}
div[data-testid="stHorizontalBlock"] button[kind="primary"] * {{
  color: #FFFFFF !important;
  font-weight: 800 !important;
  font-size: 0.84rem !important;
}}

/* Panel Biométrico Unificado: 8 KPIs en cuadrícula 4x2 */
.kpi-row-grid {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin: 10px 0 18px;
}}
.kpi-colored {{
  border-radius: 20px;
  padding: 16px 18px 14px;
  color: #FFFFFF;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
  min-height: 116px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}}
.kpi-top {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; }}
.kpi-top-left {{ display: flex; align-items: center; gap: 10px; }}
.kpi-badge-icon {{
  width: 34px; height: 34px; border-radius: 50%; background: rgba(255, 255, 255, 0.94);
  display: flex; align-items: center; justify-content: center; font-size: 0.98rem; flex-shrink: 0;
}}
.kpi-title {{ font-size: 0.9rem; font-weight: 700; color: #FFFFFF; line-height: 1.2; }}
.kpi-pill {{
  font-size: 0.73rem; font-weight: 700; color: #FFFFFF;
  background: rgba(0, 0, 0, 0.18); padding: 3px 9px; border-radius: 999px; white-space: nowrap;
}}
.kpi-big {{ font-size: 1.62rem; font-weight: 800; color: #FFFFFF; font-variant-numeric: tabular-nums; line-height: 1.15; }}
.kpi-foot {{ font-size: 0.74rem; color: rgba(255, 255, 255, 0.88); margin-top: 2px; }}

/* Animación de latido cardiaco sincronizada con BPM */
@keyframes heartBeatReal {{
  0%   {{ transform: scale(1); }}
  14%  {{ transform: scale(1.085); }}
  28%  {{ transform: scale(1.015); }}
  42%  {{ transform: scale(1.055); }}
  70%  {{ transform: scale(1); }}
  100% {{ transform: scale(1); }}
}}
@keyframes auraPulse {{
  0%   {{ opacity: 0.25; r: 74px; }}
  18%  {{ opacity: 0.55; r: 88px; }}
  100% {{ opacity: 0.25; r: 74px; }}
}}
.heart-beat-group {{
  transform-origin: 170px 115px;
  animation-name: heartBeatReal;
  animation-iteration-count: infinite;
  animation-timing-function: ease-in-out;
}}
.heart-aura {{
  animation-name: auraPulse;
  animation-iteration-count: infinite;
  animation-timing-function: ease-out;
}}

/* Panel Prescripción Diaria */
.action-today-card {{
  background: linear-gradient(135deg, #FFFFFF 0%, #F4F9FF 100%);
  border: 1.5px solid #BFDBFE;
  border-radius: 20px;
  padding: 16px 18px;
  margin-top: 12px;
  box-shadow: 0 8px 24px rgba(47, 128, 237, 0.07);
}}
.action-hdr {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }}
.action-title {{ font-size: 0.94rem; font-weight: 800; color: #1E3A8A; }}
.action-badge {{ font-size: 0.72rem; font-weight: 700; background: #DBEAFE; color: #1D4ED8; padding: 3px 9px; border-radius: 999px; }}
.action-item {{
  display: flex; align-items: flex-start; gap: 9px; padding: 7px 0;
  border-top: 1px dashed #E2E8F0; font-size: 0.83rem; color: #334155; line-height: 1.42;
}}
.action-item:first-of-type {{ border-top: none; padding-top: 2px; }}
.action-dot {{
  width: 22px; height: 22px; border-radius: 7px; display: inline-flex;
  align-items: center; justify-content: center; font-size: 0.78rem; flex-shrink: 0; margin-top: 1px;
}}

/* Cuadrícula unificada de 3 tarjetas para el Informe Fisiológico del Día */
.brief-grid {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  margin-top: 10px;
  margin-bottom: 12px;
  align-items: stretch;
}}
.brief-pillar {{
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
  border-radius: 18px;
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.03);
}}
.brief-pillar-hdr {{
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 0.96rem;
  font-weight: 800;
  color: #0F172A;
  padding-bottom: 10px;
  margin-bottom: 12px;
  border-bottom: 1.5px solid #E2E8F0;
}}
.brief-pillar-body {{
  font-size: 0.84rem;
  color: #334155;
  line-height: 1.58;
}}
.brief-pillar-body p {{
  margin: 0 0 9px 0;
  color: #334155;
}}
.brief-pillar-body ul {{
  padding-left: 1.15rem;
  margin: 6px 0 0 0;
}}
.brief-pillar-body li {{
  margin-bottom: 6px;
  color: #334155;
}}
.brief-pillar-body b {{
  color: #0F172A;
  font-weight: 700;
}}

/* Panel y Tabla de Registros de Nutrición */
.nut-summary-grid {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 8px 0 14px;
}}
.nut-macro-card {{
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
  border-radius: 16px;
  padding: 12px 16px;
}}
.nut-macro-lbl {{
  font-size: 0.76rem;
  font-weight: 700;
  color: {MUTED};
  text-transform: uppercase;
  letter-spacing: 0.03em;
}}
.nut-macro-val {{
  font-size: 1.38rem;
  font-weight: 800;
  color: {TEXT};
  margin-top: 2px;
  font-variant-numeric: tabular-nums;
}}
.nut-macro-sub {{
  font-size: 0.74rem;
  font-weight: 600;
  color: {MUTED};
  margin-top: 2px;
}}
.nut-table-wrap {{
  overflow-x: auto;
  border: 1px solid #E2E8F0;
  border-radius: 16px;
  background: #FFFFFF;
}}
.nut-table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 0.84rem;
  text-align: left;
}}
.nut-table thead tr {{
  background: #F8FAFC;
  border-bottom: 1.5px solid #E2E8F0;
}}
.nut-table th {{
  padding: 11px 14px;
  font-size: 0.76rem;
  font-weight: 800;
  color: #475569;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}}
.nut-table td {{
  padding: 11px 14px;
  border-bottom: 1px solid #F1F5F9;
  color: #1E293B;
  font-variant-numeric: tabular-nums;
}}
.nut-table tbody tr:hover {{
  background: #F8FAFC;
}}
.meal-badge {{
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.73rem;
  font-weight: 700;
}}

.card-hdr {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }}
.card-title {{ font-size: 1.02rem; font-weight: 800; color: {TEXT}; margin: 0; }}
.card-sub {{ font-size: 0.78rem; color: {MUTED}; font-weight: 500; }}

.goal-row {{ margin-bottom: 12px; }}
.goal-top {{ display: flex; justify-content: space-between; font-size: 0.83rem; margin-bottom: 5px; font-weight: 600; }}
.goal-track {{ height: 8px; background: #EEF2F7; border-radius: 999px; overflow: hidden; }}
.goal-fill {{ height: 100%; border-radius: 999px; }}

/* FIX CONTRASTE BOTÓN FLOTANTE Y POPOVER DE COPILOTO IA */
.st-key-fab-copilot {{
  position: fixed !important;
  bottom: 24px !important;
  right: 28px !important;
  z-index: 99999 !important;
  width: auto !important;
}}
.st-key-fab-copilot button,
.st-key-fab-copilot [data-testid="stPopoverButton"] {{
  background: linear-gradient(135deg, #181B22 0%, #2F80ED 100%) !important;
  color: #FFFFFF !important;
  border: 1px solid rgba(255, 255, 255, 0.2) !important;
  border-radius: 999px !important;
  padding: 12px 22px !important;
  font-weight: 700 !important;
  font-size: 0.92rem !important;
  box-shadow: 0 12px 28px rgba(47, 128, 237, 0.38) !important;
  transition: transform 0.16s ease !important;
}}
.st-key-fab-copilot button *,
.st-key-fab-copilot [data-testid="stPopoverButton"] * {{
  color: #FFFFFF !important;
  fill: #FFFFFF !important;
}}
.st-key-fab-copilot button:hover,
.st-key-fab-copilot [data-testid="stPopoverButton"]:hover {{
  transform: translate3d(0, -2px, 0) scale(1.03) !important;
}}

/* Ventana emergente del chat en fondo blanco y letra oscura */
[data-testid="stPopoverBody"],
[data-baseweb="popover"] > div {{
  background-color: #FFFFFF !important;
  color: #1E293B !important;
  border: 1px solid #CBD5E1 !important;
  border-radius: 20px !important;
  box-shadow: 0 20px 45px rgba(15, 23, 42, 0.18) !important;
  max-height: 76vh !important;
}}
[data-testid="stPopoverBody"] h1,
[data-testid="stPopoverBody"] h2,
[data-testid="stPopoverBody"] h3,
[data-testid="stPopoverBody"] h4,
[data-testid="stPopoverBody"] p,
[data-testid="stPopoverBody"] li,
[data-testid="stPopoverBody"] span,
[data-testid="stPopoverBody"] label,
[data-testid="stPopoverBody"] div {{
  color: #1E293B !important;
}}
[data-testid="stPopoverBody"] [data-testid="stAlert"],
[data-testid="stPopoverBody"] [data-baseweb="notification"] {{
  background-color: #EFF6FF !important;
  border: 1px solid #BFDBFE !important;
  border-radius: 14px !important;
}}
[data-testid="stPopoverBody"] [data-testid="stAlert"] * {{
  color: #1E3A8A !important;
}}
[data-testid="stPopoverBody"] [data-testid="stChatMessage"] {{
  background-color: #F8FAFC !important;
  border: 1px solid #E2E8F0 !important;
  border-radius: 14px !important;
  padding: 10px 14px !important;
  margin-bottom: 8px !important;
}}
[data-testid="stPopoverBody"] [data-testid="stChatInput"],
[data-testid="stPopoverBody"] [data-testid="stChatInput"] > div,
[data-testid="stPopoverBody"] [data-baseweb="textarea"],
[data-testid="stPopoverBody"] textarea,
[data-testid="stPopoverBody"] input {{
  background-color: #F1F5F9 !important;
  color: #0F172A !important;
  border-color: #CBD5E1 !important;
  border-radius: 14px !important;
}}
[data-testid="stPopoverBody"] textarea::placeholder {{
  color: #64748B !important;
  opacity: 1 !important;
}}
[data-testid="stPopoverBody"] [data-testid="stExpander"] details,
[data-testid="stPopoverBody"] [data-testid="stExpander"] summary {{
  background-color: #F8FAFC !important;
  color: #1E293B !important;
  border-color: #E2E8F0 !important;
}}
[data-testid="stPopoverBody"] button {{
  background-color: #F1F5F9 !important;
  color: #1E293B !important;
  border: 1px solid #CBD5E1 !important;
}}

@media (max-width: 1150px) {{
  .kpi-row-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .nut-summary-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  .brief-grid {{ grid-template-columns: 1fr; }}
}}
"""


def setup_page(title: str = "Health · Biometric Copilot", icon: str = "🫀") -> None:
    st.set_page_config(page_title=title, page_icon=icon, layout="wide", initial_sidebar_state="collapsed")
    st.markdown(f"<style>{_FONTS}{_CSS}</style>", unsafe_allow_html=True)


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def fmt_hm(hours_float) -> str:
    x = _f(hours_float)
    if x is None or x <= 0:
        return "—"
    total_m = int(round(x * 60))
    h, m = divmod(total_m, 60)
    return f"{h}h {m:02d}m"


def render(html: str) -> None:
    cleaned = "\n".join(line.lstrip() for line in html.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _md_to_html(md_text: str) -> str:
    """Convierte negritas, cursivas y listas Markdown a HTML limpio para tarjetas Bento."""
    escaped = escape(md_text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"\*(.+?)\*", r"<i>\1</i>", escaped)
    out = []
    in_list = False
    for raw_line in escaped.splitlines():
        line = raw_line.strip()
        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if line.startswith(("* ", "- ", "• ")):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{line[2:].strip()}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{line}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def briefing_pillars_grid(cards: list[dict]) -> None:
    """Pinta las 3 secciones del Informe Fisiológico del Día como tarjetas Bento completas y alineadas."""
    blocks = []
    for c in cards:
        accent = c.get("accent", ROYAL)
        icon = c.get("icon", "🩺")
        title = escape(c.get("title", ""))
        body_html = _md_to_html(c.get("body", ""))
        blocks.append(
            f'<div class="brief-pillar" style="border-top: 4px solid {accent};">'
            f'<div class="brief-pillar-hdr"><span>{icon}</span><span>{title}</span></div>'
            f'<div class="brief-pillar-body">{body_html}</div>'
            f'</div>'
        )
    render('<div class="brief-grid">' + "".join(blocks) + "</div>")


def top_navbar(last_sync: datetime | None, weight_kg: float) -> None:
    if last_sync:
        dt = last_sync.astimezone()
        sync_txt = f"Sincronizado {dt:%d/%m · %H:%M}"
    else:
        sync_txt = "Sin sincronizar"
    html = f"""
    <div class="nav-shell">
      <div class="brand-box">
        <div class="brand-logo">+</div>
        <div>
          <div class="brand-name">Health</div>
          <div style="font-size:0.72rem;color:{MUTED};">{escape(sync_txt)}</div>
        </div>
      </div>
      <div class="nav-pills">
        <a class="nav-pill active" href="#top-dash">Dashboard</a>
        <a class="nav-pill" href="#sec-waves">Curvas Vitales</a>
        <a class="nav-pill" href="#sec-sueno">Sueño y Composición</a>
        <a class="nav-pill" href="#sec-nutricion">Nutrición</a>
        <a class="nav-pill" href="#sec-briefing">Informe IA</a>
      </div>
      <div class="profile-pill">
        <div class="profile-avatar">SB</div>
        <div style="line-height:1.15;">
          <div style="font-size:0.7rem;color:{MUTED};">Welcome</div>
          <div style="font-size:0.84rem;font-weight:700;color:{TEXT};">Santiago B. · {weight_kg:.1f} kg</div>
        </div>
      </div>
    </div>
    """
    render(html)


def kpi_colored_row(cards: list[dict]) -> None:
    palette = [GOLD, TEAL, EMERALD, CORAL, ROYAL, VIOLET, SKY, INDIGO]
    boxes = []
    for i, c in enumerate(cards):
        bg = c.get("bg") or palette[i % len(palette)]
        icon = c.get("icon", "♥")
        title = escape(c.get("title", ""))
        val = escape(c.get("value", "—"))
        sub = escape(c.get("sub", ""))
        foot = escape(c.get("foot", ""))
        boxes.append(
            f'<div class="kpi-colored" style="background:{bg};">'
            f'<div class="kpi-top">'
            f'<div class="kpi-top-left">'
            f'<div class="kpi-badge-icon" style="color:{bg};">{icon}</div>'
            f'<span class="kpi-title">{title}</span>'
            f'</div>'
            f'<span class="kpi-pill">{sub}</span>'
            f'</div>'
            f'<div>'
            f'<div class="kpi-big">{val}</div>'
            f'<div class="kpi-foot">{foot}</div>'
            f'</div>'
            f'</div>'
        )
    render('<div class="kpi-row-grid">' + "".join(boxes) + "</div>")


def overall_health_card(score: int, rhr_v: float | None, hrv_v: float | None,
                        slp_h: float | None, vo2_v: float | None) -> None:
    s = score or 84
    status_lbl = "Active · Óptimo" if s >= 75 else "Moderado"
    badge_bg = EMERALD if s >= 75 else GOLD

    bpm_val = float(rhr_v) if rhr_v and rhr_v > 30 else 54.0
    beat_sec = round(60.0 / max(38.0, min(160.0, bpm_val)), 2)

    rhr_txt = f"{bpm_val:.0f} bpm"
    hrv_txt = f"{hrv_v:.0f} ms" if hrv_v else "124 ms"
    slp_txt = fmt_hm(slp_h) if slp_h else "7h 25m"
    vo2_txt = f"{vo2_v:.1f} mL/kg" if vo2_v else "48.5 mL/kg"

    html = f"""
    <div style="position:relative;padding:4px 2px 6px;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;">
        <div>
          <div style="font-size:0.92rem;color:{MUTED};font-weight:600;">Check Your</div>
          <div style="font-size:1.7rem;font-weight:800;color:{TEXT};line-height:1.15;">Overall Health</div>
        </div>
        <div style="text-align:right;">
          <div style="font-size:2.05rem;font-weight:800;color:{TEXT};line-height:1;">{s}%</div>
          <span style="display:inline-block;margin-top:6px;background:{badge_bg};color:#FFFFFF;font-size:0.73rem;font-weight:700;padding:3px 12px;border-radius:999px;">{status_lbl}</span>
        </div>
      </div>
      <div style="position:relative;height:215px;display:flex;align-items:center;justify-content:center;margin:6px 0 2px;">
        <svg viewBox="0 0 340 210" width="100%" height="210">
          <defs>
            <radialGradient id="heartGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stop-color="#F43F5E" stop-opacity="0.32"/>
              <stop offset="100%" stop-color="#F43F5E" stop-opacity="0.0"/>
            </radialGradient>
            <linearGradient id="heartGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#FB7185"/>
              <stop offset="45%" stop-color="#E11D48"/>
              <stop offset="100%" stop-color="#881337"/>
            </linearGradient>
            <linearGradient id="vesselBlue" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stop-color="#3B82F6"/>
              <stop offset="100%" stop-color="#1D4ED8"/>
            </linearGradient>
          </defs>
          <circle class="heart-aura" cx="170" cy="115" r="78" fill="url(#heartGlow)" style="animation-duration:{beat_sec}s;"/>
          <g class="heart-beat-group" style="animation-duration:{beat_sec}s;">
            <path d="M152 48 C152 25, 185 25, 188 48" stroke="#E11D48" stroke-width="14" stroke-linecap="round" fill="none"/>
            <path d="M135 58 C130 35, 145 30, 150 52" stroke="url(#vesselBlue)" stroke-width="11" stroke-linecap="round" fill="none"/>
            <path d="M192 56 C205 38, 220 45, 205 68" stroke="#E11D48" stroke-width="10" stroke-linecap="round" fill="none"/>
            <path d="M170 182 C130 155, 108 118, 118 82 C125 58, 152 52, 170 70 C188 52, 215 58, 222 82 C232 118, 210 155, 170 182 Z" fill="url(#heartGrad)" stroke="#9F1239" stroke-width="2"/>
            <path d="M168 72 C162 102, 150 128, 142 152" stroke="#38BDF8" stroke-width="2.5" fill="none" opacity="0.85"/>
            <path d="M165 98 C178 112, 192 125, 198 145" stroke="#FBBF24" stroke-width="2.2" fill="none" opacity="0.85"/>
            <path d="M156 116 C142 122, 132 130, 126 138" stroke="#38BDF8" stroke-width="1.8" fill="none" opacity="0.75"/>
          </g>
          <circle cx="132" cy="76" r="3.5" fill="#FFFFFF" stroke="#2F80ED" stroke-width="2"/>
          <line x1="78" y1="76" x2="128" y2="76" stroke="#94A3B8" stroke-width="1.2"/>
          <text x="10" y="72" font-size="10" fill="#64748B" font-weight="600">FC en Reposo</text>
          <text x="10" y="86" font-size="11" fill="#1E293B" font-weight="800">{rhr_txt}</text>
          <circle cx="136" cy="144" r="3.5" fill="#FFFFFF" stroke="#2F80ED" stroke-width="2"/>
          <line x1="78" y1="144" x2="132" y2="144" stroke="#94A3B8" stroke-width="1.2"/>
          <text x="10" y="140" font-size="10" fill="#64748B" font-weight="600">Sueño Medio</text>
          <text x="10" y="154" font-size="11" fill="#1E293B" font-weight="800">{slp_txt}</text>
          <circle cx="206" cy="92" r="3.5" fill="#FFFFFF" stroke="#16A36A" stroke-width="2"/>
          <line x1="210" y1="92" x2="252" y2="92" stroke="#94A3B8" stroke-width="1.2"/>
          <text x="256" y="88" font-size="10" fill="#64748B" font-weight="600">HRV Diurno</text>
          <text x="256" y="102" font-size="11" fill="#16A36A" font-weight="800">{hrv_txt}</text>
          <circle cx="198" cy="142" r="3.5" fill="#FFFFFF" stroke="#5B54E8" stroke-width="2"/>
          <line x1="202" y1="142" x2="252" y2="142" stroke="#94A3B8" stroke-width="1.2"/>
          <text x="256" y="138" font-size="10" fill="#64748B" font-weight="600">VO₂max Est.</text>
          <text x="256" y="152" font-size="11" fill="#5B54E8" font-weight="800">{vo2_txt}</text>
        </svg>
      </div>
      <div style="text-align:center;font-size:0.76rem;color:{MUTED};background:#F8FAFC;border:1px solid #E2E8F0;border-radius:999px;padding:4px 12px;">
        💓 Latido sincronizado a tus <b>{bpm_val:.0f} bpm</b> (1 ciclo cada <b>{beat_sec:.2f} s</b>)
      </div>
    </div>
    """
    render(html)


def today_action_panel(sleep_h: float | None, deep_rem_pct: float | None,
                       hrv_ms: float | None, rhr_bpm: float | None, cad_spm: float | None) -> None:
    slp = sleep_h or 7.2
    hrv = hrv_ms or 120.0
    rhr = rhr_bpm or 54.0
    cad = cad_spm or 166.0

    if hrv >= 110 and rhr <= 58 and slp >= 7.0:
        act_train = (
            f"<b>Entrenamiento (Luz verde SNA):</b> Con HRV en <b>{hrv:.0f} ms</b> y FC en reposo en <b>{rhr:.0f} bpm</b>, "
            f"hoy toleras bloque de calidad (4×4 min en Z4 para subir VO₂max) o fuerza pesada + 15 min de metrónomo a <b>172 spm</b> (actual {cad:.0f})."
        )
    elif slp < 6.5 or hrv < 95:
        act_train = (
            f"<b>Ajuste de Carga (Protección autonómica):</b> Dormiste <b>{fmt_hm(slp)}</b> (HRV {hrv:.0f} ms). "
            f"Sustituye series intensas por <b>30–40 min de Zona 2 suave</b> (FC &lt; 142 bpm) o caminata rápida para reducir estrés."
        )
    else:
        act_train = (
            f"<b>Entrenamiento Moderado:</b> Mantén rodaje aeróbico de <b>35 min en Z2–Z3</b> cuidando cadencia ≥ <b>170 spm</b> "
            f"y añade 15 min de movilidad articular."
        )

    if slp < 7.2:
        act_nut = (
            "<b>Protocolo Cognitivo y Anti-AGEs:</b> Para compensar deuda de sueño y frenar glicación, toma <b>5 g de creatina</b> + "
            "<b>150–200 g de arándanos</b> (polifenoles) y <b>2–3 huevos</b> (colina) 90 min antes de tu bloque de estudio."
        )
    else:
        act_nut = (
            "<b>Nutrición de Rendimiento:</b> Asegura <b>1.8–2.0 g/kg de proteína (~130 g)</b> repartidos en 3–4 tomas, "
            "<b>5 g de creatina</b> post-entreno y cocción suave (vapor/plancha moderada) para mantener bajo el índice AGEs."
        )

    if slp < 7.0:
        act_rec = (
            "<b>Recuperación Hoy:</b> Programa una <b>siesta (power nap) de 20 min</b> antes de las 15:30 y adelanta "
            "la hora de dormir 35 min hoy para recuperar el umbral de <b>7h 30m</b>."
        )
    else:
        act_rec = (
            f"<b>Cierre Circadiano:</b> Corta cafeína 8 h antes de dormir y mantén habitación a <b>18–19 °C</b> "
            f"para sostener tu arquitectura profunda+REM ({(deep_rem_pct or 44):.0f}%)."
        )

    html = f"""
    <div class="action-today-card">
      <div class="action-hdr">
        <div class="action-title">⚡ Según tus datos de hoy, deberías hacer esto:</div>
        <span class="action-badge">Prescripción Diaria</span>
      </div>
      <div class="action-item">
        <span class="action-dot" style="background:#DCFCE7;color:#15803D;">🏃</span>
        <div>{act_train}</div>
      </div>
      <div class="action-item">
        <span class="action-dot" style="background:#DBEAFE;color:#1D4ED8;">🧠</span>
        <div>{act_nut}</div>
      </div>
      <div class="action-item">
        <span class="action-dot" style="background:#F3E8FF;color:#6D28D9;">🌙</span>
        <div>{act_rec}</div>
      </div>
    </div>
    """
    render(html)


def body_comp_card(fat_pct: float, weight_kg: float, weight_delta: float | None,
                   muscle_kg: float, muscle_delta: float | None, water_pct: float) -> None:
    r = 46
    c = 2 * math.pi * r
    pct_clamp = max(5.0, min(40.0, fat_pct or 22.8))
    fill_ratio = min(1.0, (100 - pct_clamp) / 100.0)
    off = c * (1 - fill_ratio)
    w_d = "→ estable" if not weight_delta or abs(weight_delta) < 0.1 else f"{'↑' if weight_delta > 0 else '↓'} {weight_delta:+.1f} kg"
    m_d = "→ estable" if not muscle_delta or abs(muscle_delta) < 0.1 else f"{'↑' if muscle_delta > 0 else '↓'} {muscle_delta:+.1f} kg"
    html = f"""
    <div style="display:flex;align-items:center;justify-content:space-around;gap:18px;padding:6px 4px;">
      <svg viewBox="0 0 124 124" width="134" height="134">
        <circle cx="62" cy="62" r="{r}" fill="none" stroke="#EEF2F7" stroke-width="12"/>
        <circle cx="62" cy="62" r="{r}" fill="none" stroke="{ROYAL}" stroke-width="12" stroke-linecap="round" stroke-dasharray="{c:.1f}" stroke-dashoffset="{off:.1f}" transform="rotate(-90 62 62)"/>
        <text x="62" y="60" text-anchor="middle" font-size="18" font-weight="800" fill="{TEXT}">{fat_pct:.1f}%</text>
        <text x="62" y="76" text-anchor="middle" font-size="9" fill="{MUTED}">Grasa Corp.</text>
      </svg>
      <div style="flex:1;display:grid;grid-template-columns:1fr;gap:8px;">
        <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:8px 12px;display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:0.8rem;color:{MUTED};font-weight:600;">Peso actual</span>
          <span style="font-size:0.95rem;font-weight:800;color:{TEXT};">{weight_kg:.1f} kg <small style="color:{EMERALD};">{w_d}</small></span>
        </div>
        <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:8px 12px;display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:0.8rem;color:{MUTED};font-weight:600;">Masa Muscular</span>
          <span style="font-size:0.95rem;font-weight:800;color:{TEXT};">{muscle_kg:.1f} kg <small style="color:{EMERALD};">{m_d}</small></span>
        </div>
        <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:8px 12px;display:flex;justify-content:space-between;align-items:center;">
          <span style="font-size:0.8rem;color:{MUTED};font-weight:600;">Agua Corporal</span>
          <span style="font-size:0.95rem;font-weight:800;color:{TEAL};">{water_pct:.1f}%</span>
        </div>
      </div>
    </div>
    """
    render(html)


def nutrition_panel_card(nut_df: pd.DataFrame) -> None:
    """Renderiza el resumen de macronutrientes y la tabla de registros de comida (telemetry.nutrition_logs)."""
    if nut_df is None or nut_df.empty:
        render(
            '<div style="background:#F8FAFC;border:1px dashed #CBD5E1;border-radius:16px;padding:18px;text-align:center;color:#64748B;font-size:0.86rem;">'
            '🍽️ Aún no hay comidas registradas en <b>telemetry.nutrition_logs</b>. '
            'Pídele al <b>Copiloto IA</b> por ejemplo: <i>"Añade 1000 calorías a la tabla de nutrición, 30g de proteína y el resto en grasa y carbos de una salchipapa que me comí"</i>.'
            '</div>'
        )
        return

    df = nut_df.copy()
    for c in ("calories", "protein_g", "carbs_g", "fat_g"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)

    latest_date = pd.to_datetime(df["date"]).max()
    today_df = df[pd.to_datetime(df["date"]) == latest_date]
    tot_kcal = float(today_df["calories"].sum())
    tot_prot = float(today_df["protein_g"].sum())
    tot_carb = float(today_df["carbs_g"].sum())
    tot_fat = float(today_df["fat_g"].sum())

    kcal_from_macros = max(1.0, (tot_prot * 4.0) + (tot_carb * 4.0) + (tot_fat * 9.0))
    p_pct = round((tot_prot * 4.0 / kcal_from_macros) * 100)
    c_pct = round((tot_carb * 4.0 / kcal_from_macros) * 100)
    f_pct = max(0, 100 - p_pct - c_pct)

    meal_colors = {
        "desayuno": ("#FEF3C7", "#B45309"),
        "almuerzo": ("#DCFCE7", "#15803D"),
        "comida": ("#DCFCE7", "#15803D"),
        "cena": ("#E0E7FF", "#3730A3"),
        "post-entreno": ("#DBEAFE", "#1D4ED8"),
        "snack": ("#F3E8FF", "#6D28D9"),
    }

    rows_html = []
    for _, r in df.head(15).iterrows():
        hora_txt = escape(str(r.get("hora") or r.get("date") or "Hoy"))
        m_raw = str(r.get("meal_type") or "Comida").strip()
        bg_m, fg_m = meal_colors.get(m_raw.lower(), ("#F1F5F9", "#334155"))
        notes_txt = escape(str(r.get("supplements_notes") or "Registro nutricional"))
        kcal_v = float(r.get("calories") or 0)
        pr_v = float(r.get("protein_g") or 0)
        cb_v = float(r.get("carbs_g") or 0)
        ft_v = float(r.get("fat_g") or 0)

        row_e = max(1.0, pr_v * 4.0 + cb_v * 4.0 + ft_v * 9.0)
        rp = round(pr_v * 4.0 / row_e * 100)
        rc = round(cb_v * 4.0 / row_e * 100)
        rf = max(0, 100 - rp - rc)

        rows_html.append(
            f"<tr>"
            f"<td style='color:#64748B;font-weight:600;white-space:nowrap;'>{hora_txt}</td>"
            f"<td><span class='meal-badge' style='background:{bg_m};color:{fg_m};'>{escape(m_raw.capitalize())}</span></td>"
            f"<td style='font-weight:700;color:#0F172A;'>{notes_txt}</td>"
            f"<td style='font-weight:800;color:#1E293B;'>{kcal_v:,.0f} kcal</td>"
            f"<td style='color:#2F80ED;font-weight:700;'>{pr_v:.1f} g</td>"
            f"<td style='color:#16A36A;font-weight:700;'>{cb_v:.1f} g</td>"
            f"<td style='color:#D97706;font-weight:700;'>{ft_v:.1f} g</td>"
            f"<td style='min-width:120px;'>"
            f"<div style='display:flex;height:7px;border-radius:999px;overflow:hidden;background:#EEF2F7;'>"
            f"<div style='width:{rp}%;background:#2F80ED;' title='Proteína {rp}%'></div>"
            f"<div style='width:{rc}%;background:#16A36A;' title='Carbos {rc}%'></div>"
            f"<div style='width:{rf}%;background:#D9B44A;' title='Grasas {rf}%'></div>"
            f"</div>"
            f"<div style='font-size:0.68rem;color:#64748B;margin-top:2px;'>P {rp}% · C {rc}% · G {rf}%</div>"
            f"</td>"
            f"</tr>"
        )

    latest_str = pd.Timestamp(latest_date).strftime("%d/%m/%Y") if pd.notna(latest_date) else "Hoy"
    html = f"""
    <div>
      <div class="nut-summary-grid">
        <div class="nut-macro-card" style="border-left:4px solid #5B54E8;">
          <div class="nut-macro-lbl">Calorías ( Día {latest_str} )</div>
          <div class="nut-macro-val">{tot_kcal:,.0f} kcal</div>
          <div class="nut-macro-sub">{len(today_df)} comida(s) en la fecha activa</div>
        </div>
        <div class="nut-macro-card" style="border-left:4px solid #2F80ED;">
          <div class="nut-macro-lbl">Proteína Acumulada</div>
          <div class="nut-macro-val" style="color:#2F80ED;">{tot_prot:.1f} g</div>
          <div class="nut-macro-sub">{p_pct}% de la energía · Meta ~130 g</div>
        </div>
        <div class="nut-macro-card" style="border-left:4px solid #16A36A;">
          <div class="nut-macro-lbl">Carbohidratos</div>
          <div class="nut-macro-val" style="color:#16A36A;">{tot_carb:.1f} g</div>
          <div class="nut-macro-sub">{c_pct}% de la energía ({tot_carb*4:,.0f} kcal)</div>
        </div>
        <div class="nut-macro-card" style="border-left:4px solid #D9B44A;">
          <div class="nut-macro-lbl">Grasas Saludables / Totales</div>
          <div class="nut-macro-val" style="color:#D97706;">{tot_fat:.1f} g</div>
          <div class="nut-macro-sub">{f_pct}% de la energía ({tot_fat*9:,.0f} kcal)</div>
        </div>
      </div>
      <div class="nut-table-wrap">
        <table class="nut-table">
          <thead>
            <tr>
              <th>Fecha · Hora</th>
              <th>Tipo</th>
              <th>Alimento / Registro</th>
              <th>Calorías</th>
              <th>Proteína</th>
              <th>Carbos</th>
              <th>Grasas</th>
              <th>Reparto Calórico</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows_html)}
          </tbody>
        </table>
      </div>
    </div>
    """
    render(html)


def goal_bar(label: str, current_txt: str, pct: float, color: str = EMERALD) -> None:
    w = max(6.0, min(100.0, pct))
    render(
        f'<div class="goal-row">'
        f'<div class="goal-top"><span style="color:{TEXT};">{escape(label)}</span>'
        f'<span style="color:{color};font-weight:800;">{escape(current_txt)}</span></div>'
        f'<div class="goal-track"><div class="goal-fill" style="width:{w:.0f}%;background:{color};"></div></div>'
        f'</div>'
    )


def stretch(fn) -> dict:
    if "width" in inspect.signature(fn).parameters:
        return {"width": "stretch"}
    return {"use_container_width": True}


def plot(fig, key: str | None = None) -> None:
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False}, key=key, **stretch(st.plotly_chart))


def keyed_container(key: str):
    try:
        return st.container(key=key)
    except TypeError:
        return st.container()
