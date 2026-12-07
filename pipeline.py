"""Orchestration: wire data layers into engine computations."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import defaults
from data_layer import market, nse, yahoo
from engine import growth, moneyflow, rrg, scorer


def _min_history() -> int:
    """Bars needed before the longest window's momentum has a value."""
    longest = max(defaults.RRG_WINDOWS.values())
    return 2 * longest + longest // 2


def _rrg_history(window: int) -> int:
    """Conservative number of sessions needed by ratio plus momentum."""
    return 2 * window + window // 2


def _universe(universe_key: str) -> dict[str, tuple[str, str]]:
    """Resolve once at the orchestration boundary; math stays universe-blind."""
    return defaults.universe_indices(universe_key)


def _covers_recent_sessions(series: pd.Series, reference: pd.Series,
                            bars: int) -> bool:
    """Whether ``series`` has a price on every recent reference session.

    Rolling by observation count silently stretches a 21-session indicator when
    one source date is absent.  The benchmark is the authoritative NSE session
    calendar already in the pipeline, so holidays disappear from both sides
    while genuine source holes remain visible.
    """
    expected = reference.dropna().index[-bars:]
    if len(expected) < bars:
        return False
    actual = series.dropna().index
    return bool(expected.isin(actual).all())


def _business_lag(last, target) -> int:
    last_date = pd.Timestamp(last).date()
    target_date = pd.Timestamp(target).date()
    if last_date > target_date:
        return 0
    return int(np.busday_count(last_date, target_date))


def expected_session(override=None, *, now=None) -> pd.Timestamp:
    """The most recent session NSE should already have published.

    Treating *today* as the expected session made every reading between market
    open and the EOD archives landing (~19:00 IST) look "1 business day
    behind", on data that was as fresh as data could be. The cockpit
    desaturated itself and stamped STALE across the whole trading day, and
    scripts/publish.py refused to build a bundle at all before evening.

    Holidays are still not modelled — numpy knows weekends, not the NSE
    calendar — so a holiday reads as one session behind until the next
    session publishes. The `.missing` markers in the cache carry that case.
    """
    if override is not None:
        return pd.Timestamp(override).normalize()
    now = (pd.Timestamp.now(tz=defaults.MARKET_TZ) if now is None
           else pd.Timestamp(now))
    session = pd.Timestamp(np.busday_offset(now.date(), 0, roll="backward"))
    # `session < now.date()` means today is a weekend or was rolled back, so
    # that session's archive is long since out.
    if session.date() == now.date() and now.hour < defaults.EOD_PUBLISH_HOUR_IST:
        session = pd.Timestamp(
            np.busday_offset(session.date(), -1, roll="backward"))
    return session


def _expected_session(override=None) -> pd.Timestamp:
    return expected_session(override)


def sector_scan(*, refresh: bool = False,
                strict_coverage: bool = True,
                capture_membership: bool = False,
                universe_key: str = defaults.DEFAULT_UNIVERSE,
                expected_session=None,
                membership_fn=nse.sector_constituents,
                panel_fn=market.close_panel) -> pd.DataFrame:
    indices = _universe(universe_key)
    sector_syms = {name: ysym for name, (ysym, _) in indices.items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        raise RuntimeError("benchmark data unavailable")
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    if len(bench) < _min_history():
        raise RuntimeError("benchmark has too little history")
    as_of = bench.index[-1]
    present = {}
    missing = []
    for name, sym in sector_syms.items():
        if sym not in panel.columns:
            missing.append(name)
            continue
        series = panel[sym].dropna()
        if len(series) < _min_history():
            print(f"warning: {name} ({sym}) has too little history, dropping")
            missing.append(name)
            continue
        if not _covers_recent_sessions(series, bench, _min_history()):
            print(f"warning: {name} ({sym}) has gaps in recent history, dropping")
            missing.append(name)
            continue
        lag = _business_lag(series.index[-1], as_of)
        if lag > defaults.MAX_PRICE_LAG_BDAYS:
            print(f"warning: {name} ({sym}) is {lag} business day(s) stale, dropping")
            missing.append(name)
            continue
        present[name] = sym
    if missing and strict_coverage:
        raise RuntimeError(f"incomplete sector coverage at {as_of.date()}: {', '.join(missing)}")
    closes = panel[list(present.values())].copy()
    closes.columns = list(present.keys())
    snap = rrg.rrg_snapshot(closes, bench, defaults.RRG_WINDOWS,
                            defaults.RRG_NEUTRAL_BAND)
    rank_col = f"ratio_{defaults.RANK_WINDOW}"
    mom_col = f"mom_{defaults.RANK_WINDOW}"
    band = defaults.RRG_NEUTRAL_BAND
    snap["direction"] = np.select(
        [snap[mom_col] > 100.0 + band, snap[mom_col] < 100.0 - band],
        ["accelerating", "decelerating"], default="neutral")
    snap = snap.sort_values(rank_col, ascending=False)
    # Every lag check above is relative to `as_of`, which is the benchmark's
    # own last bar — so a uniformly stale market agrees with itself and passes.
    # This measures the benchmark against a real session instead.
    target = _expected_session(expected_session)
    benchmark_lag = _business_lag(as_of, target)
    snap.attrs.update({"as_of": as_of, "coverage": len(present),
                       "universe": len(sector_syms), "missing": missing,
                       "universe_key": universe_key,
                       "expected_session": target,
                       "benchmark_lag_bdays": benchmark_lag,
                       "stale": bool(benchmark_lag > defaults.MAX_PRICE_LAG_BDAYS)})
    if capture_membership:
        membership_errors = []
        for sector in sector_syms:
            # Weekly freshness rules still apply; every daily run creates an
            # immutable dated copy of the latest known membership.
            try:
                membership_fn(sector, refresh=False)
            except Exception as exc:  # price scan remains usable; history is explicit
                membership_errors.append(sector)
                print(f"warning: failed to snapshot {sector} constituents: {exc}")
        snap.attrs["membership_snapshot_errors"] = membership_errors
    return snap


def sector_drill(sector: str, *, top: int = 10, refresh: bool = False,
                 include_delivery: bool = True,
                 as_of=None, weights: dict[str, float] | None = None,
                 min_cohort: int | None = None,
                 panel_fn=market.close_panel, ohlc_fn=market.load_ohlc,
                 constituents_fn=nse.sector_constituents,
                 constituents_asof_fn=nse.sector_constituents_asof,
                 delivery_fn=nse.delivery_panel) -> pd.DataFrame:
    if top < 1:
        raise ValueError("top must be positive")
    sector_sym = defaults.INDICES[sector][0]
    requested_as_of = as_of is not None
    index_panel = panel_fn([sector_sym, defaults.BENCHMARK_SYMBOL],
                           refresh=refresh)
    required_indices = {sector_sym, defaults.BENCHMARK_SYMBOL}
    if not required_indices <= set(index_panel.columns):
        raise RuntimeError(f"index data unavailable for {sector}")
    if as_of is not None:
        target = pd.Timestamp(as_of).normalize()
        index_panel = index_panel.loc[index_panel.index <= target]
    bench_close = index_panel[defaults.BENCHMARK_SYMBOL].dropna()
    if bench_close.empty:
        raise RuntimeError("benchmark has no data on or before requested as-of date")
    as_of = bench_close.index[-1]
    sector_close = index_panel[sector_sym].dropna()
    if len(sector_close) < _min_history():
        print(f"warning: {sector} ({sector_sym}) has too little history to drill")
        return pd.DataFrame()
    if not _covers_recent_sessions(sector_close, bench_close, _min_history()):
        raise RuntimeError(f"{sector} index has gaps in recent history")
    if _business_lag(sector_close.index[-1], as_of) > defaults.MAX_PRICE_LAG_BDAYS:
        raise RuntimeError(f"{sector} index is stale at {as_of.date()}")

    deliv = (delivery_fn(refresh_today=refresh, today=as_of)
             if include_delivery else pd.DataFrame())
    if not deliv.empty:
        deliv = deliv.loc[deliv.index <= as_of]

    if requested_as_of and constituents_asof_fn is not None:
        constituents = constituents_asof_fn(sector, as_of)
    else:
        constituents = constituents_fn(sector, refresh=refresh)

    w = defaults.RRG_WINDOWS[defaults.RANK_WINDOW]
    rows = {}
    ysymbols = [nse.yahoo_symbol(symbol) for symbol in constituents]
    batch_frames = (market.load_many_ohlc(
                        ysymbols, refresh=refresh and not include_delivery,
                        today=as_of)
                    if ohlc_fn is market.load_ohlc else None)
    for nse_sym in constituents:
        ysym = nse.yahoo_symbol(nse_sym)
        try:
            ohlc = (batch_frames[ysym] if batch_frames is not None
                    else ohlc_fn(ysym, refresh=refresh))
            if ohlc is None or ohlc.empty:
                raise yahoo.NoData(ysym)
        except yahoo.NoData:
            print(f"warning: no data for {ysym}, skipping")
            continue
        ohlc = ohlc.loc[ohlc.index <= as_of]
        close = ohlc["close"].dropna()
        if close.empty or _business_lag(close.index[-1], as_of) > defaults.MAX_PRICE_LAG_BDAYS:
            print(f"warning: {ysym} is stale at {as_of.date()}, skipping")
            continue
        if not _covers_recent_sessions(close, bench_close, _rrg_history(w)):
            print(f"warning: {ysym} has gaps in recent price history, skipping")
            continue
        ratio_sec = rrg.rs_ratio(rrg.rs_line(close, sector_close), w)
        mom_sec = rrg.rs_momentum(ratio_sec, w)
        ratio_mkt = rrg.rs_ratio(rrg.rs_line(close, bench_close), w)
        deliv_series = (deliv[nse_sym].dropna() if nse_sym in deliv.columns
                        else pd.Series(dtype=float))
        delivery_as_of = deliv_series.index[-1] if len(deliv_series) else pd.NaT
        if (len(deliv_series)
                and _business_lag(delivery_as_of, as_of) > defaults.MAX_DELIVERY_LAG_BDAYS):
            deliv_series = pd.Series(dtype=float)
            delivery_as_of = pd.NaT
        rows[nse_sym] = {
            "ratio_vs_sector": ratio_sec.iloc[-1] if len(ratio_sec) else np.nan,
            "mom_vs_sector": mom_sec.iloc[-1] if len(mom_sec) else np.nan,
            "ratio_vs_market": ratio_mkt.iloc[-1] if len(ratio_mkt) else np.nan,
            "cmf": moneyflow.chaikin_money_flow(ohlc, defaults.CMF_PERIOD).iloc[-1],
            "deliv_trend": moneyflow.delivery_trend(
                deliv_series, defaults.DELIVERY_SHORT, defaults.DELIVERY_LONG,
                expected_sessions=bench_close.index),
            "adtv": moneyflow.adtv(ohlc, defaults.ADTV_WINDOW),
            "as_of": as_of,
            "delivery_as_of": delivery_as_of,
        }
    table = pd.DataFrame.from_dict(rows, orient="index")
    if table.empty:
        return table
    # A truncated bhavcopy can leave a handful of constituents priced. Ranking
    # the survivors produces a confident-looking cohort drawn from an
    # arbitrary subset, so require most of the sector to be present first.
    coverage = len(table) / len(constituents) if constituents else 0.0
    if coverage < defaults.MIN_PRICED_COVERAGE:
        print(f"warning: {sector} priced coverage {coverage:.0%} below "
              f"{defaults.MIN_PRICED_COVERAGE:.0%}, refusing to rank")
        refused = table.iloc[0:0].copy()
        refused.attrs.update({
            "as_of": as_of, "constituents": len(constituents),
            "priced": len(table), "eligible": 0, "coverage": coverage,
            "refused": (f"priced coverage {coverage:.0%} below the "
                        f"{defaults.MIN_PRICED_COVERAGE:.0%} minimum")})
        return refused
    scored = scorer.composite_scores(table, weights or defaults.WEIGHTS,
                                     defaults.LIQUIDITY_MIN_ADTV_INR,
                                     require_delivery=include_delivery,
                                     min_cohort=min_cohort)
    result = scored.head(top)
    result.attrs.update({"as_of": as_of, "constituents": len(constituents),
                         "priced": len(table), "eligible": len(scored),
                         "coverage": coverage})
    if scored.empty and scored.attrs.get("refused"):
        result.attrs["refused"] = scored.attrs["refused"]
    return result


def sector_trails(*, window: str | None = None, points: int = 6,
                  refresh: bool = False,
                  universe_key: str = defaults.DEFAULT_UNIVERSE,
                  panel_fn=market.close_panel) -> dict[str, pd.DataFrame]:
    """Recent RRG path per sector, for the map's trails.

    Reads the same cached close panel as `sector_scan`, so it never fetches.
    """
    window = window or defaults.RANK_WINDOW
    w = defaults.RRG_WINDOWS[window]
    sector_syms = {name: ysym for name, (ysym, _) in
                   _universe(universe_key).items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        return {}
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    trails = {}
    for name, sym in sector_syms.items():
        if sym not in panel.columns:
            continue
        series = panel[sym].dropna()
        trail_history = _rrg_history(w) + max(0, points - 1) * 5
        if not _covers_recent_sessions(series, bench, trail_history):
            continue
        rs = rrg.rs_line(series, bench)
        trail = rrg.rrg_trail(rs, w, points=points)
        if not trail.empty:
            trails[name] = trail
    return trails


def sector_snapshot_and_trails(
        *, window: str | None = None, points: int = 6,
        refresh: bool = False, strict_coverage: bool = True,
        capture_membership: bool = False, expected_session=None,
        universe_key: str = defaults.DEFAULT_UNIVERSE,
        membership_fn=nse.sector_constituents,
        panel_fn=market.close_panel,
        ) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Build the RRG snapshot and trails from one price-panel read.

    This is the refresh boundary used by the interactive cockpit.  A refresh
    must not fetch the snapshot, clear Streamlit's caches, and then obtain the
    trails through a second read: that can pair a fresh dot with a stale path
    during the same render.  The ordinary ``sector_scan`` and
    ``sector_trails`` entry points remain separate for their existing cached
    callers; only the explicitly paired operation shares this in-memory panel.
    """
    sector_symbols = [ysym for ysym, _ in _universe(universe_key).values()]
    symbols = [defaults.BENCHMARK_SYMBOL, *sector_symbols]
    panel = panel_fn(symbols, refresh=refresh)

    def shared_panel(requested, *, refresh=False):
        # Keep the same values even if a caller asks for the columns in a
        # different order.  No data-layer/cache read is allowed past here.
        present = [symbol for symbol in requested if symbol in panel.columns]
        return panel.loc[:, present]

    snap = sector_scan(
        refresh=False, strict_coverage=strict_coverage,
        capture_membership=capture_membership,
        universe_key=universe_key,
        expected_session=expected_session, membership_fn=membership_fn,
        panel_fn=shared_panel)
    trails = sector_trails(
        window=window, points=points, refresh=False,
        universe_key=universe_key, panel_fn=shared_panel)
    return snap, trails


def sector_growth(*, refresh: bool = False,
                  universe_key: str = defaults.DEFAULT_UNIVERSE,
                  panel_fn=market.close_panel) -> tuple[pd.DataFrame, pd.Series]:
    """Plain excess return per sector over 1M/3M/6M/12M.

    Display context only — nothing ranks or scores off this. Reads the same
    cached close panel as `sector_scan`, so it never fetches.
    """
    sector_syms = {name: ysym for name, (ysym, _) in
                   _universe(universe_key).items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        return pd.DataFrame(), pd.Series(dtype=float)
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    present = {name: s for name, s in sector_syms.items() if s in panel.columns}
    closes = panel[list(present.values())].copy()
    closes.columns = list(present.keys())
    return growth.excess_returns(closes, bench), growth.benchmark_returns(bench)


def sector_leaders(*, horizon: str | None = None, top: int | None = None,
                   refresh: bool = False,
                   universe_key: str = defaults.DEFAULT_UNIVERSE,
                   panel_fn=market.close_panel,
                   ohlc_fn=nse.equity_ohlc_panel,
                   constituents_fn=nse.sector_constituents
                   ) -> dict[str, list[tuple[str, float]]]:
    """Best-performing liquid current members over one excess-return horizon.

    Display context, exactly like the sector rows it annotates — no ranking,
    no score, no money-flow confirmation. It answers "so which names was that",
    which is the question the growth strip provokes and could not previously
    answer without clicking through all sixteen drills.

    Two things it deliberately is not:

    * It is not the drill's composite ranking. That measures where a stock
      stands *now*; this measures what already happened. Putting a
      present-tense ranking beside a trailing return would read as though the
      ranked names produced the return.
    * It is not survivorship-free. The cohort is today's constituent list, so
      a stock added mid-window still shows the full-window return. Acceptable
      for a labelled "what has been working" strip; not acceptable as a signal,
      which is why nothing downstream consumes this.

    The liquidity floor is the same one the drill applies, so a name shown here
    is one the stock table would also be willing to list.
    """
    horizon = horizon or defaults.LEADERS_HORIZON
    top = defaults.LEADERS_TOP if top is None else top
    if top < 1:
        raise ValueError("top must be positive")
    bars = growth.HORIZONS.get(horizon)
    if bars is None:
        raise ValueError(f"unknown horizon {horizon!r}")

    panel = panel_fn([defaults.BENCHMARK_SYMBOL], refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        return {}
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()

    members = {sector: list(constituents_fn(sector, refresh=refresh))
               for sector in _universe(universe_key)}
    symbols = sorted({s for names in members.values() for s in names})
    if not symbols:
        return {}
    frames = ohlc_fn(symbols, refresh_today=refresh)

    all_closes, liquid_closes, illiquid = {}, {}, []
    for symbol, frame in frames.items():
        if frame is None or frame.empty or "close" not in frame:
            continue
        all_closes[symbol] = frame["close"]
        # Same floor as the drill: a name the stock table would refuse to rank
        # must not appear here as one of the sector's best.
        if moneyflow.adtv(frame, defaults.ADTV_WINDOW) < defaults.LIQUIDITY_MIN_ADTV_INR:
            illiquid.append(symbol)
            continue
        liquid_closes[symbol] = frame["close"]
    if not all_closes or not liquid_closes:
        return {}
    if illiquid:
        print(f"note: {len(illiquid)} constituent(s) below the liquidity floor "
              f"excluded from the leaders column")

    all_excess = growth.excess_returns(
        pd.DataFrame(all_closes), bench, {horizon: bars})
    # Refuse sector-level leader lists built from an arbitrary priced remnant.
    # Coverage is checked before the liquidity floor: illiquid but correctly
    # priced members are a legitimate exclusion; absent endpoint prices are a
    # broken cohort.
    covered_members = {}
    for sector, sector_members in members.items():
        priced = sum(symbol in all_excess.index
                     and pd.notna(all_excess.at[symbol, horizon])
                     for symbol in sector_members)
        coverage = priced / len(sector_members) if sector_members else 0.0
        if coverage >= defaults.MIN_PRICED_COVERAGE:
            covered_members[sector] = sector_members
        elif sector_members:
            print(f"warning: {sector} leader coverage {coverage:.0%} below "
                  f"{defaults.MIN_PRICED_COVERAGE:.0%}; omitting its list")
    excess = all_excess.reindex(index=list(liquid_closes))
    return growth.top_movers(excess, covered_members, horizon, top)
