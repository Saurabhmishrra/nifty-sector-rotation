import numpy as np
import pandas as pd

from viz import growth as vg


def _excess():
    return pd.DataFrame(
        {"1M": [0.02, -0.01, 0.005], "3M": [0.06, -0.03, np.nan],
         "6M": [0.09, -0.04, 0.01], "12M": [np.nan, np.nan, np.nan]},
        index=["IT", "METAL", "FMCG"])


def test_columns_are_worded_and_ordered():
    table = vg.growth_table(_excess())
    assert list(table.columns) == ["1 month", "3 months", "6 months", "12 months"]


def test_sorted_by_the_chosen_horizon_with_missing_last():
    table = vg.growth_table(_excess(), sort_by="3M")
    assert list(table.index) == ["IT", "Metals", "FMCG"]   # FMCG's 3M is NaN


def test_values_stay_fractions_for_the_formatter():
    table = vg.growth_table(_excess())
    assert table.loc["IT", "3 months"] == 0.06


def test_styler_renders_percentages_and_em_dash_for_missing():
    html = vg.style_growth(vg.growth_table(_excess())).to_html()
    assert "+6.0%" in html
    assert "—" in html          # the all-NaN 12M column


def test_market_caption_names_every_horizon_and_marks_missing():
    caption = vg.market_caption(
        pd.Series({"1M": 0.021, "3M": 0.054, "6M": 0.08, "12M": np.nan}))
    assert "+2.1%" in caption and "1 month" in caption
    assert "12 months" in caption and "—" in caption


def test_empty_frame_does_not_raise():
    table = vg.growth_table(pd.DataFrame(columns=["1M", "3M", "6M", "12M"]))
    assert table.empty
    assert vg.market_caption(pd.Series(dtype=float)) == ""
