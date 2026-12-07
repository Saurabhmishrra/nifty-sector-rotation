"""Table shaping: worded columns, plain by default.

The dashboard used to print its own internals — a z-score rescaled around 100
under the heading "Vs sector", a raw CMF value, and a "Why" column that
repeated every other column back at the reader and ended with
``mode=cmf+delivery``. These build the plain view first and keep the raw
values behind an explicit toggle.
"""
from __future__ import annotations

import pandas as pd

from viz import copy as C
from viz.theme import PALETTE

def sector_table(snap: pd.DataFrame, rank_window: str = "medium",
                 *, index_label: str = "Sector"):
    if snap.empty:
        return pd.DataFrame(), {}
    frame = pd.DataFrame(index=[C.sector_name(k) for k in snap.index])
    frame.index.name = index_label
    frame["What it's doing"] = [C.quadrant_copy(q).plain
                                for q in snap[f"quadrant_{rank_window}"]]
    frame["Strength"] = snap[f"ratio_{rank_window}"].round(2).to_numpy()
    frame["Momentum"] = snap[f"mom_{rank_window}"].round(2).to_numpy()
    frame["Agreement"] = ["Mixed — treat as noise" if bool(m) else "Agrees"
                          for m in snap["mixed"].fillna(False)]
    lo = float(min(frame["Strength"].min(), 98.0))
    hi = float(max(frame["Strength"].max(), 102.0))
    import streamlit as st
    config = {
        "Strength": st.column_config.ProgressColumn(
            "Strength", help="100 = its recent relative-strength norm",
            format="%.2f", min_value=lo, max_value=hi),
    }
    return frame, config


def stock_table(scored: pd.DataFrame, *, raw: bool = False,
                index_noun: str = "sector") -> pd.DataFrame:
    """Plain-English view of a drill result.

    Percentile ranks are already computed, so the readable number is the one
    that gets shown; the z-score it came from is an implementation detail.
    """
    strength_column = f"Strength in {index_noun}"
    plain_columns = ["Score", strength_column, "Momentum", "Money flow"]
    raw_columns = [f"RS vs {index_noun}", f"Mom vs {index_noun}",
                   "RS vs market", "CMF", "Delivery pp"]
    columns = plain_columns + (raw_columns if raw else [])
    if scored.empty:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(index=scored.index)
    frame.index.name = "Stock"
    frame["Score"] = scored["composite"].round(3)
    frame[strength_column] = [C.rank_phrase(r, index_noun)
                              for r in scored["rs_rank"]]
    frame["Momentum"] = [C.rank_phrase(r) for r in scored["mom_rank"]]
    frame["Money flow"] = [C.moneyflow_phrase(f) for f in scored["flag"]]
    if raw:
        frame[f"RS vs {index_noun}"] = scored["ratio_vs_sector"].round(2)
        frame[f"Mom vs {index_noun}"] = scored["mom_vs_sector"].round(2)
        frame["RS vs market"] = scored["ratio_vs_market"].round(2)
        frame["CMF"] = scored["cmf"].round(3)
        frame["Delivery pp"] = scored["deliv_trend"].round(2)
    return frame


def stock_column_config(frame: pd.DataFrame, *,
                        index_noun: str = "sector") -> dict:
    """Native column config, not a pandas Styler.

    A Styler renders the whole table on its own light ground — Streamlit
    honours cell styles but ignores `set_table_styles`, so a styled table
    turns white on a near-black page. ProgressColumn takes a `color`, which
    is all the Styler was needed for: the default bar is red, and a 0.95 top
    pick drawn in red reads as a loss and contradicts the page's own rule
    that red means behind the market.
    """
    import streamlit as st
    config = {
        "Score": st.column_config.ProgressColumn(
            "Score", help=C.STOCK_TABLE_HELP["Score"], format="%.3f",
            min_value=0.0, max_value=1.0, color=PALETTE["leading"]),
    }
    strength_column = f"Strength in {index_noun}"
    for column in (strength_column, "Momentum", "Money flow"):
        if column in frame.columns:
            help_text = (C.for_noun(
                C.STOCK_TABLE_HELP["Strength in sector"], index_noun)
                if column == strength_column else C.STOCK_TABLE_HELP.get(column))
            config[column] = st.column_config.TextColumn(
                column, help=help_text)
    return config
