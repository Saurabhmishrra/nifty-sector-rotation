"""The growth strip: plain excess returns, worded and coloured.

Context, not signal — so it carries no quadrant vocabulary at all. Green
still means ahead of the market and red behind, the same rule the map uses.
"""
from __future__ import annotations

import pandas as pd

from viz import copy as C
from viz.theme import PALETTE

_MISSING = "—"


def growth_table(excess: pd.DataFrame, sort_by: str = "3M",
                 leaders: dict | None = None,
                 leaders_horizon: str = "",
                 index_label: str = "Sector") -> pd.DataFrame:
    if excess.empty:
        return pd.DataFrame(columns=list(C.HORIZON_LABELS.values()))
    ordered = [h for h in C.HORIZON_LABELS if h in excess.columns]
    table = excess[ordered].rename(columns=C.HORIZON_LABELS)
    if leaders:
        # Keyed before the index is renamed for display: leaders arrive keyed
        # by sector key, and 'CONSUMER_DUR' will not match 'Consumer Durables'.
        table[leaders_column(leaders_horizon)] = [
            C.leaders_phrase(leaders.get(key)) for key in table.index]
    table.index = [C.sector_name(k) for k in table.index]
    table.index.name = index_label
    key = C.HORIZON_LABELS.get(sort_by, sort_by)
    if key in table.columns:
        table = table.sort_values(key, ascending=False, na_position="last")
    return table


def leaders_column(horizon: str) -> str:
    return C.LEADERS_COLUMN.format(
        horizon=C.HORIZON_LABELS.get(horizon, horizon))


def growth_column_config(frame: pd.DataFrame, leaders_horizon: str = "") -> dict:
    """Stop four short percentages from being stretched across the page.

    `use_container_width` shares the width equally, so four columns that need
    six characters each were each given a fifth of a 1500px page. Only the
    leaders column is configured: it is the one that can use the slack, and
    widening it narrows the rest.

    The index is pinned too: at four equal shares plus a narrow index,
    "Consumer Durables" and "Financial Services" both truncated mid-word.
    """
    import streamlit as st
    config = {"_index": st.column_config.TextColumn("Sector", width="medium")}
    config.update({label: st.column_config.TextColumn(label, width="small")
                   for label in C.HORIZON_LABELS.values()
                   if label in frame.columns})
    name = leaders_column(leaders_horizon)
    if name in frame.columns:
        config[name] = st.column_config.TextColumn(
            name, width="large", help=C.LEADERS_HELP)
    return config


def _colour(value) -> str:
    if pd.isna(value):
        return f"color: {PALETTE['text_dim']}"
    if value > 0:
        return f"color: {PALETTE['leading']}"
    if value < 0:
        return f"color: {PALETTE['lagging']}"
    return f"color: {PALETTE['neutral']}"


def style_growth(frame: pd.DataFrame):
    """Cell-level colour only.

    Streamlit honours a Styler's per-cell styles but ignores table-level ones,
    so anything set via set_table_styles leaves the table on its own light
    ground. Colouring cells keeps the page's dark theme intact.

    Percent formatting and the green/red rule are restricted to the horizon
    columns: the leaders column holds text, and both `f"{v:+.1%}"` and the
    `value > 0` comparison raise on a string.
    """
    numeric = [c for c in C.HORIZON_LABELS.values() if c in frame.columns]
    if not numeric:
        return frame.style
    return (frame.style
            .format(lambda v: _MISSING if pd.isna(v) else f"{v:+.1%}",
                    subset=numeric)
            .map(_colour, subset=numeric))


def market_caption(bench_ret: pd.Series) -> str:
    if bench_ret.empty:
        return ""
    parts = []
    for horizon, label in C.HORIZON_LABELS.items():
        if horizon not in bench_ret.index:
            continue
        value = bench_ret[horizon]
        shown = _MISSING if pd.isna(value) else f"{value:+.1%}"
        parts.append(f"{shown} ({label})")
    return "Nifty 500 itself: " + "  ·  ".join(parts)
