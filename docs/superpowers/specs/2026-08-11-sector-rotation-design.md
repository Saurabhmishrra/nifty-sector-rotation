# Nifty Sector Rotation & Money-Flow Scanner — Design Spec

Status: approved (user-supplied build spec, 2026-08-11). Section "Resolved design
decisions" records choices the spec left open, locked during planning.

## Role & Objective

Build a systematic Python tool that scans NSE sectoral indices for relative
strength (RS) against a broad market benchmark, then drills into the strongest
sector(s) to rank the individual stocks driving that strength. End output:
which sector is the fastest horse right now, and which stock(s) inside it are
pulling ahead — the money-flow leaders to rotate into.

## Core Methodology

### Layer 1 — Sector vs Market (find the fastest sector)

Benchmark: Nifty 500 (broader, more representative of "the market" than
Nifty 50 — swap to Nifty 50 if a narrower reference is preferred).

Sector universe: the NSE sectoral indices — Nifty Auto, Nifty Bank, Nifty
Financial Services, Nifty FMCG, Nifty IT, Nifty Media, Nifty Metal, Nifty
Pharma, Nifty Healthcare, Nifty PSU Bank, Nifty Private Bank, Nifty Realty,
Nifty Energy, Nifty Oil & Gas, Nifty Infra, Nifty Consumer Durables.

For each sector index, compute a two-factor score following Julius de
Kempenaer's Relative Rotation Graph (RRG) framework:

- **RS-Ratio** — normalized ratio of (sector index / Nifty 500), smoothed and
  rescaled around a 100 centerline. >100 = outperforming, <100 = underperforming.
- **RS-Momentum** — rate of change of the RS-Ratio itself, also rescaled around
  100. >100 = the outperformance is accelerating, <100 = decelerating.

Quadrant map, RS-Ratio (x) vs RS-Momentum (y):

- **Leading** (Ratio>100, Momentum>100) — outperforming AND accelerating
- **Weakening** (Ratio>100, Momentum<100) — still ahead but losing steam
- **Lagging** (Ratio<100, Momentum<100) — avoid
- **Improving** (Ratio<100, Momentum>100) — early turn, worth watching

Use multiple lookback windows (10 / 21 / 63 trading days). Flag sectors where
short- and medium-term RS disagree — that's noise, not a real rotation.

### Layer 2 — Stock vs Sector

Once a sector lands in Leading (or Improving with strong momentum), pull its
full constituent list and re-run the same RS-Ratio / RS-Momentum computation
for each stock — against the sector index, not Nifty. Also compute each
stock's RS-Ratio against Nifty 500 directly.

### Layer 3 — Money-flow confirmation

- Chaikin Money Flow (20-period)
- NSE delivery percentage (from the daily bhavcopy full file) — rising price +
  rising delivery % is a stronger "real accumulation" signal.

Composite stock score = weighted blend of (RS-Ratio rank, RS-Momentum rank,
volume/delivery confirmation). Starting weights 40/30/30.

## Data Requirements & Sourcing

Phase 1 (this build): yfinance — `^CRSLDX` for Nifty 500, sector index
tickers, `STOCK.NS` for constituents. Free, daily EOD.

Phase 2 (later, out of scope): Zerodha Kite Connect API.

Constituent lists from NSE's published index CSVs — cached, refreshed weekly.
Delivery % from NSE's daily `sec_bhavdata_full_DDMMYYYY.csv`.

## System Architecture

1. **Data layer** — fetchers + local cache (index OHLC, constituent OHLC,
   bhavcopy delivery data), swappable source (yfinance now, Kite later)
2. **Sector RS engine** — RS-Ratio/RS-Momentum per sector across configurable
   lookback windows
3. **Stock RS engine** — same computation for constituents of any sector
4. **Composite scorer** — RS rank + momentum rank + money-flow confirmation
5. **Output layer** — CLI table + Streamlit dashboard with RRG quadrant scatter

## Output Spec

- Top-level: all sectors ranked by RS-Ratio, with quadrant label and momentum
  direction (accelerating/decelerating)
- Drill-down: for any sector, top 10 stocks by composite score, showing
  RS-Ratio vs Nifty, RS-Ratio vs sector, and delivery-% confirmation flag
- Refresh cadence: daily EOD scan

## Guardrails

- No look-ahead bias — all moving averages / normalization windows trailing only
- Walk-forward validate lookback windows and scoring weights
- Liquidity filter — exclude constituents below ₹5 crore average daily traded value
- Handle sector index reconstitution — refresh constituent lists, don't carry stale membership
- Keep benchmarks consistent — never compare vs-sector metrics against vs-Nifty thresholds

## Deliverable

A working Python CLI (and Streamlit dashboard) that, run daily, outputs the
current Leading sector(s) vs Nifty 500 and the top-ranked stocks inside each,
with a one-line rationale (RS rank + momentum + delivery confirmation) per pick.

---

## Resolved design decisions (locked 2026-08-11)

1. **Location & layout**: standalone repo `~/Documents/sector_rotation`,
   mirroring the user's `rs_lab` / `pivot_screener` conventions: top-level
   `config/`, `data_layer/`, `engine/`, `tests/`, `scripts/`, venv, pytest.
   Python 3.11 (`/opt/homebrew/bin/python3.11`).
   *Relocated 2026-08-11 to `~/Documents/Nifty Sector rotation`. The venv was
   rebuilt at the new path — venv console scripts hardcode absolute paths and
   do not survive a move. Nothing in the code depends on the location: all
   paths derive from `PROJECT_ROOT` in `config/defaults.py`.*
2. **RRG normalization** (JdK's exact formula is proprietary; this is the
   standard open recreation, trailing-only so no look-ahead):
   - `rs = 100 * asset_close / benchmark_close` (inner-joined dates)
   - `rs_ratio = 100 + (rs − rolling_mean(rs, w)) / rolling_std(rs, w)` (population std;
     std == 0 ⇒ ratio = 100)
   - `roc = 100 * (rs_ratio / rs_ratio.shift(m) − 1)` with `m = max(1, w // 2)`
   - `rs_momentum = 100 + (roc − rolling_mean(roc, w)) / rolling_std(roc, w)`
3. **Windows**: short=10, medium=21, long=63 trading days. Ranking and
   quadrant labels keyed off **medium**; the **mixed** (noise) flag is set when
   the short and medium RS-Ratios sit on opposite sides of 100. Either RRG axis
   within +/-0.10 of 100 is Neutral, including the exact centerline.
4. **Money flow**: CMF-20 (OBV dropped — spec offers either; one suffices) plus
   delivery trend = mean(DELIV_PER, last 5 sessions) − mean(DELIV_PER, last 20
   sessions). Confirmation flag: CONFIRMED (both positive), PARTIAL (one),
   WEAK (neither), N/A (no delivery data).
5. **Composite**: cross-sectional percentile ranks within the drilled cohort;
   composite = 0.40·rank(RS-Ratio vs sector) + 0.30·rank(RS-Momentum vs
   sector) + 0.30·mean(rank(CMF), rank(delivery trend)). Liquidity filter
   (20-day mean of actual close×volume ≥ ₹5 crore) applied *before* ranking.
   A delivery-enabled run requires complete CMF and delivery inputs before a
   stock enters the cross-section; no-delivery runs are labelled `cmf-only`.
6. **Data endpoints** (all verified live 2026-08-11):
   - Current index OHLC: official NSE daily `ind_close_all_DDMMYYYY.csv`, which
     covers Nifty 500 and all 16 sectors in one shared file.
   - Current constituent OHLCV + delivery: official NSE daily
     `sec_bhavdata_full_DDMMYYYY.csv`. Obvious split/bonus discontinuities are
     linked with NSE's adjusted previous close.
   - Yahoo is retained for longer legacy research. Its stock OHLC is adjusted
     for splits only (not dividends) to stay comparable with price indices.
   - Constituents: `https://nsearchives.nseindia.com/content/indices/<slug>.csv`
     with a browser User-Agent; all 16 slugs verified. Cached 7 days.
   - Delivery: `https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv`;
     per-day cache; 404 (holiday) recorded with a `.missing` marker file.
     Header columns carry leading spaces and must be stripped; filter `SERIES == "EQ"`.
7. **Coverage/freshness**: current scans require all 16 sectors and one common
   benchmark price date. Every output carries price and delivery as-of dates.
8. **Walk-forward validation**: `scripts/validate.py` — signal at close t,
   enter t+1 by default, deduct configurable costs, hold cash with no signal,
   and reject incomplete future baskets instead of survivor reweighting.
   `scripts/validate_stocks.py` requires immutable point-in-time constituent
   snapshots captured by refreshed daily scans; it never backfills membership.
9. **Streamlit dashboard**: single `app.py` — RRG scatter (plotly) with
   quadrant shading, window selector, sector table, drill-down table.
   Reads the same cache; no separate service.
