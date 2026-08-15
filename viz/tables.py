"""Table shaping: worded columns and Streamlit column configs."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from viz import copy as C


def sector_table(snap: pd.DataFrame, rank_window: str = "medium"):
    if snap.empty:
        return pd.DataFrame(), {}
    frame = pd.DataFrame(index=snap.index)
    frame["What it's doing"] = [C.quadrant_copy(q).plain
                                for q in snap[f"quadrant_{rank_window}"]]
    frame["Strength"] = snap[f"ratio_{rank_window}"].round(2)
    frame["Momentum"] = snap[f"mom_{rank_window}"].round(2)
    frame["10-day"] = snap["ratio_short"].round(2)
    frame["63-day"] = snap["ratio_long"].round(2)
    frame["Agreement"] = ["Mixed — treat as noise" if bool(m) else "Agrees"
                          for m in snap["mixed"].fillna(False)]
    lo = float(min(frame["Strength"].min(), 98.0))
    hi = float(max(frame["Strength"].max(), 102.0))
    config = {
        "Strength": st.column_config.ProgressColumn(
            "Strength", help="100 = moving with the market",
            format="%.2f", min_value=lo, max_value=hi),
    }
    return frame, config


def stock_table(scored: pd.DataFrame):
    columns = ["Score", "Vs sector", "Momentum", "Vs market", "Money flow",
               "Delivery", "Confirmation", "Why"]
    if scored.empty:
        return pd.DataFrame(columns=columns), {}
    frame = pd.DataFrame(index=scored.index)
    frame["Score"] = scored["composite"].round(3)
    frame["Vs sector"] = scored["ratio_vs_sector"].round(2)
    frame["Momentum"] = scored["mom_vs_sector"].round(2)
    frame["Vs market"] = scored["ratio_vs_market"].round(2)
    frame["Money flow"] = scored["cmf"].round(3)
    frame["Delivery"] = scored["deliv_trend"].round(2)
    frame["Confirmation"] = scored["flag"]
    frame["Why"] = scored["rationale"]
    config = {
        "Score": st.column_config.ProgressColumn(
            "Score", help="Blend of relative strength, momentum and money flow",
            format="%.3f", min_value=0.0, max_value=1.0),
    }
    return frame, config
