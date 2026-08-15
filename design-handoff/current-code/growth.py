"""The growth strip: plain excess returns, worded and coloured.

Context, not signal — so it carries no quadrant vocabulary at all. Green
still means ahead of the market and red behind, the same rule the map uses.
"""
from __future__ import annotations

import pandas as pd

from viz import copy as C
from viz.theme import PALETTE

_MISSING = "—"


def growth_table(excess: pd.DataFrame, sort_by: str = "3M") -> pd.DataFrame:
    if excess.empty:
        return pd.DataFrame(columns=list(C.HORIZON_LABELS.values()))
    ordered = [h for h in C.HORIZON_LABELS if h in excess.columns]
    table = excess[ordered].rename(columns=C.HORIZON_LABELS)
    table.index = [C.sector_name(k) for k in table.index]
    table.index.name = "Sector"
    key = C.HORIZON_LABELS.get(sort_by, sort_by)
    if key in table.columns:
        table = table.sort_values(key, ascending=False, na_position="last")
    return table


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
    """
    return (frame.style
            .format(lambda v: _MISSING if pd.isna(v) else f"{v:+.1%}")
            .map(_colour))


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
