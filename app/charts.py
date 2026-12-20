"""Plotly charts in one consistent style.

Colors have fixed jobs: blue is "revenue" everywhere, the forecast is the same blue dashed
with a light band, and the two-part customer chart uses the first two slots of a
colorblind-safe palette. Charts never use two y-axes, lines are 2px, and bars have small
rounded ends with a gap between neighbours.
"""

import pandas as pd
import plotly.graph_objects as go

from app.forecast import Forecast

BLUE, ORANGE = "#257de0", "#f47230"        # categorical slots 1 and 2
BAND = "rgba(37, 125, 224, 0.15)"          # forecast range: the series blue, faint
INK, MUTED, GRID = "#191919", "#666666", "#ececec"
FONT = dict(family="system-ui, -apple-system, Segoe UI, sans-serif", size=13, color=INK)


def _layout(fig: go.Figure, height: int = 340, legend: bool = False) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), font=FONT,
        paper_bgcolor="white", plot_bgcolor="white", showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=FONT),
        barcornerradius=4, bargap=0.3,
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED))
    return fig


def revenue_trend(history: pd.Series, result: Forecast | None = None, currency: str = "") -> go.Figure:
    unit = f" {currency}" if currency else ""
    fig = go.Figure()
    fig.add_scatter(x=history.index, y=history.values, name="Revenue", mode="lines+markers",
                    line=dict(color=BLUE, width=2), marker=dict(size=8, color=BLUE),
                    hovertemplate=f"%{{x|%b %Y}}<br><b>%{{y:,.0f}}</b>{unit}<extra></extra>")
    if result is not None:
        # Join the forecast to the last real month so the line has no gap.
        start = pd.Series([history.iloc[-1]], index=[history.index[-1]])
        expected, low, high = (pd.concat([start, s]) for s in (result.expected, result.low, result.high))
        fig.add_scatter(x=list(high.index) + list(low.index[::-1]), y=list(high.values) + list(low.values[::-1]),
                        fill="toself", fillcolor=BAND, line=dict(width=0), mode="lines", name="Likely range (80%)",
                        hoverinfo="skip")
        fig.add_scatter(x=expected.index[1:], y=expected.values[1:], customdata=list(zip(low.values[1:], high.values[1:])),
                        name="Forecast", mode="lines+markers", line=dict(color=BLUE, width=2, dash="dash"),
                        marker=dict(size=8, color="white", line=dict(color=BLUE, width=2)),
                        hovertemplate=(f"%{{x|%b %Y}} (forecast)<br><b>%{{y:,.0f}}</b>{unit}<br>"
                                       "likely %{customdata[0]:,.0f} to %{customdata[1]:,.0f}<extra></extra>"))
        fig.add_scatter(x=expected.index[:2], y=expected.values[:2], mode="lines", showlegend=False,
                        line=dict(color=BLUE, width=2, dash="dash"), hoverinfo="skip")
    fig.update_yaxes(rangemode="tozero")
    return _layout(fig, 360, legend=result is not None)


def ranking(table: pd.DataFrame, label: str, height: int | None = None) -> go.Figure:
    """Horizontal bars, biggest at the top, for a `top()` table."""
    rows = table.iloc[::-1]
    fig = go.Figure(go.Bar(
        x=rows["revenue"], y=rows.index.astype(str), orientation="h", marker_color=BLUE,
        customdata=list(zip(rows["share"], rows["orders"])),
        hovertemplate=(f"<b>%{{y}}</b><br>%{{x:,.0f}} revenue<br>%{{customdata[0]:.1f}}% of total"
                       f"<br>%{{customdata[1]:,}} orders<extra></extra>")))
    fig.update_xaxes(title=None, showgrid=True, gridcolor=GRID)
    fig.update_yaxes(title=None, showgrid=False, automargin=True)
    return _layout(fig, height or max(220, 34 * len(rows) + 40))


def weekday(series: pd.Series) -> go.Figure:
    fig = go.Figure(go.Bar(x=series.index, y=series.values, marker_color=BLUE,
                           hovertemplate="%{x}: <b>%{y:,.0f}</b> on an average day<extra></extra>"))
    fig.update_yaxes(rangemode="tozero")  # bars must start at zero, or small gaps look big
    return _layout(fig, 300)


def customers(table: pd.DataFrame) -> go.Figure:
    """New and returning customers per month, stacked, with a thin white gap between parts."""
    fig = go.Figure()
    for column, color in (("Returning", BLUE), ("New", ORANGE)):
        fig.add_bar(x=table.index, y=table[column], name=f"{column} customers", marker_color=color,
                    marker_line=dict(color="white", width=2),
                    hovertemplate=f"%{{x|%b %Y}}<br>{column}: <b>%{{y:,}}</b><extra></extra>")
    fig.update_layout(barmode="stack")
    return _layout(fig, 320, legend=True)
