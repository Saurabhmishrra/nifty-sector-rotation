import numpy as np
import pandas as pd
import pytest

from engine import moneyflow


def _ohlc(rows):
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])
    df.index = pd.bdate_range("2024-01-02", periods=len(df))
    return df


def test_cmf_hand_computed():
    df = _ohlc([
        [9, 10, 8, 9, 100],     # mfm = ((9-8)-(10-9))/2 = 0
        [10, 12, 9, 12, 200],   # mfm = ((12-9)-(12-12))/3 = 1
    ])
    cmf = moneyflow.chaikin_money_flow(df, period=2)
    assert np.isnan(cmf.iloc[0])
    assert cmf.iloc[1] == pytest.approx(200.0 / 300.0)


def test_cmf_flat_bar_no_division_error():
    df = _ohlc([[10, 10, 10, 10, 100]] * 3)
    cmf = moneyflow.chaikin_money_flow(df, period=2)
    assert (cmf.dropna() == 0.0).all()


def test_delivery_trend():
    s = pd.Series([30.0] * 20 + [40.0] * 5)
    # last5 = 40 ; last20 = (15*30 + 5*40)/20 = 32.5
    assert moneyflow.delivery_trend(s, short=5, long=20) == pytest.approx(7.5)


def test_delivery_trend_insufficient_data():
    assert np.isnan(moneyflow.delivery_trend(pd.Series([50.0] * 10), short=5, long=20))


def test_confirmation_flag():
    assert moneyflow.confirmation_flag(0.1, 2.0) == "CONFIRMED"
    assert moneyflow.confirmation_flag(-0.1, 2.0) == "PARTIAL"
    assert moneyflow.confirmation_flag(0.1, -2.0) == "PARTIAL"
    assert moneyflow.confirmation_flag(-0.1, -2.0) == "WEAK"
    assert moneyflow.confirmation_flag(0.1, float("nan")) == "N/A"


def test_adtv():
    df = _ohlc([[10, 10, 10, 10, 1000]] * 25)
    assert moneyflow.adtv(df, window=20) == pytest.approx(10 * 1000)
