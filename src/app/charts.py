"""Gráficos Plotly para el tema Soft-Light Health UI (ondas suaves azul y esmeralda)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

TEXT = "#1E293B"
MUTED = "#64748B"
LINE = "#E2E8F0"
GRID = "#EEF2F7"
FONT = "Plus Jakarta Sans, Segoe UI, system-ui, sans-serif"

ROYAL = "#2F80ED"
EMERALD = "#18B279"
TEAL = "#3897B0"
INDIGO = "#6C63FF"

MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
DIAS = ["L", "M", "X", "J", "V", "S", "D"]


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce")


def _style(f: go.Figure, height: int, show_legend: bool = False) -> go.Figure:
    f.update_layout(
        height=height,
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=11, color=TEXT),
        margin=dict(l=8, r=8, t=14, b=28 if show_legend else 10),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=LINE, font=dict(color=TEXT, size=11)),
        showlegend=show_legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=1, xanchor="right", font=dict(size=11, color=TEXT)),
    )
    f.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=False, linecolor=LINE, tickfont=dict(color=MUTED, size=10))
    f.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)", tickfont=dict(color=MUTED, size=10))
    return f


def dual_wave_chart(df: pd.DataFrame, hrv_col: str, is_annual: bool = False, height: int = 235) -> go.Figure:
    f = make_subplots(specs=[[{"secondary_y": True}]])
    if df is None or df.empty:
        return _style(f, height, show_legend=True)

    d = df.copy()
    d["date"] = pd.to_datetime(d["date"])
    d["rhr"] = _num(d, "resting_hr")
    d["hrv"] = _num(d, hrv_col)
    d = d.dropna(subset=["rhr", "hrv"], how="all").sort_values("date")
    if d.empty:
        return _style(f, height, show_legend=True)

    if is_annual and len(d) > 20:
        d["ym"] = d["date"].dt.to_period("M")
        agg = d.groupby("ym", as_index=False)[["rhr", "hrv"]].mean()
        xs = [f"{MESES[p.month - 1]}" for p in agg["ym"]]
        rhr_y = agg["rhr"].round(1)
        hrv_y = agg["hrv"].round(1)
    else:
        xs = d["date"].dt.strftime("%d %b")
        rhr_y = d["rhr"].round(1)
        hrv_y = d["hrv"].round(1)

    f.add_trace(
        go.Scatter(
            x=xs, y=hrv_y, name="HRV Diurno (ms)",
            mode="lines+markers",
            line=dict(color=EMERALD, width=2.8, shape="spline", smoothing=1.1),
            marker=dict(size=5, color="#FFFFFF", line=dict(color=EMERALD, width=2)),
            fill="tozeroy", fillcolor="rgba(24, 178, 121, 0.12)",
            connectgaps=True,
        ),
        secondary_y=False,
    )

    f.add_trace(
        go.Scatter(
            x=xs, y=rhr_y, name="FC Reposo (bpm)",
            mode="lines+markers",
            line=dict(color=ROYAL, width=2.8, shape="spline", smoothing=1.1),
            marker=dict(size=5, color="#FFFFFF", line=dict(color=ROYAL, width=2)),
            fill="tozeroy", fillcolor="rgba(47, 128, 237, 0.10)",
            connectgaps=True,
        ),
        secondary_y=True,
    )

    _style(f, height, show_legend=True)
    f.update_yaxes(title_text="HRV (ms)", secondary_y=False)
    f.update_yaxes(title_text="FC Reposo (bpm)", secondary_y=True, showgrid=False)
    return f


def sleep_bars_mini(sleep_df: pd.DataFrame, is_annual: bool = False, height: int = 155) -> go.Figure:
    f = go.Figure()
    if sleep_df is None or sleep_df.empty:
        return _style(f, height)
    d = sleep_df.copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values("date")

    if is_annual and len(d) > 15:
        d["ym"] = d["date"].dt.to_period("M")
        g = d.groupby("ym", as_index=False)[["deep", "rem", "light"]].mean()
        xs = [MESES[p.month - 1] for p in g["ym"]]
    else:
        g = d.tail(7).copy()
        xs = [f"{DIAS[dt.weekday()]} {dt.day}" for dt in g["date"]]

    f.add_trace(go.Bar(x=xs, y=(g["deep"] / 60).round(2), name="Profundo (h)", marker_color=ROYAL))
    f.add_trace(go.Bar(x=xs, y=(g["rem"] / 60).round(2), name="REM (h)", marker_color=INDIGO))
    f.add_trace(go.Bar(x=xs, y=(g["light"] / 60).round(2), name="Ligero (h)", marker_color="#93C5FD"))
    f.update_layout(barmode="stack", bargap=0.38)
    return _style(f, height, show_legend=True)


def steps_bars_mini(daily_df: pd.DataFrame, is_annual: bool = False, height: int = 155) -> go.Figure:
    f = go.Figure()
    if daily_df is None or daily_df.empty:
        return _style(f, height)
    d = daily_df.copy()
    d["date"] = pd.to_datetime(d["date"])
    d["steps"] = _num(d, "steps")
    d = d.dropna(subset=["steps"]).sort_values("date")
    if d.empty:
        return _style(f, height)

    if is_annual and len(d) > 15:
        d["ym"] = d["date"].dt.to_period("M")
        g = d.groupby("ym", as_index=False)["steps"].mean()
        xs = [MESES[p.month - 1] for p in g["ym"]]
        ys = g["steps"].round(0)
    else:
        g = d.tail(7).copy()
        xs = [f"{DIAS[dt.weekday()]} {dt.day}" for dt in g["date"]]
        ys = g["steps"].round(0)

    f.add_trace(go.Bar(
        x=xs, y=ys, name="Pasos", marker_color=EMERALD,
        hovertemplate="%{x}: <b>%{y:,.0f} pasos</b><extra></extra>"
    ))
    f.update_layout(bargap=0.4)
    return _style(f, height, show_legend=False)


def biomechanics_compact(runs: pd.DataFrame, height: int = 155) -> go.Figure:
    f = make_subplots(specs=[[{"secondary_y": True}]])
    if runs is None or runs.empty:
        return _style(f, height)
    d = runs.copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values("date")
    f.add_trace(go.Scatter(
        x=d["date"], y=_num(d, "pace").round(2), name="Ritmo (min/km)",
        mode="lines+markers", line=dict(color=ROYAL, width=2.4, shape="spline"), connectgaps=True
    ), secondary_y=False)
    f.add_trace(go.Scatter(
        x=d["date"], y=_num(d, "avg_cadence").round(0), name="Cadencia (spm)",
        mode="lines+markers", line=dict(color=EMERALD, width=2.4, shape="spline"), connectgaps=True
    ), secondary_y=True)
    return _style(f, height, show_legend=True)


def annual_evolution_chart(sleep_daily: pd.DataFrame, runs: pd.DataFrame, height: int = 250) -> go.Figure:
    f = make_subplots(specs=[[{"secondary_y": True}]])
    if sleep_daily is None or sleep_daily.empty:
        return _style(f, height)
    d = sleep_daily.copy()
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values("date")
    d["ym"] = d["date"].dt.to_period("M")

    agg = d.groupby("ym", as_index=False).agg(
        hrv_day=("hrv_day_ms", "mean"),
        hrv_avg=("avg_hrv_ms", "mean"),
        rhr=("resting_hr", "mean"),
        total_h=("total_h", "mean"),
        fat=("body_fat_pct", "mean"),
    )
    xs = [f"{MESES[p.month - 1]} {str(p.year)[2:]}" for p in agg["ym"]]
    hrv_s = agg["hrv_day"].fillna(agg["hrv_avg"])

    f.add_trace(go.Bar(
        x=xs, y=agg["total_h"].round(2), name="Sueño medio (h)",
        marker_color="rgba(47, 128, 237, 0.28)"
    ), secondary_y=False)

    f.add_trace(go.Scatter(
        x=xs, y=hrv_s.round(1), name="HRV Diurno (ms)", mode="lines+markers",
        line=dict(color=EMERALD, width=3, shape="spline")
    ), secondary_y=True)

    f.add_trace(go.Scatter(
        x=xs, y=agg["rhr"].round(1), name="FC Reposo (bpm)", mode="lines+markers",
        line=dict(color=ROYAL, width=2.5, shape="spline")
    ), secondary_y=True)

    if agg["fat"].notna().any():
        f.add_trace(go.Scatter(
            x=xs, y=agg["fat"].round(1), name="% Grasa Corporal", mode="lines+markers",
            line=dict(color=TEAL, width=2.5, dash="dot")
        ), secondary_y=False)

    _style(f, height, show_legend=True)
    f.update_yaxes(title_text="Horas Sueño / % Grasa", secondary_y=False)
    f.update_yaxes(title_text="HRV (ms) / RHR (bpm)", secondary_y=True, showgrid=False)
    return f