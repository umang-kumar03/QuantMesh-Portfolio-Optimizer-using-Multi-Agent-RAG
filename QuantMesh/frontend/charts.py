"""Plotly chart builders with the approved simple palette."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

BLUE = "#3269B5"
NAVY = "#16243B"
POS = "#16856B"
NEG = "#C24141"
PALETTE = ["#3269B5", "#16856B", "#E08A2E", "#7B5EA7", "#C24141", "#2A9DB5", "#8C6D46", "#5B6B82",
           "#B0487A", "#6E8B3D", "#A35C2B", "#2F4B7C", "#9C755F", "#4E79A7", "#59A14F"]
LAYOUT = dict(template="plotly_white", margin=dict(l=10, r=10, t=40, b=10), font=dict(size=12, color="#1F2937"),
              legend=dict(orientation="h", y=-0.2), colorway=PALETTE)


def _fig(fig: go.Figure, title: str | None = None, height: int = 380) -> go.Figure:
    fig.update_layout(**LAYOUT, title=title, height=height)
    return fig


def line(df: pd.DataFrame, title: str, ytitle: str = "", height: int = 380) -> go.Figure:
    fig = go.Figure()
    for col in df.columns:
        fig.add_trace(go.Scatter(x=df.index, y=df[col], name=str(col).replace(".NS", ""), mode="lines", line=dict(width=1.6)))
    fig.update_yaxes(title=ytitle)
    return _fig(fig, title, height)


def donut(labels, values, title: str) -> go.Figure:
    fig = go.Figure(go.Pie(labels=[str(x).replace(".NS", "") for x in labels], values=values, hole=0.55,
                           marker=dict(colors=PALETTE), textinfo="label+percent", sort=False))
    return _fig(fig, title, 360)


def heatmap(m: pd.DataFrame, title: str, fmt: str = ".2f", diverging: bool = True) -> go.Figure:
    labels = [str(c).replace(".NS", "") for c in m.columns]
    fig = px.imshow(m.to_numpy(), x=labels, y=labels, text_auto=fmt, aspect="auto",
                    color_continuous_scale="RdBu_r" if diverging else "Blues",
                    zmin=-1 if diverging else None, zmax=1 if diverging else None)
    return _fig(fig, title, 420)


def bar(x, y, title: str, ytitle: str = "", color: str = BLUE, signed: bool = False, height: int = 360) -> go.Figure:
    colors = [POS if v >= 0 else NEG for v in y] if signed else color
    fig = go.Figure(go.Bar(x=[str(v).replace(".NS", "") for v in x], y=y, marker_color=colors))
    fig.update_yaxes(title=ytitle)
    return _fig(fig, title, height)


def grouped_bar(df: pd.DataFrame, x: str, cols: list[str], title: str, ytitle: str = "") -> go.Figure:
    fig = go.Figure()
    for c in cols:
        fig.add_trace(go.Bar(x=df[x], y=df[c], name=c))
    fig.update_layout(barmode="group")
    fig.update_yaxes(title=ytitle)
    return _fig(fig, title)


def scatter(df: pd.DataFrame, x: str, y: str, label: str, title: str, xtitle: str, ytitle: str,
            pct_axes: bool = True) -> go.Figure:
    fig = go.Figure(go.Scatter(x=df[x], y=df[y], mode="markers+text", text=df[label].astype(str).str.replace(".NS", ""),
                               textposition="top center", marker=dict(size=11, color=BLUE)))
    fig.update_xaxes(title=xtitle, tickformat=".0%" if pct_axes else None)
    fig.update_yaxes(title=ytitle, tickformat=".0%" if pct_axes else None)
    return _fig(fig, title)


def histogram(series: dict[str, pd.Series], title: str, xtitle: str) -> go.Figure:
    fig = go.Figure()
    for name, s in series.items():
        fig.add_trace(go.Histogram(x=s, name=str(name).replace(".NS", ""), opacity=0.6, nbinsx=60))
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(title=xtitle, tickformat=".1%")
    return _fig(fig, title)


def actual_vs_pred(df: pd.DataFrame, title: str) -> go.Figure:
    d = df.sample(min(len(df), 3000), random_state=0) if len(df) > 3000 else df
    fig = go.Figure(go.Scattergl(x=d["Prediction"], y=d["Actual"], mode="markers",
                                 marker=dict(size=4, color=BLUE, opacity=0.35)))
    lim = float(np.nanmax(np.abs(d[["Prediction", "Actual"]].to_numpy()))) if len(d) else 0.1
    fig.add_trace(go.Scatter(x=[-lim, lim], y=[-lim, lim], mode="lines", line=dict(color=NAVY, dash="dash"), name="y = x"))
    fig.update_xaxes(title="Predicted 20-day return", tickformat=".0%")
    fig.update_yaxes(title="Actual 20-day return", tickformat=".0%")
    fig.update_layout(showlegend=False)
    return _fig(fig, title)
