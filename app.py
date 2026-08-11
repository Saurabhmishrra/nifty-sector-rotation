"""Streamlit dashboard: RRG quadrant scatter + sector/stock tables.

Run: venv/bin/streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import pipeline
from config import defaults


@st.cache_data(ttl=3600)
def _scan(refresh: bool) -> pd.DataFrame:
    return pipeline.sector_scan(refresh=refresh)


@st.cache_data(ttl=3600)
def _drill(sector: str, refresh: bool, include_delivery: bool) -> pd.DataFrame:
    return pipeline.sector_drill(sector, refresh=refresh,
                                 include_delivery=include_delivery)


def rrg_figure(snap: pd.DataFrame, window: str) -> go.Figure:
    x = snap[f"ratio_{window}"]
    y = snap[f"mom_{window}"]
    fig = go.Figure()
    pad = 0.5
    lo_x, hi_x = min(x.min(), 98.0) - pad, max(x.max(), 102.0) + pad
    lo_y, hi_y = min(y.min(), 98.0) - pad, max(y.max(), 102.0) + pad
    shades = [  # (x0, x1, y0, y1, color, label)
        (100, hi_x, 100, hi_y, "rgba(0,180,0,0.08)", "Leading"),
        (100, hi_x, lo_y, 100, "rgba(220,180,0,0.08)", "Weakening"),
        (lo_x, 100, lo_y, 100, "rgba(220,0,0,0.08)", "Lagging"),
        (lo_x, 100, 100, hi_y, "rgba(0,120,220,0.08)", "Improving"),
    ]
    for x0, x1, y0, y1, color, label in shades:
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
                      fillcolor=color, line_width=0, layer="below")
        fig.add_annotation(x=(x0 + x1) / 2, y=(y0 + y1) / 2, text=label,
                           showarrow=False, opacity=0.4)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers+text", text=snap.index,
        textposition="top center", marker=dict(size=10)))
    fig.add_hline(y=100, line_dash="dot")
    fig.add_vline(x=100, line_dash="dot")
    fig.update_layout(xaxis_title="RS-Ratio", yaxis_title="RS-Momentum",
                      height=600, showlegend=False,
                      margin=dict(t=10, b=40, l=60, r=20))
    return fig


def sector_view(snap: pd.DataFrame) -> pd.DataFrame:
    cols = ["ratio_short", "ratio_medium", "ratio_long", "mom_medium",
            "quadrant_medium", "direction", "mixed"]
    view = snap[cols].rename(columns={
        "ratio_short": "RS-Ratio 10d", "ratio_medium": "RS-Ratio 21d",
        "ratio_long": "RS-Ratio 63d", "mom_medium": "RS-Mom 21d",
        "quadrant_medium": "Quadrant", "direction": "Direction",
        "mixed": "Mixed"})
    return view.round(2)


def stock_view(scored: pd.DataFrame) -> pd.DataFrame:
    cols = ["composite", "ratio_vs_sector", "mom_vs_sector",
            "ratio_vs_market", "cmf", "deliv_trend", "flag", "rationale"]
    view = scored[cols].rename(columns={
        "composite": "Score", "ratio_vs_sector": "RS vs sector",
        "mom_vs_sector": "Mom vs sector", "ratio_vs_market": "RS vs mkt",
        "cmf": "CMF", "deliv_trend": "Deliv Δpp", "flag": "Flag",
        "rationale": "Rationale"})
    return view.round(3)


def main():
    st.set_page_config(page_title="Sector Rotation", layout="wide")
    st.title("Nifty Sector Rotation & Money-Flow Scanner")
    st.caption("RRG relative strength vs Nifty 500. Research tool — not advice.")

    refresh = st.sidebar.button("Refresh data")
    include_delivery = st.sidebar.checkbox("Include delivery %", value=True)
    window = st.sidebar.selectbox("RRG window", list(defaults.RRG_WINDOWS),
                                  index=1)

    snap = _scan(refresh)
    st.plotly_chart(rrg_figure(snap, window), use_container_width=True)
    st.dataframe(sector_view(snap), use_container_width=True)

    st.header("Drill-down")
    sector = st.selectbox("Sector", list(snap.index))
    if sector:
        scored = _drill(sector, refresh, include_delivery)
        if scored.empty:
            st.info(f"{sector}: nothing to rank — no history, or no "
                    f"constituent cleared the liquidity filter.")
        else:
            st.dataframe(stock_view(scored), use_container_width=True)


# Streamlit executes this file as __main__, so the guard runs the dashboard
# under `streamlit run` while keeping the module importable for tests.
if __name__ == "__main__":
    main()
