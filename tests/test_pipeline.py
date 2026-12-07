import numpy as np
import pandas as pd
import pytest

import pipeline
from config import defaults
from data_layer import yahoo
from engine import growth


def _dates(n):
    return pd.bdate_range("2024-01-02", periods=n)


def _sector_panel(n=300):
    t = np.arange(n, dtype=float)
    bench = 100.0 * (1.001 ** t)
    data = {defaults.BENCHMARK_SYMBOL: bench}
    lead_sym = defaults.SECTORS["IT"][0]
    lag_sym = defaults.SECTORS["METAL"][0]
    data[lead_sym] = bench * (1 + 0.0001 * t**2)
    data[lag_sym] = bench * (1 - 0.0001 * t**2)
    return pd.DataFrame(data, index=_dates(n))


def test_sector_scan_ranks_and_labels():
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False)
    assert list(snap.index) == ["IT", "METAL"]
    assert snap.loc["IT", "quadrant_medium"] == "Leading"
    assert snap.loc["IT", "direction"] == "accelerating"
    assert snap.loc["METAL", "quadrant_medium"] == "Lagging"
    assert snap.loc["METAL", "direction"] == "decelerating"


def test_theme_scan_requests_and_ranks_only_the_theme_universe():
    n = 300
    idx = _dates(n)
    t = np.arange(n, dtype=float)
    benchmark = 100.0 * (1.0005 ** t)
    theme_symbols = [symbol for symbol, _ in defaults.THEMES.values()]
    panel = pd.DataFrame(
        {defaults.BENCHMARK_SYMBOL: benchmark,
         **{symbol: benchmark * (1.0 + 0.00001 * (i + 1) * t**2)
            for i, symbol in enumerate(theme_symbols)}},
        index=idx)
    requested = []

    def fake_panel(symbols, *, refresh=False):
        requested.append(symbols)
        return panel.loc[:, symbols]

    snap = pipeline.sector_scan(
        universe_key="themes", expected_session=idx[-1], panel_fn=fake_panel)

    assert set(snap.index) == set(defaults.THEMES)
    assert snap.attrs["universe_key"] == "themes"
    assert snap.attrs["coverage"] == snap.attrs["universe"] == 3
    assert requested == [[defaults.BENCHMARK_SYMBOL, *theme_symbols]]


def test_sector_scan_drops_indices_with_too_little_history(capsys):
    panel = _sector_panel()
    stub_sym = defaults.SECTORS["HEALTHCARE"][0]
    stub = pd.Series(np.nan, index=panel.index)
    stub.iloc[-1] = 100.0                    # Yahoo quote-only index: 1 row
    panel = panel.assign(**{stub_sym: stub})

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False)
    assert "HEALTHCARE" not in snap.index
    assert list(snap.index) == ["IT", "METAL"]
    assert "HEALTHCARE" in capsys.readouterr().out


def test_sector_drill_short_sector_history_returns_empty(capsys):
    n = 300
    idx = _dates(n)
    sector_sym = defaults.SECTORS["HEALTHCARE"][0]
    sector = pd.Series(np.nan, index=idx)
    sector.iloc[-1] = 100.0
    bench = pd.Series(100.0, index=idx)

    out = pipeline.sector_drill(
        "HEALTHCARE", include_delivery=False,
        panel_fn=lambda s, refresh=False: pd.DataFrame(
            {sector_sym: sector, defaults.BENCHMARK_SYMBOL: bench}),
        ohlc_fn=lambda sym, refresh=False: (_ for _ in ()).throw(AssertionError("no fetch")),
        constituents_fn=lambda sec, refresh=False: ["AAA"],
        delivery_fn=lambda **k: pd.DataFrame(),
    )
    assert out.empty
    assert "HEALTHCARE" in capsys.readouterr().out


def _stock_ohlc(closes, volume=1_000_000):
    df = pd.DataFrame({
        "open": closes, "high": closes * 1.01, "low": closes * 0.99,
        "close": closes, "volume": float(volume),
    })
    df.index = _dates(len(df))
    return df


def test_sector_drill_orders_and_filters():
    n = 300
    t = np.arange(n, dtype=float)
    sector = pd.Series(100.0 * (1.001 ** t), index=_dates(n))
    bench = pd.Series(100.0 * (1.0008 ** t), index=_dates(n))
    sector_sym = defaults.SECTORS["IT"][0]

    stocks = {
        "WINNER": sector * (1 + 0.0001 * t**2),
        "INLINE": sector * 1.0,
        "LOSER": sector * (1 - 0.0001 * t**2),
        "ILLIQ": sector * (1 + 0.00005 * t**2),
    }

    def fake_constituents_asof(sec, as_of):
        assert sec == "IT"
        assert pd.Timestamp(as_of) == _dates(n)[-1]
        return list(stocks)

    def fake_ohlc(symbol, *, refresh=False):
        base = symbol.removesuffix(".NS")
        vol = 10 if base == "ILLIQ" else 1_000_000
        return _stock_ohlc(stocks[base], volume=vol)

    def fake_panel(symbols, *, refresh=False):
        return pd.DataFrame({sector_sym: sector,
                             defaults.BENCHMARK_SYMBOL: bench})

    deliv = pd.DataFrame(
        {"WINNER": 30.0, "INLINE": 30.0, "LOSER": 30.0},
        index=_dates(n)[-25:],
    )
    deliv.loc[deliv.index[-5]:, "WINNER"] = 45.0

    def fake_delivery(**kwargs):
        return deliv

    out = pipeline.sector_drill(
        "IT", top=10, as_of=_dates(n)[-1], min_cohort=1,
        panel_fn=fake_panel, ohlc_fn=fake_ohlc,
        constituents_fn=lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("current membership must not be used")),
        constituents_asof_fn=fake_constituents_asof,
        delivery_fn=fake_delivery,
    )
    assert "ILLIQ" not in out.index          # liquidity floor
    assert out.index[0] == "WINNER"
    assert out.loc["WINNER", "ratio_vs_market"] > 100
    assert {"composite", "flag", "rationale"} <= set(out.columns)
    assert len(out) <= 10
    assert (out["as_of"] == _dates(n)[-1]).all()
    assert (out["delivery_as_of"] == _dates(n)[-1]).all()


def test_sector_drill_without_delivery():
    n = 300
    t = np.arange(n, dtype=float)
    sector = pd.Series(100.0 * (1.001 ** t), index=_dates(n))
    bench = pd.Series(100.0 * (1.0008 ** t), index=_dates(n))
    sector_sym = defaults.SECTORS["IT"][0]
    stocks = {"AAA": sector * (1 + 0.0001 * t**2),
              "BBB": sector * (1 - 0.0001 * t**2)}

    out = pipeline.sector_drill(
        "IT", include_delivery=False, min_cohort=1,
        panel_fn=lambda s, refresh=False: pd.DataFrame(
            {sector_sym: sector, defaults.BENCHMARK_SYMBOL: bench}),
        ohlc_fn=lambda sym, refresh=False: _stock_ohlc(stocks[sym.removesuffix(".NS")]),
        constituents_fn=lambda sec, refresh=False: list(stocks),
        delivery_fn=lambda **k: (_ for _ in ()).throw(AssertionError("must not fetch")),
    )
    assert (out["flag"] == "N/A").all()
    assert out.index[0] == "AAA"


def test_defence_theme_drills_through_the_shared_stock_engine():
    n = 300
    t = np.arange(n, dtype=float)
    idx = _dates(n)
    sector = pd.Series(100.0 * (1.001 ** t), index=idx)
    benchmark = pd.Series(100.0 * (1.0008 ** t), index=idx)
    sector_symbol = defaults.INDICES["DEFENCE"][0]
    stocks = {"BEL": sector * (1 + 0.0001 * t**2),
              "HAL": sector * (1 + 0.00005 * t**2)}

    out = pipeline.sector_drill(
        "DEFENCE", include_delivery=False, min_cohort=1,
        panel_fn=lambda symbols, refresh=False: pd.DataFrame(
            {sector_symbol: sector,
             defaults.BENCHMARK_SYMBOL: benchmark}),
        ohlc_fn=lambda symbol, refresh=False: _stock_ohlc(
            stocks[symbol.removesuffix(".NS")]),
        constituents_fn=lambda sector, refresh=False: (
            list(stocks) if sector == "DEFENCE" else []),
        delivery_fn=lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("delivery must not be fetched")))

    assert set(out.index) == {"BEL", "HAL"}
    assert out.index[0] == "BEL"


def test_sector_scan_rejects_stale_series():
    panel = _sector_panel()
    panel.loc[panel.index[-1], defaults.SECTORS["METAL"][0]] = np.nan

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    with pytest.raises(RuntimeError, match="incomplete sector coverage"):
        pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=True)

    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False)
    assert list(snap.index) == ["IT"]
    assert snap.attrs["as_of"] == panel.index[-1]


def test_sector_scan_rejects_a_recent_internal_gap():
    panel = _sector_panel()
    metal = defaults.SECTORS["METAL"][0]
    panel.loc[panel.index[-20], metal] = np.nan

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False,
                                expected_session=panel.index[-1])
    assert "METAL" not in snap.index
    assert "METAL" in snap.attrs["missing"]


def test_membership_snapshot_failure_is_reported_without_losing_price_scan():
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    def fake_membership(sector, *, refresh=False):
        if sector == "IT":
            raise TimeoutError("snapshot endpoint")
        return ["AAA"]

    snap = pipeline.sector_scan(
        panel_fn=fake_panel, strict_coverage=False, capture_membership=True,
        membership_fn=fake_membership)
    assert list(snap.index) == ["IT", "METAL"]
    assert snap.attrs["membership_snapshot_errors"] == ["IT"]


def test_sector_trails_one_frame_per_sector():
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    trails = pipeline.sector_trails(points=4, panel_fn=fake_panel)
    assert set(trails) == {"IT", "METAL"}
    for frame in trails.values():
        assert list(frame.columns) == ["ratio", "mom"]
        assert len(frame) <= 4


def test_sector_trails_skip_a_series_with_a_recent_session_gap():
    panel = _sector_panel()
    metal = defaults.SECTORS["METAL"][0]
    panel.loc[panel.index[-20], metal] = np.nan

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    trails = pipeline.sector_trails(points=4, panel_fn=fake_panel)
    assert "IT" in trails
    assert "METAL" not in trails


def test_refreshed_snapshot_and_trails_share_one_price_panel():
    """A Refresh data render cannot mix a fresh dot with a stale trail."""
    stale = _sector_panel()
    fresh = stale.copy()
    it = defaults.SECTORS["IT"][0]
    fresh.loc[fresh.index[-60]:, it] *= np.linspace(1.0, 1.4, 60)
    calls = []

    def staged_panel(symbols, *, refresh=False):
        calls.append(refresh)
        # Model the old failure exactly: the refresh call sees new prices, but
        # a second non-refresh read can still return an old cached panel.
        panel = fresh if len(calls) == 1 else stale
        return panel[[s for s in symbols if s in panel.columns]]

    snap, trails = pipeline.sector_snapshot_and_trails(
        window="medium", refresh=True, strict_coverage=False,
        expected_session=fresh.index[-1], panel_fn=staged_panel)

    assert calls == [True]
    endpoint = trails["IT"].iloc[-1]
    assert endpoint["ratio"] == pytest.approx(snap.loc["IT", "ratio_medium"])
    assert endpoint["mom"] == pytest.approx(snap.loc["IT", "mom_medium"])


def _growth_panel(n=300):
    """Multiplicative drift, unlike _sector_panel whose quadratic term turns
    prices negative at large t — fine for RRG z-scores, meaningless for the
    raw returns the growth strip computes."""
    idx = _dates(n)
    t = np.arange(n, dtype=float)
    bench = 100.0 * (1.0005 ** t)
    return pd.DataFrame({defaults.BENCHMARK_SYMBOL: bench,
                         defaults.SECTORS["IT"][0]: 100.0 * (1.0010 ** t),
                         defaults.SECTORS["METAL"][0]: 100.0 * (1.0002 ** t)},
                        index=idx)


def test_sector_growth_returns_excess_and_benchmark():
    panel = _growth_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    excess, bench_ret = pipeline.sector_growth(panel_fn=fake_panel)
    assert set(excess.index) == {"IT", "METAL"}
    assert list(excess.columns) == ["1M", "3M", "6M", "12M"]
    assert list(bench_ret.index) == ["1M", "3M", "6M", "12M"]
    # IT is the convex outperformer in this fixture, METAL the laggard
    assert excess.loc["IT", "3M"] > 0 > excess.loc["METAL", "3M"]


def test_sector_growth_without_benchmark_is_empty_not_a_crash():
    def no_bench(symbols, *, refresh=False):
        return pd.DataFrame()

    excess, bench_ret = pipeline.sector_growth(panel_fn=no_bench)
    assert excess.empty and bench_ret.empty


def test_drill_refuses_when_most_constituents_are_unpriced():
    """review finding 3: a truncated bhavcopy left a handful of names priced,
    and the survivors were ranked as if they were the sector."""
    n = 300
    t = np.arange(n, dtype=float)
    sector = pd.Series(100.0 * (1.001 ** t), index=_dates(n))
    bench = pd.Series(100.0 * (1.0008 ** t), index=_dates(n))
    sector_sym = defaults.SECTORS["IT"][0]
    priced = {"AAA": sector * 1.01, "BBB": sector * 0.99}
    roster = list(priced) + [f"MISSING{i}" for i in range(8)]   # 20% priced

    def fake_ohlc(symbol, *, refresh=False):
        base = symbol.removesuffix(".NS")
        if base not in priced:
            raise yahoo.NoData(symbol)
        return _stock_ohlc(priced[base])

    out = pipeline.sector_drill(
        "IT", include_delivery=False,
        panel_fn=lambda s, refresh=False: pd.DataFrame(
            {sector_sym: sector, defaults.BENCHMARK_SYMBOL: bench}),
        ohlc_fn=fake_ohlc,
        constituents_fn=lambda sec, refresh=False: roster,
        delivery_fn=lambda **k: pd.DataFrame())
    assert out.empty
    assert "coverage" in out.attrs["refused"]
    assert out.attrs["coverage"] < defaults.MIN_PRICED_COVERAGE


def test_drill_excludes_stock_with_a_gap_inside_the_rrg_window():
    n = 300
    t = np.arange(n, dtype=float)
    sector = pd.Series(100.0 * (1.001 ** t), index=_dates(n))
    bench = pd.Series(100.0 * (1.0008 ** t), index=_dates(n))
    sector_sym = defaults.SECTORS["IT"][0]
    names = ["A", "B", "C", "GAP"]
    frames = {name: _stock_ohlc(sector * (1 + 0.00001 * (i + 1) * t**2))
              for i, name in enumerate(names)}
    frames["GAP"].loc[frames["GAP"].index[-20], "close"] = np.nan

    out = pipeline.sector_drill(
        "IT", include_delivery=False, min_cohort=1,
        panel_fn=lambda s, refresh=False: pd.DataFrame(
            {sector_sym: sector, defaults.BENCHMARK_SYMBOL: bench}),
        ohlc_fn=lambda sym, refresh=False: frames[sym.removesuffix(".NS")],
        constituents_fn=lambda sec, refresh=False: names,
        delivery_fn=lambda **k: pd.DataFrame())
    assert "GAP" not in out.index
    assert set(out.index) == {"A", "B", "C"}


def test_scan_flags_a_uniformly_stale_market():
    """review finding 7: as_of is derived from the benchmark, so if every
    index is a session old they agree with each other and strict coverage
    passes. Freshness must be measured against a real market session."""
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    last = panel.index[-1]
    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False,
                                expected_session=last + pd.tseries.offsets.BDay(3))
    assert snap.attrs["benchmark_lag_bdays"] == 3
    assert snap.attrs["stale"] is True


def test_scan_is_not_stale_when_it_matches_the_expected_session():
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    snap = pipeline.sector_scan(panel_fn=fake_panel, strict_coverage=False,
                                expected_session=panel.index[-1])
    assert snap.attrs["benchmark_lag_bdays"] == 0
    assert snap.attrs["stale"] is False


# --- sector_leaders: which stocks carried each sector's excess return --------

def _leaders_fixture(n=120):
    """A benchmark plus four stocks: a star, a laggard, an illiquid rocket,
    and one shared between two sectors."""
    idx = _dates(n)
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.0005 ** t), index=idx)
    panel = pd.DataFrame({defaults.BENCHMARK_SYMBOL: bench})

    def ohlc(growth_rate, volume):
        close = 100.0 * (growth_rate ** t)
        return pd.DataFrame({"open": close, "high": close * 1.01,
                             "low": close * 0.99, "close": close,
                             "volume": np.full(n, volume)}, index=idx)

    big = defaults.LIQUIDITY_MIN_ADTV_INR * 10 / 100.0
    frames = {"STAR": ohlc(1.0030, big), "MID": ohlc(1.0010, big),
              "DOG": ohlc(1.0001, big), "SHARED": ohlc(1.0020, big),
              # rockets hardest, but nobody can trade it
              "TINY": ohlc(1.0090, 1.0)}
    members = {"IT": ["STAR", "MID", "DOG", "TINY"], "METAL": ["SHARED", "DOG"]}
    return panel, frames, members


def _leaders(**kwargs):
    panel, frames, members = _leaders_fixture()
    return pipeline.sector_leaders(
        panel_fn=lambda symbols, *, refresh=False: panel[
            [s for s in symbols if s in panel.columns]],
        ohlc_fn=lambda symbols, refresh_today=False: {
            s: frames[s] for s in symbols if s in frames},
        constituents_fn=lambda sector, *, refresh=False: members.get(sector, []),
        **kwargs)


def test_leaders_rank_by_excess_return_within_each_sector():
    out = _leaders(top=2)
    assert [name for name, _ in out["IT"]] == ["STAR", "MID"]
    assert [name for name, _ in out["METAL"]] == ["SHARED", "DOG"]


def test_leaders_apply_the_same_liquidity_floor_as_the_drill():
    """TINY has the largest return in IT by far. Showing a name the stock
    table would refuse to rank makes the two sections contradict each other."""
    out = _leaders(top=4)
    assert "TINY" not in [name for name, _ in out["IT"]]


def test_a_stock_in_two_sectors_is_credited_to_both():
    out = _leaders(top=3)
    assert "DOG" in [name for name, _ in out["IT"]]
    assert "DOG" in [name for name, _ in out["METAL"]]


def test_leaders_without_a_benchmark_are_empty_not_a_crash():
    assert pipeline.sector_leaders(
        panel_fn=lambda symbols, *, refresh=False: pd.DataFrame()) == {}


def test_leaders_reject_an_unknown_horizon():
    with pytest.raises(ValueError, match="unknown horizon"):
        _leaders(horizon="7M")


def test_leaders_horizon_default_matches_the_growth_tables_sort():
    """The column is only honest while it measures the stretch the table sorts
    on — otherwise a row's number and its names come from different windows."""
    assert defaults.LEADERS_HORIZON in growth.HORIZONS


def test_leaders_refuse_a_sector_with_truncated_price_coverage():
    panel, frames, members = _leaders_fixture()
    # Only half of IT's members survive. Ranking that remnant would turn a data
    # outage into a confident-looking "best" list.
    frames = {"STAR": frames["STAR"], "SHARED": frames["SHARED"],
              "DOG": frames["DOG"]}
    out = pipeline.sector_leaders(
        panel_fn=lambda symbols, *, refresh=False: panel[
            [s for s in symbols if s in panel.columns]],
        ohlc_fn=lambda symbols, refresh_today=False: {
            s: frames[s] for s in symbols if s in frames},
        constituents_fn=lambda sector, *, refresh=False: members.get(sector, []))
    assert "IT" not in out
    assert "METAL" in out


def test_leaders_reject_nonpositive_top():
    with pytest.raises(ValueError, match="top"):
        _leaders(top=0)


# --- expected_session: NSE publishes after the close, not at it -------------

@pytest.mark.parametrize("now,expected,why", [
    ("2026-08-20 09:33", "2026-08-19", "market open, archives not out"),
    ("2026-08-20 15:45", "2026-08-19", "after the close, before publication"),
    ("2026-08-20 18:59", "2026-08-19", "one minute before the cutoff"),
    ("2026-08-20 19:00", "2026-08-20", "archives are out"),
    ("2026-08-20 23:30", "2026-08-20", "late evening"),
    ("2026-08-22 11:00", "2026-08-21", "Saturday rolls back to Friday"),
    ("2026-08-23 11:00", "2026-08-21", "Sunday rolls back to Friday"),
    ("2026-08-24 08:00", "2026-08-21", "Monday morning, still Friday's close"),
    ("2026-08-24 20:00", "2026-08-24", "Monday evening, Monday's close"),
])
def test_expected_session_waits_for_the_evening_archives(now, expected, why):
    """Treating *today* as the expected session made every reading between
    market open and ~19:00 IST look a business day behind, on data as fresh as
    data can be: the cockpit stamped STALE across the whole trading day and
    scripts/publish.py refused to build a bundle at all before evening."""
    got = pipeline.expected_session(now=pd.Timestamp(now))
    assert got == pd.Timestamp(expected), why


def test_a_weekend_rollback_is_never_pushed_back_a_second_time():
    """The cutoff only applies to a session that is actually today. Friday's
    archive is long out by Saturday morning, so Saturday must not roll to
    Thursday."""
    saturday = pipeline.expected_session(now=pd.Timestamp("2026-08-22 06:00"))
    assert saturday == pd.Timestamp("2026-08-21")


def test_an_explicit_override_still_wins():
    assert pipeline.expected_session("2026-01-02") == pd.Timestamp("2026-01-02")
    assert pipeline._expected_session("2026-01-02") == pd.Timestamp("2026-01-02")
