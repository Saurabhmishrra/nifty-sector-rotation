import pandas as pd
import pytest

from data_layer import yahoo


def _frame(n=5, start="2024-01-02"):
    idx = pd.bdate_range(start, periods=n)
    return pd.DataFrame(
        {"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 100},
        index=idx,
    )


@pytest.fixture(autouse=True)
def _tmp_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(yahoo, "OHLC_DIR", tmp_path)
    monkeypatch.setattr(yahoo, "YAHOO_RETRY_SLEEP", 0)


def test_cache_path_sanitizes():
    assert yahoo.cache_path("^CNXIT").name == "_CNXIT.csv"
    assert yahoo.cache_path("M&M.NS").name == "M_M.NS.csv"


def test_load_fetches_once_then_uses_cache():
    calls = []

    def fake_fetch(symbol):
        calls.append(symbol)
        return _frame()

    df1 = yahoo.load_ohlc("TEST.NS", fetcher=fake_fetch)
    df2 = yahoo.load_ohlc("TEST.NS", fetcher=fake_fetch)
    assert len(calls) == 1
    pd.testing.assert_frame_equal(df1, df2)
    assert list(df1.columns) == ["open", "high", "low", "close", "volume"]


def test_refresh_forces_refetch():
    calls = []

    def fake_fetch(symbol):
        calls.append(symbol)
        return _frame()

    yahoo.load_ohlc("TEST.NS", fetcher=fake_fetch)
    yahoo.load_ohlc("TEST.NS", refresh=True, fetcher=fake_fetch)
    assert len(calls) == 2


def test_empty_fetch_raises():
    def fake_fetch(symbol):
        return pd.DataFrame()

    with pytest.raises(yahoo.NoData):
        yahoo.load_ohlc("DEAD.NS", fetcher=fake_fetch)


def test_close_panel_drops_failures(capsys):
    def fake_loader(symbol, *, refresh=False):
        if symbol == "DEAD.NS":
            raise yahoo.NoData(symbol)
        return _frame()

    panel = yahoo.close_panel(["GOOD.NS", "DEAD.NS"], loader=fake_loader)
    assert list(panel.columns) == ["GOOD.NS"]
    assert "DEAD.NS" in capsys.readouterr().out


def test_split_adjusts_prices_without_dividend_adjustment():
    idx = pd.bdate_range("2024-01-01", periods=3)
    raw = pd.DataFrame({
        "Open": [100.0, 50.0, 51.0], "High": [102.0, 52.0, 53.0],
        "Low": [98.0, 49.0, 50.0], "Close": [100.0, 50.0, 52.0],
        "Volume": [1000, 2000, 2100], "Dividends": [0.0, 0.0, 5.0],
        "Stock Splits": [0.0, 2.0, 0.0],
    }, index=idx)
    out = yahoo.split_adjust_prices(raw)
    assert list(out["close"]) == pytest.approx([50.0, 50.0, 52.0])
    assert list(out["raw_close"]) == [100.0, 50.0, 52.0]


def test_failed_refresh_uses_valid_existing_cache():
    yahoo.load_ohlc("TEST.NS", fetcher=lambda symbol: _frame())

    def broken(symbol):
        raise TimeoutError("provider timeout")

    out = yahoo.load_ohlc("TEST.NS", refresh=True, fetcher=broken)
    pd.testing.assert_frame_equal(out, _frame(), check_freq=False)
