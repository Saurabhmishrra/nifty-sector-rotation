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
         "rs_rank": [1.0], "mom_rank": [1.0], "mf_rank": [1.0],
         "as_of": [pd.Timestamp("2026-08-14")],
         "delivery_as_of": [pd.Timestamp("2026-08-14")],
         "rationale": ["RS 100% | Mom 100%"]},
        index=["INFY"])


def test_sector_table_uses_plain_quadrant_and_sector_names():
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


def test_stock_table_leads_with_plain_words_not_z_scores():
    """The dashboard was printing its own machinery: "Vs sector 103.28" is a
    z-score rescaled around 100, while the percentile rank that says the same
    thing readably was computed and thrown away."""
    frame = tables.stock_table(_scored())
    assert list(frame.columns) == ["Score", "Strength in sector", "Momentum",
                                   "Money flow"]
    assert frame.loc["INFY", "Strength in sector"] == "Strongest in sector"
    assert frame.loc["INFY", "Money flow"] == "Buying confirmed"
    # no raw value leaks into the default view
    assert "103" not in frame.to_string()


def test_raw_toggle_adds_the_underlying_numbers():
    frame = tables.stock_table(_scored(), raw=True)
    for column in ("RS vs sector", "Mom vs sector", "RS vs market", "CMF",
                   "Delivery pp"):
        assert column in frame.columns
    assert frame.loc["INFY", "RS vs sector"] == 102.0


def test_theme_stock_table_does_not_call_a_theme_a_sector():
    frame = tables.stock_table(_scored(), raw=True, index_noun="theme")
    assert "Strength in theme" in frame
    assert frame.loc["INFY", "Strength in theme"] == "Strongest in theme"
    assert {"RS vs theme", "Mom vs theme"} <= set(frame)
    config = tables.stock_column_config(frame, index_noun="theme")
    assert "same theme" in config["Strength in theme"]["help"]


def test_the_why_column_is_gone():
    """It repeated every other column back at the reader and ended with
    mode=cmf+delivery, an internal detail that should never reach a user."""
    assert "Why" not in tables.stock_table(_scored()).columns
    assert "Why" not in tables.stock_table(_scored(), raw=True).columns


def test_score_bar_is_green_not_red():
    """ProgressColumn defaults to red; a 0.95 top pick drawn in red reads as a
    loss and contradicts the page's rule that red means behind the market."""
    from viz.theme import PALETTE
    frame = tables.stock_table(_scored())
    config = tables.stock_column_config(frame)
    assert config["Score"]["type_config"]["color"] == PALETTE["leading"]


def test_plain_columns_carry_help_text():
    frame = tables.stock_table(_scored())
    config = tables.stock_column_config(frame)
    assert config["Strength in sector"]["help"]


def test_stock_table_survives_an_empty_frame():
    empty = _scored().iloc[0:0]
    frame = tables.stock_table(empty)
    assert frame.empty
    assert list(frame.columns) == ["Score", "Strength in sector", "Momentum",
                                   "Money flow"]
    tables.stock_column_config(frame)   # must not raise


def test_sector_table_survives_an_empty_frame():
    frame, config = tables.sector_table(_snap().iloc[0:0])
    assert frame.empty
    assert isinstance(config, dict)
