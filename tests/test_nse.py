import os
import re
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
    monkeypatch.setattr(nse, "CONSTITUENTS_HISTORY_DIR",
                        tmp_path / "constituents" / "history")
    monkeypatch.setattr(nse, "BHAV_DIR", tmp_path / "bhav")
    monkeypatch.setattr(nse, "INDEX_CLOSE_DIR", tmp_path / "index_close")
    monkeypatch.setattr(nse, "FETCH_SLEEP", 0)
    monkeypatch.setattr(nse, "INDEX_FETCH_SLEEP", 0)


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


def test_recent_holiday_marker_is_retried_on_refresh():
    calls = []

    def missing(url):
        calls.append(url)
        raise nse.NotFound(url)

    nse.delivery_panel(days=2, getter=missing,
                       today=pd.Timestamp("2026-08-11"))
    first = len(calls)
    nse.delivery_panel(days=2, refresh_today=True, getter=missing,
                       today=pd.Timestamp("2026-08-11"))
    assert len(calls) == first * 2


def test_constituent_snapshots_are_point_in_time():
    newer = INDEX_CSV.replace(b"COFORGE", b"NEWCO  ")
    nse.sector_constituents("IT", getter=lambda url: INDEX_CSV,
                            today="2026-01-01")
    nse.sector_constituents("IT", refresh=True, getter=lambda url: newer,
                            today="2026-07-01")
    assert nse.sector_constituents_asof("IT", "2026-06-30")[0] == "COFORGE"
    assert nse.sector_constituents_asof("IT", "2026-07-02")[0] == "NEWCO"
    with pytest.raises(nse.NoConstituentSnapshot):
        nse.sector_constituents_asof("IT", "2025-12-31")


def _index_close_csv(date):
    stamp = pd.Timestamp(date).strftime("%d-%m-%Y")
    return ("Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\n"
            f"Nifty 500,{stamp},100,102,99,101\n"
            f"Nifty Healthcare Index,{stamp},200,203,198,202\n").encode()


def test_official_index_close_panel_restores_missing_yahoo_indices():
    def fake_get(url):
        ddmmyyyy = re.search(r"(\d{8})\.csv$", url).group(1)
        date = pd.to_datetime(ddmmyyyy, format="%d%m%Y")
        return _index_close_csv(date)

    symbols = ["^CRSLDX", "NIFTY_HEALTHCARE.NS"]
    panel = nse.index_close_panel(symbols, days=3, getter=fake_get,
                                  today="2026-08-11")
    assert list(panel.columns) == symbols
    assert len(panel) == 3
    assert panel.iloc[-1]["NIFTY_HEALTHCARE.NS"] == pytest.approx(202.0)


def test_equity_ohlc_reuses_bhavcopy_and_exposes_actual_turnover_price():
    frames = nse.equity_ohlc_panel(
        ["RELIANCE"], days=3, getter=lambda url: BHAV_CSV,
        today="2026-08-11")
    frame = frames["RELIANCE"]
    assert list(frame.index) == [pd.Timestamp("2026-08-10")]
    assert frame.iloc[0]["close"] == pytest.approx(2941.10)
    assert frame.iloc[0]["raw_close"] == pytest.approx(2941.10)
    assert frame.iloc[0]["volume"] == 500000


def test_bhav_prices_are_linked_across_obvious_split():
    idx = pd.bdate_range("2026-01-01", periods=3)
    frame = pd.DataFrame({
        "prev_close": [99.0, 50.0, 50.0],
        "open": [100.0, 50.0, 51.0], "high": [101.0, 51.0, 52.0],
        "low": [99.0, 49.0, 50.0], "close": [100.0, 50.0, 51.0],
        "volume": [100, 200, 210], "delivery_pct": [40.0, 41.0, 42.0],
    }, index=idx)
    out = nse._split_adjust_from_prev_close(frame)
    assert list(out["close"]) == pytest.approx([50.0, 50.0, 51.0])
    assert list(out["raw_close"]) == [100.0, 50.0, 51.0]
