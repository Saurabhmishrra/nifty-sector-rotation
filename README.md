# Sector Rotation Scanner

NSE sector and theme rotation scanner. The validated **Core sectors** view keeps
the original 16-index cohort unchanged; a separate **Themes** view compares
Nifty India Defence, Energy, and Infrastructure. Both use RRG relative strength
vs Nifty 500 and the same stock-level money-flow drill-down.

Research tool only — not financial advice.

Spec: `docs/superpowers/specs/2026-08-11-sector-rotation-design.md`
Plan: `docs/superpowers/plans/2026-08-11-sector-rotation-scanner.md`

## Setup

    python3.11 -m venv venv
    venv/bin/pip install -r requirements.txt
    venv/bin/pytest          # all green before first use

## Usage

    ./scripts/eod.sh                             # daily: refresh + publish + push (see DEPLOY.md)
    venv/bin/python cli.py scan                  # rank the sectors vs Nifty 500
    venv/bin/python cli.py scan --universe themes  # Defence/Energy/Infrastructure
    venv/bin/python cli.py scan --refresh        # force refetch (daily EOD run)
    venv/bin/python cli.py scan --drill-leading  # + top stocks in each Leading sector
    venv/bin/python cli.py drill AUTO --top 10   # drill into one sector
    ./scripts/dashboard.sh                       # the cockpit, refresh enabled
    venv/bin/streamlit run app.py                # the cockpit, read-only (safe default)
    venv/bin/python scripts/smoke_live.py        # verify data endpoints
    venv/bin/python scripts/validate.py          # sector walk-forward check
    venv/bin/python scripts/validate_stocks.py METAL  # point-in-time stock check
    venv/bin/python scripts/validate_stocks.py METAL --weights .5 .3 .2

Daily cadence: `cli.py scan --refresh --drill-candidates` after ~19:00 IST.
The refresh captures immutable constituent snapshots for later point-in-time
validation. The first scan backfills roughly one trading year of official NSE
all-index files; the first drill backfills 90 business days of NSE security
bhavcopies. Later runs reuse the cache under `data/`.

## Method

- RRG (RS-Ratio / RS-Momentum, open recreation of the JdK framework) over
  10/21/63-day windows. Ranking and quadrant labels key off the 21-day window;
  the `mixed` flag marks 10-day vs 21-day disagreement. Either axis within
  +/-0.10 of 100 is `Neutral`, avoiding false Leading labels at the centerline.
- Stock drill-down ranks constituents against **the sector index**, not the
  market, so a stock does not score well merely because its sector is hot.
  RS vs Nifty 500 is reported alongside for context.
- Composite = 40% RS rank + 30% momentum rank + 30% money flow (CMF-20 and
  the delivery-% trend, 5-day mean minus 20-day mean), all as cross-sectional
  percentile ranks within the sector, after a ₹5 crore ADTV liquidity filter.
  Delivery-enabled rankings require both CMF and delivery data before ranking;
  `--no-delivery` is explicitly labelled as a separate `cmf-only` score mode.
- Current index OHLC comes from NSE's official daily `ind_close_all` archive,
  covering the 16 Core indices plus Nifty India Defence. Current constituent
  OHLCV and delivery both come
  from the official `sec_bhavdata_full` file, avoiding per-ticker throttling and
  keeping stocks and indices on a price-return basis. Obvious split/bonus links
  use NSE's adjusted previous close; actual close is retained for ADTV.
- Delivery % comes from NSE's daily `sec_bhavdata_full` file, cached under
  `data/bhav/`; market holidays are recorded with `.missing` markers so they
  are not refetched. Rows are keyed by the `DATE1` inside each payload rather
  than by the filename — NSE occasionally serves a previous session at a
  given date's URL (seen live: the 26-Jun-2026 URL returned 25-Jun data),
  and trusting the filename would double-count that session under a wrong date.
- All rolling windows are trailing-only and every current ranking enforces one
  common price `as_of` date. `tests/test_no_lookahead.py` proves this end to
  end: it appends a violent future (10x spike, then a 90% crash) and asserts
  every statistic at bar *k* — RS-Ratio, RS-Momentum, quadrant labels, CMF,
  delivery trend, growth, and a full `sector_drill` with an explicit `as_of` —
  matches a computation truncated at *k*. The test is itself verified by
  injecting a centered rolling window and confirming it fails. Delivery carries its own `delivery_as_of` date and
  is rejected when stale.

## Sharing / deployment

See [DEPLOY.md](DEPLOY.md): the app deploys to Streamlit Community Cloud
serving the precomputed `publish/` bundle your Mac pushes daily — the cloud
never fetches from NSE. Read-only is the **default**, so an unconfigured or
misconfigured host is safe; mutation is opt-in via `SR_ALLOW_LOCAL_REFRESH=1`,
which belongs only on your own machine.

## Reading the dashboard

    ./scripts/dashboard.sh

Choose **Core sectors** or **Themes** in the sidebar. Defence is intentionally
not mixed into the validated 16-index cohort: changing the comparison set would
change the product and invalidate like-for-like historical results. The page is
then ordered the way the question is actually asked: four cards answer
it in one line, then the map, then **Leading stocks in <sector>** directly
under it — the same question one level down, and the heading names the sector
so the table never floats unlabelled — then longer-run growth at the bottom.

The stock table shows plain words, not the engine's internals. "Strongest in
sector" is the percentile rank the scorer already computes; the RRG value it
came from is a z-score rescaled around 100 that reads like a price. Tick
**Show raw numbers** in the sidebar to get those back.

- **Position is everything.** 100 on either axis means "same as the market".
  Right of centre is ahead of the market; above centre is strength building.
  A sector's quadrant is named twice — in plain English, then in the technical
  RRG term underneath, so the jargon is learnable rather than assumed.
- **A hollow dot** means the 10-day and 21-day readings disagree. Treat it as
  noise until they line up.
- **Faded** means the data is behind. If prices are stale or a sector is
  missing, the whole page desaturates rather than quietly showing old numbers
  as though they were current.

  "Behind" is measured against the last session NSE should already have
  published (`EOD_PUBLISH_HOUR_IST`, 19:00), not against today. The archives
  land after the close, so before evening the previous session's close is the
  freshest that exists anywhere. Measuring against today marked every reading
  from market open to publication as STALE — and made `scripts/publish.py`
  refuse to build a bundle for most of the working day — on current data.
- **The trail** is the last six weeks, so you can tell whether a sector is
  arriving in a quadrant or leaving it. All sixteen trails at once are texture,
  not information, so the sector in focus gets the bright one.

**Pick a sector** is the only control on the page, and it drives the whole
section: the chosen sector's dot grows on the map, its trail brightens, and the
table under the map lists its stocks. There used to be two dropdowns — one over
the map labelled "Highlight" and one over the table — which asked for the same
choice twice and gave the first nothing visible to do. Note that focus is
*additive*: no dot ever dims, because all sixteen positions are the map. Labels
that cannot fit cleanly stay available on hover instead of being overprinted.

At the bottom, **How much each sector beat the market by** shows plain excess
returns over 1, 3, 6 and 12 months — positive means it beat the Nifty 500 over
that stretch, and the caption gives the market's own return for each horizon.
This is context, not signal: nothing is scored or ranked from it, which is why
it carries no validation caveat. A horizon shows `—` until the cache holds
enough history (12 months needs ~253 daily index files).

Its last column, **Best vs market**, names the best-performing liquid current
members over the horizon the table sorts on, so the strip gives a read on each
sector's names without clicking through sixteen drills. Four things about it:

- These are **not contribution figures.** Decomposing a cap-weighted sector
  return requires point-in-time index weights; these are equal-weighted excess
  returns over today's members. The column says which names did well, never
  which names produced the sector's number.

- It is measured over **one** horizon (`LEADERS_HORIZON`, currently 3 months),
  deliberately the one the table sorts by. Names picked over a different
  stretch, printed beside a row's number, invite the reader to connect two
  figures that were never measured together.
- It is **not** the stock ranking further up the page. That measures where a
  stock stands now; this is what already happened. A sector can be behind the
  market and still hold stocks well ahead of it — FMCG is a standing example.
- It applies the drill's liquidity floor, so a name here is one the stock table
  would also be willing to list. It is **not** survivorship-free: the cohort is
  today's constituent list, so a stock added mid-window still shows the full
  window. Fine for a labelled "what has been working" strip; nothing downstream
  consumes it.
- A sector whose members are mostly unpriced gets **no list at all** rather
  than one drawn from whatever survived. Coverage is measured before the
  liquidity floor, so an illiquid-but-priced member is a legitimate exclusion
  while a missing endpoint price is a broken cohort.

Colour is strict: green is ahead and extending, amber ahead but fading, blue
behind but turning, red behind and slipping, grey inside the neutral band.
Greys and teals are structure — axes, rails, the centerline — and never carry
direction.

## Point-in-time constituent history

Each refreshed daily scan stores the observed membership of its selected
universe
under `data/constituents/history/`. `validate_stocks.py` only uses a snapshot
that existed on or before its signal date. It deliberately exits with a clear
message until enough genuine snapshots and later prices have accumulated;
today's membership is never projected backward to fabricate a result.

## Walk-forward results

Validation remains scoped to the original 16-index Core universe; adding a
new theme to a historical cohort without equivalent point-in-time data would
change the experiment. `scripts/validate.py` computes the signal at close *t*, enters at *t+1*, holds
Leading sectors equal-weight, deducts 10 bps per invested rebalance, and uses
cash when no sector is Leading. Missing future exits exclude the whole basket
rather than reweighting survivors. Ten years of daily history (2016-08-11 to
2026-08-11); the three newer official-source sectors participate wherever their
recent archive history is sufficient:

| window | hold | rebalances | mean excess/period | median | hit rate |
|--------|------|-----------|--------------------|--------|----------|
| 10d    | 21   | 112       | −0.31%             | +0.05% | 51%      |
| 21d    | 21   | 112       | **+0.15%**         | +0.17% | 54%      |
| 63d    | 21   | 106       | −0.43%             | −0.43% | 40%      |
| 21d    | 5    | 475       | −0.04%             | −0.12% | 44%      |
| 21d    | 10   | 237       | +0.10%             | −0.03% | 50%      |
| 21d    | 63   | 37        | −0.14%             | −0.08% | 49%      |

Read this honestly: 21 days remains the least-bad tested window, but the edge is
small and not robust across holding periods after realistic timing and costs.
Treat the ranking as a research shortlist, not a mechanical trade signal. The
40/30/30 stock weights remain starting values; real point-in-time stock
validation begins only after enough prospective membership history exists.

## Layout

    config/defaults.py     typed index registry, universes, and all tunables
    data_layer/market.py   routes official NSE current prices / Yahoo research
    data_layer/yahoo.py    split-only-adjusted legacy research OHLCV cache
    data_layer/nse.py      index/stock OHLCV, delivery ETL, membership snapshots
    engine/rrg.py          RS-Ratio, RS-Momentum, quadrants (pure functions)
    engine/moneyflow.py    CMF, delivery trend, confirmation flag, ADTV
    engine/scorer.py       composite ranking
    pipeline.py            orchestration: sector_scan, sector_drill
    cli.py / app.py        terminal and Streamlit front ends
    scripts/               live smoke tests, sector + stock walk-forward checks

Every fetcher is injectable, so the whole test suite runs offline.
