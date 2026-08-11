import os
import time

import pandas as pd
import pytest

from data_layer import nse

INDEX_CSV = b"""Company Name,Industry,Symbol,Series,ISIN Code
Coforge Ltd.,Information Technology,COFORGE,EQ,INE591G01025
HCL Technologies Ltd.,Information Technology,HCLTECH,EQ,INE860A01027
Infosys Ltd.,Information Technology,INFY,EQ,INE009A01021
"""

# real format: note the leading spaces after every comma
BHAV_CSV = b"""SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER
20MICRONS, EQ, 10-Aug-2026, 189.07, 190.01, 190.99, 187.22, 188.00, 188.53, 188.70, 68386, 129.04, 1783, 36394, 53.22
1018GS2026, GS, 10-Aug-2026, 104.53, 104.65, 104.65, 104.40, 104.40, 104.40, 104.58, 281, 0.29, 14, 281, 100.00
RELIANCE, EQ, 10-Aug-2026, 2900.00, 2910.00, 2950.00, 2895.00, 2940.00, 2941.10, 2930.00, 500000, 14655.00, 25000, 250000, 50.00
WEIRD, BE, 10-Aug-2026, 10, 10, 10, 10, 10, 10, 10, 100, 0.01, 5, 100, -
"""


@pytest.fixture(autouse=True)
def _tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(nse, "CONSTITUENTS_DIR", tmp_path / "constituents")
    monkeypatch.setattr(nse, "BHAV_DIR", tmp_path / "bhav")
    monkeypatch.setattr(nse, "FETCH_SLEEP", 0)


def test_constituents_parse_and_cache():
    calls = []

    def fake_get(url):
        calls.append(url)
        return INDEX_CSV

    syms = nse.sector_constituents("IT", getter=fake_get)
    assert syms == ["COFORGE", "HCLTECH", "INFY"]
    assert "ind_niftyitlist" in calls[0]
    nse.sector_constituents("IT", getter=fake_get)
    assert len(calls) == 1  # cached


def test_constituents_stale_cache_refetches():
    calls = []

    def fake_get(url):
        calls.append(url)
        return INDEX_CSV

    nse.sector_constituents("IT", getter=fake_get)
    path = nse.CONSTITUENTS_DIR / "ind_niftyitlist.csv"
    old = time.time() - 8 * 86400
    os.utime(path, (old, old))
    nse.sector_constituents("IT", getter=fake_get)
    assert len(calls) == 2


def test_yahoo_symbol():
    assert nse.yahoo_symbol("INFY") == "INFY.NS"
    assert nse.yahoo_symbol("M&M") == "M&M.NS"


def test_delivery_panel_parses_eq_only():
    def fake_get(url):
        return BHAV_CSV

    panel = nse.delivery_panel(days=3, getter=fake_get,
                               today=pd.Timestamp("2026-08-11"))
    assert set(panel.columns) == {"20MICRONS", "RELIANCE"}
    assert panel.iloc[-1]["RELIANCE"] == pytest.approx(50.0)


def test_delivery_panel_indexes_by_the_date_inside_the_file():
    """NSE sometimes serves a stale session at a given date's URL.

    Seen live: sec_bhavdata_full_26062026.csv contained 25-Jun-2026 data.
    Trusting the filename would file that session under the wrong date and
    double-count it, so rows are keyed by the DATE1 inside the payload.
    """
    def fake_get(url):
        return BHAV_CSV          # always reports 10-Aug-2026

    panel = nse.delivery_panel(days=3, getter=fake_get,
                               today=pd.Timestamp("2026-08-11"))
    assert list(panel.index) == [pd.Timestamp("2026-08-10")]
    assert panel.loc[pd.Timestamp("2026-08-10"), "RELIANCE"] == pytest.approx(50.0)


def test_delivery_panel_holiday_marker():
    calls = []

    def fake_get(url):
        calls.append(url)
        raise nse.NotFound(url)

    p1 = nse.delivery_panel(days=2, getter=fake_get,
                            today=pd.Timestamp("2026-08-11"))
    assert p1.empty
    n_first = len(calls)
    assert n_first == 2
    nse.delivery_panel(days=2, getter=fake_get,
                       today=pd.Timestamp("2026-08-11"))
    assert len(calls) == n_first  # markers prevent refetch
