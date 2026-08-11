# Sector Rotation Scanner

NSE sector rotation & money-flow scanner. RRG relative strength of the Nifty
sectoral indices vs Nifty 500, with a stock-level drill-down blending RS rank,
RS-momentum rank, and money-flow confirmation (CMF-20 + NSE delivery %).

Research tool only — not financial advice.

Spec: `docs/superpowers/specs/2026-08-11-sector-rotation-design.md`
Plan: `docs/superpowers/plans/2026-08-11-sector-rotation-scanner.md`

## Setup

    python3.11 -m venv venv
    venv/bin/pip install -r requirements.txt
    venv/bin/pytest          # all green before first use

## Usage

    venv/bin/python cli.py scan                  # rank the sectors vs Nifty 500
    venv/bin/python cli.py scan --refresh        # force refetch (daily EOD run)
    venv/bin/python cli.py scan --drill-leading  # + top stocks in each Leading sector
    venv/bin/python cli.py drill AUTO --top 10   # drill into one sector
    venv/bin/streamlit run app.py                # dashboard (RRG scatter + tables)
    venv/bin/python scripts/smoke_live.py        # verify data endpoints
    venv/bin/python scripts/validate.py          # walk-forward sanity check

Daily cadence: `cli.py scan --refresh --drill-leading` after ~19:00 IST
(the bhavcopy delivery file is published in the evening). The first drill
backfills ~45 days of bhavcopy files and takes about 30 seconds; later runs
reuse the cache under `data/`.

## Method

- RRG (RS-Ratio / RS-Momentum, open recreation of the JdK framework) over
  10/21/63-day windows. Ranking and quadrant labels key off the 21-day window;
  the `mixed` flag marks sectors whose 10-day and 63-day RS-Ratios sit on
  opposite sides of 100 — short- and medium-term disagreement, i.e. noise
  rather than a clean rotation.
- Stock drill-down ranks constituents against **the sector index**, not the
  market, so a stock does not score well merely because its sector is hot.
  RS vs Nifty 500 is reported alongside for context.
- Composite = 40% RS rank + 30% momentum rank + 30% money flow (CMF-20 and
  the delivery-% trend, 5-day mean minus 20-day mean), all as cross-sectional
  percentile ranks within the sector, after a ₹5 crore ADTV liquidity filter.
- Delivery % comes from NSE's daily `sec_bhavdata_full` file, cached under
  `data/bhav/`; market holidays are recorded with `.missing` markers so they
  are not refetched. Rows are keyed by the `DATE1` inside each payload rather
  than by the filename — NSE occasionally serves a previous session at a
  given date's URL (seen live: the 26-Jun-2026 URL returned 25-Jun data),
  and trusting the filename would double-count that session under a wrong date.
- All rolling windows are trailing-only. The engine's truncation-invariance
  test is the no-look-ahead proof: the value at bar *t* is identical whether
  or not later bars exist.

## Data coverage caveat

`NIFTY_HEALTHCARE.NS`, `NIFTY_OIL_AND_GAS.NS` and `NIFTY_CONSR_DURBL.NS`
resolve on Yahoo but are **quote-only** — one row, no daily series at any
period or start date. `sector_scan` drops them with a warning, so 13 of the
16 configured sectors are scanned. Their NSE constituent lists download fine;
only the index price history is missing. Fixing this needs a different
historical source (Kite Connect, phase 2 in the spec).

## Walk-forward results

`scripts/validate.py` rebalances every `hold` bars, holds the Leading sectors
equal-weight, and compares the forward return to Nifty 500. Each snapshot is
computed from truncated data, so no rebalance sees its own future. Ten years
of daily history (2016-08-11 to 2026-08-11), 13 sectors:

| window | hold | rebalances | mean excess/period | median | hit rate |
|--------|------|-----------|--------------------|--------|----------|
| 10d    | 21   | 114       | −0.02%             | −0.24% | 46%      |
| 21d    | 21   | 111       | **+0.50%**         | +0.13% | 54%      |
| 63d    | 21   | 106       | −0.34%             | −0.24% | 44%      |
| 21d    | 5    | 464       | +0.11%             | +0.05% | 51%      |
| 21d    | 10   | 231       | +0.25%             | +0.22% | 56%      |
| 21d    | 63   | 35        | +0.35%             | +0.17% | 57%      |

Read this honestly: the 21-day window is the best of the three and is the
configured default, and it stays positive across every hold period tested,
which is the robustness that matters. But the edge is thin — a 54% hit rate
with a mean well above the median means the average is carried by a few large
winners (best period +18%, worst −9.7%), not by consistent outperformance.
Treat the ranking as a shortlist for further work, not a signal to trade
mechanically. The scoring weights (40/30/30) are the spec's starting values
and have **not** been optimized; doing so on this sample would be curve-fitting.

## Layout

    config/defaults.py     all tunables: symbols, windows, weights, thresholds
    data_layer/yahoo.py    OHLCV fetch + per-symbol CSV cache
    data_layer/nse.py      index constituents + delivery-% bhavcopy ETL
    engine/rrg.py          RS-Ratio, RS-Momentum, quadrants (pure functions)
    engine/moneyflow.py    CMF, delivery trend, confirmation flag, ADTV
    engine/scorer.py       composite ranking
    pipeline.py            orchestration: sector_scan, sector_drill
    cli.py / app.py        terminal and Streamlit front ends
    scripts/               live smoke test, walk-forward validation

Every fetcher is injectable, so the whole test suite runs offline.
