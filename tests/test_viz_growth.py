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


# --- the leaders column ------------------------------------------------------

_LEADERS = {"IT": [("COFORGE", 0.37), ("OFSS", 0.26)],
            "METAL": [("WELCORP", 0.38)]}


def test_leaders_join_on_the_sector_key_not_the_display_name():
    """Leaders arrive keyed 'CONSUMER_DUR'; the table's index is renamed to
    'Consumer Durables'. Joining after the rename silently matches nothing."""
    excess = pd.DataFrame({"3M": [0.09]}, index=["CONSUMER_DUR"])
    table = vg.growth_table(
        excess, leaders={"CONSUMER_DUR": [("DIXON", 0.24)]}, leaders_horizon="3M")
    assert table.index.tolist() == ["Consumer Durables"]
    assert table.loc["Consumer Durables",
                     "Best vs market (3 months)"] == "DIXON +24%"


def test_leaders_column_carries_name_and_number_together():
    table = vg.growth_table(_excess(), leaders=_LEADERS, leaders_horizon="3M")
    assert table.loc["IT", "Best vs market (3 months)"] == "COFORGE +37%, OFSS +26%"


def test_a_sector_with_no_leaders_shows_an_em_dash():
    table = vg.growth_table(_excess(), leaders=_LEADERS, leaders_horizon="3M")
    assert table.loc["FMCG", "Best vs market (3 months)"] == "—"


def test_no_leaders_means_no_column_at_all():
    table = vg.growth_table(_excess())
    assert list(table.columns) == ["1 month", "3 months", "6 months", "12 months"]


def test_styler_does_not_try_to_percent_format_the_text_column():
    """`f"{v:+.1%}"` and `value > 0` both raise on a string, so the numeric
    formatting and the green/red rule must be scoped to the horizon columns."""
    table = vg.growth_table(_excess(), leaders=_LEADERS, leaders_horizon="3M")
    html = vg.style_growth(table).to_html()
    assert "COFORGE +37%, OFSS +26%" in html
    assert "+6.0%" in html


def test_horizon_columns_are_pinned_small_so_they_stop_being_stretched():
    table = vg.growth_table(_excess(), leaders=_LEADERS, leaders_horizon="3M")
    config = vg.growth_column_config(table, "3M")
    assert all(config[label]["width"] == "small"
               for label in ["1 month", "3 months", "6 months", "12 months"])
    assert config["Best vs market (3 months)"]["width"] == "large"


def test_the_sector_column_is_wide_enough_for_the_longest_name():
    """'Consumer Durables' and 'Financial Services' both truncated mid-word
    once the horizons stopped taking equal shares."""
    config = vg.growth_column_config(vg.growth_table(_excess()))
    assert config["_index"]["width"] == "medium"
    assert config["_index"]["label"] == "Sector"


def test_no_leaders_means_no_leaders_column_config():
    config = vg.growth_column_config(vg.growth_table(_excess()))
    assert not any("Best vs market" in key for key in config)
