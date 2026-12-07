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
    # Fixtures here are deliberately tiny; the truncation floor is a
    # plausibility check on real payloads, so tests opt into it explicitly.
    monkeypatch.setattr(nse, "MIN_BHAV_ROWS", 0)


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


def test_constituents_reject_blank_invalid_and_duplicate_symbols():
    blank = b"Company Name,Symbol\nBad,\n"
    with pytest.raises(ValueError, match="blank"):
        nse._constituents_from_bytes(blank)
    invalid = b"Company Name,Symbol\nBad,<script>\n"
    with pytest.raises(ValueError, match="invalid"):
        nse._constituents_from_bytes(invalid)
    duplicate = b"Company Name,Symbol\nOne,INFY\nTwo,INFY\n"
    with pytest.raises(ValueError, match="duplicate"):
        nse._constituents_from_bytes(duplicate)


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


def test_defence_constituents_fall_back_to_the_official_download(monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        if "nsearchives" in url:
            raise nse.RateLimited("regional block")
        return INDEX_CSV

    symbols = nse.sector_constituents("DEFENCE", getter=fake_get)

    assert symbols == ["COFORGE", "HCLTECH", "INFY"]
    assert len(calls) == 2
    assert calls[1].endswith("/ind_niftyindiadefence_list.csv")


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


def test_invalid_cached_index_file_is_quarantined_and_repaired():
    target = pd.Timestamp("2026-08-10")
    name = "ind_close_all_10082026.csv"
    nse.INDEX_CLOSE_DIR.mkdir(parents=True, exist_ok=True)
    bad = _index_close_csv(target).replace(b"Nifty 500,10-08-2026,100,102,99,101",
                                           b"Nifty 500,10-08-2026,x,102,99,101")
    (nse.INDEX_CLOSE_DIR / name).write_bytes(bad)
    calls = []

    def getter(url):
        calls.append(url)
        return _index_close_csv(target)

    panel = nse.index_close_panel(
        ["^CRSLDX", "NIFTY_HEALTHCARE.NS"], days=1, getter=getter, today=target)
    assert calls
    assert (nse.INDEX_CLOSE_DIR / "quarantine" / name).exists()
    assert panel.loc[target, "^CRSLDX"] == pytest.approx(101.0)


def test_fetched_index_payload_missing_a_requested_index_is_not_cached():
    target = pd.Timestamp("2026-08-10")
    truncated = ("Index Name,Index Date,Open Index Value,High Index Value,"
                 "Low Index Value,Closing Index Value\n"
                 "Nifty 500,10-08-2026,100,102,99,101\n").encode()
    panel = nse.index_close_panel(
        ["^CRSLDX", "NIFTY_HEALTHCARE.NS"], days=1,
        getter=lambda url: truncated, today=target)
    assert panel.empty
    assert not (nse.INDEX_CLOSE_DIR / "ind_close_all_10082026.csv").exists()


def test_unrelated_blank_index_rows_do_not_poison_requested_rows():
    payload = (_index_close_csv("2026-08-10")
               + b"Unrelated Index,10-08-2026,,,,\n")
    _, frame = nse._parse_index_close(payload)
    nse._validate_index_rows(frame, ["^CRSLDX", "NIFTY_HEALTHCARE.NS"])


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


# --- review finding 3a: validate a bhavcopy before trusting or caching it ---

def _bhav(rows, date="10-Aug-2026"):
    head = ("SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, "
            "LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, "
            "TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER\n")
    return (head + "".join(rows)).encode()


def _eq(sym, date="10-Aug-2026", o=100, h=110, lo=90, c=105, deliv=50.0):
    return (f"{sym}, EQ, {date}, 99, {o}, {h}, {lo}, {c}, {c}, 100, "
            f"1000, 10.0, 50, 500, {deliv}\n")


def test_missing_required_column_is_rejected():
    bad = b"SYMBOL, SERIES, DATE1\nX, EQ, 10-Aug-2026\n"
    with pytest.raises(ValueError, match="column"):
        nse._parse_bhav_frame(bad)


def test_non_numeric_ohlcv_is_rejected_instead_of_becoming_nan():
    payload = _bhav([_eq("AAA").replace(", 100, 110,", ", x, 110,")])
    with pytest.raises(ValueError, match="numeric"):
        nse._parse_bhav_frame(payload)


def test_more_than_one_session_in_one_file_is_rejected():
    payload = _bhav([_eq("AAA"), _eq("BBB", date="11-Aug-2026")])
    with pytest.raises(ValueError, match="session"):
        nse._parse_bhav_frame(payload)


def test_duplicate_symbol_is_rejected():
    payload = _bhav([_eq("AAA"), _eq("AAA")])
    with pytest.raises(ValueError, match="duplicate"):
        nse._parse_bhav_frame(payload)


def test_delivery_percentage_out_of_bounds_is_rejected():
    payload = _bhav([_eq("AAA", deliv=180.0), _eq("BBB")])
    with pytest.raises(ValueError, match="DELIV_PER"):
        nse._parse_bhav_frame(payload)


def test_impossible_ohlc_is_rejected():
    payload = _bhav([_eq("AAA", o=100, h=90, lo=95, c=99), _eq("BBB")])
    with pytest.raises(ValueError, match="OHLC"):
        nse._parse_bhav_frame(payload)


def test_a_valid_payload_still_parses():
    date, frame = nse._parse_bhav_frame(_bhav([_eq("AAA"), _eq("BBB")]))
    assert date == pd.Timestamp("2026-08-10")
    assert list(frame.index) == ["AAA", "BBB"]


def test_truncated_payload_is_not_cached(monkeypatch):
    """A correctly dated but truncated file must not become a ranking cohort."""
    monkeypatch.setattr(nse, "MIN_BHAV_ROWS", 500)
    payload = _bhav([_eq("AAA"), _eq("BBB")])          # only 2 rows
    panel = nse.delivery_panel(days=1, getter=lambda url: payload,
                               today=pd.Timestamp("2026-08-10"))
    assert panel.empty
    assert not (nse.BHAV_DIR / "sec_bhavdata_full_10082026.csv").exists()


# --- review finding 4: quarantine poisoned caches instead of skipping forever ---

def test_mismatched_cached_file_is_quarantined_and_repaired():
    """The workspace contained sec_bhavdata_full_26062026.csv holding 25-Jun
    data with no marker, so 26-Jun was skipped on every future run."""
    nse.BHAV_DIR.mkdir(parents=True, exist_ok=True)
    target = pd.Timestamp("2026-08-10")
    name = "sec_bhavdata_full_10082026.csv"
    (nse.BHAV_DIR / name).write_bytes(_bhav([_eq("AAA", date="09-Aug-2026"),
                                             _eq("BBB", date="09-Aug-2026")]))
    good = _bhav([_eq("AAA"), _eq("BBB")])
    calls = []

    def fake_get(url):
        calls.append(url)
        return good

    panel = nse.delivery_panel(days=1, getter=fake_get, today=target)
    assert calls, "a mismatched cache must trigger a repair fetch"
    assert (nse.BHAV_DIR / "quarantine" / name).exists()
    assert not panel.empty and panel.index[-1] == target


def test_quarantined_file_is_not_re_read_as_valid():
    nse.BHAV_DIR.mkdir(parents=True, exist_ok=True)
    target = pd.Timestamp("2026-08-10")
    name = "sec_bhavdata_full_10082026.csv"
    (nse.BHAV_DIR / name).write_bytes(_bhav([_eq("AAA", date="09-Aug-2026")]))

    def refuse(url):
        raise nse.NotFound(url)

    panel = nse.delivery_panel(days=1, getter=refuse, today=target)
    assert panel.empty                              # not served as 10-Aug
    assert (nse.BHAV_DIR / f"{name}.missing").exists()


def test_failed_refresh_keeps_a_valid_bhav_cache():
    target = pd.Timestamp("2026-08-10")
    name = "sec_bhavdata_full_10082026.csv"
    nse.BHAV_DIR.mkdir(parents=True, exist_ok=True)
    good = _bhav([_eq("AAA"), _eq("BBB")])
    (nse.BHAV_DIR / name).write_bytes(good)
    wrong_date = _bhav([_eq("AAA", date="09-Aug-2026")])

    panel = nse.delivery_panel(
        days=1, refresh_today=True, getter=lambda url: wrong_date,
        today=target)

    assert panel.index[-1] == target
    assert (nse.BHAV_DIR / name).read_bytes() == good
    assert not (nse.BHAV_DIR / f"{name}.missing").exists()


def test_failed_refresh_keeps_a_valid_index_cache():
    target = pd.Timestamp("2026-08-10")
    name = "ind_close_all_10082026.csv"
    nse.INDEX_CLOSE_DIR.mkdir(parents=True, exist_ok=True)
    good = _index_close_csv(target)
    (nse.INDEX_CLOSE_DIR / name).write_bytes(good)

    panel = nse.index_close_panel(
        ["^CRSLDX", "NIFTY_HEALTHCARE.NS"], days=1, refresh=True,
        getter=lambda url: _index_close_csv("2026-08-09"), today=target)

    assert panel.loc[target, "^CRSLDX"] == pytest.approx(101.0)
    assert (nse.INDEX_CLOSE_DIR / name).read_bytes() == good
    assert not (nse.INDEX_CLOSE_DIR / f"{name}.missing").exists()


# --- review finding 6: a block must not be confused with absence ---

class _Resp:
    def __init__(self, status, headers=None, content=b"ok"):
        self.status_code = status
        self.headers = headers or {}
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"{self.status_code}")


def test_rate_limit_raises_its_own_error_not_notfound(monkeypatch):
    import requests
    monkeypatch.setattr(nse, "RATE_LIMIT_RETRIES", 1)
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(429))
    with pytest.raises(nse.RateLimited):
        nse.http_get("https://example.test/x.csv")


def test_forbidden_is_a_rate_limit_not_a_missing_file(monkeypatch):
    import requests
    monkeypatch.setattr(nse, "RATE_LIMIT_RETRIES", 1)
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(403))
    with pytest.raises(nse.RateLimited):
        nse.http_get("https://example.test/x.csv")


def test_404_is_still_notfound(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(404))
    with pytest.raises(nse.NotFound):
        nse.http_get("https://example.test/x.csv")


def test_retry_after_is_honoured(monkeypatch):
    import requests
    slept = []
    monkeypatch.setattr(nse.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setattr(nse, "RATE_LIMIT_RETRIES", 2)
    monkeypatch.setattr(requests, "get",
                        lambda *a, **k: _Resp(429, {"Retry-After": "7"}))
    with pytest.raises(nse.RateLimited):
        nse.http_get("https://example.test/x.csv")
    assert any(s >= 7 for s in slept), f"Retry-After ignored: {slept}"


def test_rate_limited_marker_is_not_written_so_the_day_retries(monkeypatch):
    """A block is temporary. Writing a .missing marker would record the
    session as a holiday and stop retrying it."""
    def blocked(url):
        raise nse.RateLimited(url)

    target = pd.Timestamp("2026-08-10")
    # The block propagates so the caller can fall back to its cache and say
    # so; what must NOT happen is a .missing marker recording the session as
    # a holiday, which would stop the day ever being retried.
    with pytest.raises(nse.RateLimited):
        nse.delivery_panel(days=1, getter=blocked, today=target)
    assert not (nse.BHAV_DIR / "sec_bhavdata_full_10082026.csv.missing").exists()
