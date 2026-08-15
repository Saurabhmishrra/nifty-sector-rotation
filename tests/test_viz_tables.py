import pandas as pd

from viz import tables


def _snap():
    return pd.DataFrame(
        {"ratio_short": [101.0], "ratio_medium": [102.0], "ratio_long": [103.0],
         "mom_medium": [101.0], "quadrant_medium": ["Leading"],
         "direction": ["accelerating"], "mixed": [False]},
        index=["IT"])


def _scored():
    return pd.DataFrame(
        {"composite": [0.8], "ratio_vs_sector": [102.0], "mom_vs_sector": [101.0],
         "ratio_vs_market": [103.0], "cmf": [0.25], "deliv_trend": [1.5],
         "flag": ["CONFIRMED"], "score_mode": ["cmf+delivery"],
         "as_of": [pd.Timestamp("2026-08-14")],
         "delivery_as_of": [pd.Timestamp("2026-08-14")],
         "rationale": ["RS 100% | Mom 100%"]},
        index=["INFY"])


def test_sector_table_uses_plain_quadrant_names():
    frame, config = tables.sector_table(_snap())
    assert frame.loc["IT", "What it's doing"] == "AHEAD & SPEEDING UP"
    assert set(config) <= set(frame.columns)


def test_sector_table_keeps_the_ranking_number_for_the_bar():
    frame, config = tables.sector_table(_snap())
    assert frame.loc["IT", "Strength"] == 102.0


def test_mixed_becomes_a_worded_column():
    snap = _snap()
    snap.loc["IT", "mixed"] = True
    frame, _ = tables.sector_table(snap)
    assert "Mixed" in frame.loc["IT", "Agreement"]


def test_stock_table_columns_are_worded():
    frame, config = tables.stock_table(_scored())
    for column in ("Score", "Vs sector", "Vs market", "Money flow", "Why"):
        assert column in frame.columns
    assert set(config) <= set(frame.columns)


def test_stock_table_survives_an_empty_frame():
    empty = _scored().iloc[0:0]
    frame, config = tables.stock_table(empty)
    assert frame.empty
    assert isinstance(config, dict)


def test_sector_table_survives_an_empty_frame():
    frame, config = tables.sector_table(_snap().iloc[0:0])
    assert frame.empty
    assert isinstance(config, dict)
