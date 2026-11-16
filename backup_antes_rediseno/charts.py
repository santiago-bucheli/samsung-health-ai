"""Gráficos Plotly desacoplados de la vista. Todas las funciones reciben DataFrames y devuelven go.Figure."""
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from styles import PALETTE as P, PLOTLY_TEMPLATE as TPL

MARGIN = dict(l=10, r=10, t=30, b=10)


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series([None] * len(df), index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce")


def biomechanics_chart(runs: pd.DataFrame) -> go.Figure:
    f = make_subplots(specs=[[{"secondary_y": True}]])
    f.add_trace(go.Scatter(x=runs.date, y=_num(runs, "vo2max"), name="VO2max", mode="lines+markers", line=dict(color=P["vo2"]), connectgaps=True), secondary_y=False)
    f.add_trace(go.Scatter(x=runs.date, y=_num(runs, "pace"), name="Ritmo (min/km)", mode="lines+markers", line=dict(color=P["pace"]), connectgaps=True), secondary_y=False)
    f.add_trace(go.Scatter(x=runs.date, y=_num(runs, "avg_cadence"), name="Cadencia (spm)", mode="lines+markers", line=dict(color=P["cadence"]), connectgaps=True), secondary_y=True)
    f.add_hline(y=170, line_dash="dash", line_color=P["ref"], annotation_text="170 spm", secondary_y=True)
    f.update_layout(template=TPL, height=380, margin=MARGIN, legend=dict(orientation="h"))
    return f


def hr_zones_donut(runs: pd.DataFrame) -> go.Figure:
    minutes = [_num(runs, f"z{i}").sum() / 60 for i in range(1, 6)]
    if sum(minutes) <= 0:
        minutes = [1, 1, 1, 1, 1]
    f = go.Figure(go.Pie(labels=[f"Z{i}" for i in range(1, 6)], values=minutes, hole=.55, marker=dict(colors=P["zones"]),
                         hovertemplate="%{label}: %{value:.0f} min (%{percent})<extra></extra>"))
    f.update_layout(template=TPL, height=380, margin=MARGIN)
    return f


def sleep_architecture_chart(sleep_daily: pd.DataFrame) -> go.Figure:
    f = make_subplots(specs=[[{"secondary_y": True}]])
    bar_w = 86400000 * 0.72
    for stage in ("deep", "rem", "light", "awake"):
        if stage in sleep_daily.columns:
            f.add_trace(go.Bar(
                x=sleep_daily.date, y=_num(sleep_daily, stage),
                name=stage.capitalize(), marker_color=P[stage],
                width=bar_w, opacity=0.85
            ), secondary_y=False)

    f.add_trace(go.Scatter(
        x=sleep_daily.date, y=_num(sleep_daily, "resting_hr"),
        name="RHR (bpm)", mode="lines+markers",
        line=dict(color=P["rhr"], width=2.5), marker=dict(size=5), connectgaps=True
    ), secondary_y=True)

    if "hrv_day_ms" in sleep_daily.columns and _num(sleep_daily, "hrv_day_ms").notna().any():
        f.add_trace(go.Scatter(
            x=sleep_daily.date, y=_num(sleep_daily, "hrv_day_ms"),
            name="HRV Diurno 06-22h (ms)", mode="lines+markers",
            line=dict(color="#00F5D4", width=3), marker=dict(size=6), connectgaps=True
        ), secondary_y=True)
        f.add_trace(go.Scatter(
            x=sleep_daily.date, y=_num(sleep_daily, "hrv_night_ms"),
            name="HRV Nocturno (ms)", mode="lines",
            line=dict(color=P["hrv"], dash="dot", width=2.2), connectgaps=True
        ), secondary_y=True)
    else:
        f.add_trace(go.Scatter(
            x=sleep_daily.date, y=_num(sleep_daily, "avg_hrv_ms"),
            name="HRV (ms)", mode="lines+markers",
            line=dict(color=P["hrv"], dash="dot", width=3), connectgaps=True
        ), secondary_y=True)

    f.update_layout(template=TPL, barmode="stack", height=430, margin=MARGIN, legend=dict(orientation="h", y=1.12))
    f.update_yaxes(title_text="Sueño (minutos)", secondary_y=False)
    f.update_yaxes(title_text="HRV (ms) / RHR (bpm)", secondary_y=True)

    if len(sleep_daily) > 35:
        end_dt = pd.to_datetime(sleep_daily.date).max()
        start_dt = end_dt - pd.Timedelta(days=35)
        f.update_xaxes(range=[start_dt, end_dt])

    f.update_xaxes(
        rangeselector=dict(
            buttons=[
                dict(count=14, label="14d", step="day", stepmode="backward"),
                dict(count=30, label="30d", step="day", stepmode="backward"),
                dict(count=90, label="90d", step="day", stepmode="backward"),
                dict(step="all", label="Todo")
            ],
            bgcolor="#1E293B", activecolor="#00F5D4", font=dict(color="#F8FAFC")
        )
    )
    return f


def correlation_scatter(d: pd.DataFrame) -> go.Figure:
    vo = _num(d, "vo2max").fillna(45)
    hr = _num(d, "run_avg_hr").fillna(140)
    f = go.Figure(go.Scatter(
        x=_num(d, "deep_min"), y=_num(d, "avg_cadence"), mode="markers", text=d.run_date,
        marker=dict(size=hr / 10, color=vo, colorscale="Viridis", showscale=True, colorbar=dict(title="VO2max")),
        hovertemplate="%{text}<br>Deep %{x} min<br>Cadencia %{y}<extra></extra>"))
    f.update_layout(template=TPL, height=330, xaxis_title="Sueño profundo noche previa (min)", yaxis_title="Cadencia (spm)", margin=MARGIN)
    return f


def readiness_gauge(score: int | None, color: str) -> go.Figure:
    f = go.Figure(go.Indicator(mode="gauge+number", value=score or 0,
                               gauge=dict(axis=dict(range=[0, 100]), bar=dict(color=color), bgcolor=P["panel"])))
    f.update_layout(template=TPL, height=170, margin=dict(l=10, r=10, t=10, b=0), paper_bgcolor="rgba(0,0,0,0)")
    return f
