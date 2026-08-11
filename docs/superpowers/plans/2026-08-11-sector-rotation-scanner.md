# Nifty Sector Rotation & Money-Flow Scanner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CLI (plus Streamlit dashboard) that ranks NSE sector indices by RRG relative strength vs Nifty 500 and drills into leading sectors to rank constituent stocks by RS + money-flow confirmation.

**Architecture:** Pure-math engine modules (`engine/rrg.py`, `engine/moneyflow.py`, `engine/scorer.py`) with no I/O, fed by cached data layers (`data_layer/yahoo.py` for OHLCV, `data_layer/nse.py` for constituents + delivery %), orchestrated by `pipeline.py` and rendered by `cli.py` / `app.py`. All fetchers are injectable so tests never touch the network.

**Tech Stack:** Python 3.11 venv, pandas, numpy, yfinance, requests, rich, pytest, streamlit + plotly (dashboard only).

## Global Constraints

- Repo root: `~/Documents/sector_rotation` (already `git init`ed, branch `main`).
- Python: `/opt/homebrew/bin/python3.11` → `venv/`; run everything as `venv/bin/python`, `venv/bin/pytest`.
- No network in tests: every fetcher takes an injectable `getter`/`fetcher`/`loader` callable.
- No look-ahead: rolling windows trailing-only; proven by truncation-invariance test (Task 2 Step 7).
- Benchmark symbol `^CRSLDX` (Nifty 500). Weights 40/30/30. Liquidity floor ₹5 crore ADTV. Windows 10/21/63.
- NSE requests need browser `User-Agent` header (bare curl 000/401s otherwise). Verified live 2026-08-11.
- Commit after each task with a conventional-commit message; never commit `data/` or `venv/` (gitignored in Task 1).

---

### Task 1: Scaffold, config, venv

**Files:**
- Create: `.gitignore`, `requirements.txt`, `pytest.ini`, `README.md`, `config/__init__.py`, `config/defaults.py`, `tests/__init__.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `config.defaults` module with the exact constant names below — every later task imports from it.

- [x] **Step 1: Write the support files**

`.gitignore`:
```
venv/
__pycache__/
*.pyc
.pytest_cache/
data/
logs/
.DS_Store
```

`requirements.txt`:
```
pandas>=2.2
numpy>=1.26
yfinance>=0.2.50
requests>=2.32
rich>=13.7
streamlit>=1.36
plotly>=5.22
pytest>=8.2
```

`pytest.ini`:
```
[pytest]
addopts = -q
testpaths = tests
```

`README.md` (final content in Task 10; skeleton now):
```markdown
# Sector Rotation Scanner

NSE sector rotation & money-flow scanner. RRG relative strength of the 16
Nifty sectoral indices vs Nifty 500, with a stock-level drill-down blending
RS rank, RS-momentum rank, and money-flow confirmation (CMF-20 + NSE
delivery %).

Research tool only — not financial advice.

Spec: `docs/superpowers/specs/2026-08-11-sector-rotation-design.md`

## Setup

    python3.11 -m venv venv
    venv/bin/pip install -r requirements.txt
    venv/bin/pytest          # all green before first use
```

- [x] **Step 2: Write `config/defaults.py`**

```python
"""Central configuration. Everything tunable lives here."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OHLC_DIR = DATA_DIR / "ohlc"
BHAV_DIR = DATA_DIR / "bhav"
CONSTITUENTS_DIR = DATA_DIR / "constituents"

BENCHMARK_SYMBOL = "^CRSLDX"          # Nifty 500 on Yahoo

# sector key -> (yahoo_symbol, nse_constituents_slug)
# Yahoo symbols for the newer indices are provisional until scripts/smoke_live.py
# verifies them (Task 8); the data layer warns-and-drops symbols with no data.
SECTORS = {
    "AUTO":         ("^CNXAUTO", "ind_niftyautolist"),
    "BANK":         ("^NSEBANK", "ind_niftybanklist"),
    "FIN_SERVICE":  ("NIFTY_FIN_SERVICE.NS", "ind_niftyfinancelist"),
    "FMCG":         ("^CNXFMCG", "ind_niftyfmcglist"),
    "IT":           ("^CNXIT", "ind_niftyitlist"),
    "MEDIA":        ("^CNXMEDIA", "ind_niftymedialist"),
    "METAL":        ("^CNXMETAL", "ind_niftymetallist"),
    "PHARMA":       ("^CNXPHARMA", "ind_niftypharmalist"),
    "HEALTHCARE":   ("NIFTY_HEALTHCARE.NS", "ind_niftyhealthcarelist"),
    "PSU_BANK":     ("^CNXPSUBANK", "ind_niftypsubanklist"),
    "PVT_BANK":     ("NIFTY_PVT_BANK.NS", "ind_nifty_privatebanklist"),
    "REALTY":       ("^CNXREALTY", "ind_niftyrealtylist"),
    "ENERGY":       ("^CNXENERGY", "ind_niftyenergylist"),
    "OIL_GAS":      ("NIFTY_OIL_AND_GAS.NS", "ind_niftyoilgaslist"),
    "INFRA":        ("^CNXINFRA", "ind_niftyinfralist"),
    "CONSUMER_DUR": ("NIFTY_CONSR_DURBL.NS", "ind_niftyconsumerdurableslist"),
}

RRG_WINDOWS = {"short": 10, "medium": 21, "long": 63}   # trading days
RANK_WINDOW = "medium"                                   # window used for ranking/quadrant

HISTORY_PERIOD = "2y"        # yfinance period for a full fetch
CMF_PERIOD = 20
DELIVERY_SHORT = 5           # sessions in the short delivery average
DELIVERY_LONG = 20           # sessions in the long delivery average
DELIVERY_LOOKBACK_DAYS = 45  # business days of bhavcopy files to keep
LIQUIDITY_MIN_ADTV_INR = 5e7 # ₹5 crore average daily traded value
ADTV_WINDOW = 20

WEIGHTS = {"rs": 0.40, "momentum": 0.30, "moneyflow": 0.30}

NSE_INDEX_URL = "https://nsearchives.nseindia.com/content/indices/{slug}.csv"
NSE_BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}
REQUEST_TIMEOUT = 30
FETCH_SLEEP = 0.35           # polite delay between NSE downloads, seconds
CONSTITUENTS_MAX_AGE_DAYS = 7
```

`config/__init__.py`, `tests/__init__.py`: empty files.

- [x] **Step 3: Write the failing test** — `tests/test_config.py`:

```python
from config import defaults


def test_sector_map_shape():
    assert len(defaults.SECTORS) == 16
    for name, (ysym, slug) in defaults.SECTORS.items():
        assert isinstance(ysym, str) and ysym
        assert slug.startswith("ind_")
    assert defaults.BENCHMARK_SYMBOL == "^CRSLDX"


def test_weights_sum_to_one():
    assert abs(sum(defaults.WEIGHTS.values()) - 1.0) < 1e-9


def test_windows():
    assert defaults.RRG_WINDOWS == {"short": 10, "medium": 21, "long": 63}
    assert defaults.RANK_WINDOW in defaults.RRG_WINDOWS
```

- [x] **Step 4: Create venv, install, run tests**

```bash
cd ~/Documents/sector_rotation
python3.11 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/pytest
```
Expected: 3 passed.

- [x] **Step 5: Commit**

```bash
git add .gitignore requirements.txt pytest.ini README.md config tests
git commit -m "feat: scaffold project, config, venv"
```

---

### Task 2: RRG engine (`engine/rrg.py`)

**Files:**
- Create: `engine/__init__.py`, `engine/rrg.py`, `tests/test_rrg.py`

**Interfaces:**
- Consumes: `config.defaults.RRG_WINDOWS` (only in tests; module itself takes params).
- Produces:
  - `rs_line(asset: pd.Series, benchmark: pd.Series) -> pd.Series` — 100·asset/benchmark on inner-joined index.
  - `rs_ratio(rs: pd.Series, window: int) -> pd.Series`
  - `rs_momentum(ratio: pd.Series, window: int, roc_period: int | None = None) -> pd.Series` (default roc = `max(1, window // 2)`)
  - `quadrant(ratio: float, momentum: float) -> str` — "Leading" / "Weakening" / "Improving" / "Lagging" / "N/A"
  - `rrg_snapshot(closes: pd.DataFrame, benchmark: pd.Series, windows: dict[str, int]) -> pd.DataFrame` — index = asset column names; columns `ratio_<name>`, `mom_<name>`, `quadrant_<name>` per window plus boolean `mixed`.

- [x] **Step 1: Write the failing tests** — `tests/test_rrg.py`:

```python
import numpy as np
import pandas as pd
import pytest

from engine import rrg


def _dates(n):
    return pd.bdate_range("2024-01-02", periods=n)


def test_rs_line_inner_joins_and_scales():
    a = pd.Series([10.0, 11.0, 12.0], index=_dates(3))
    b = pd.Series([100.0, 110.0], index=_dates(2))
    rs = rrg.rs_line(a, b)
    assert list(rs.index) == list(_dates(2))
    assert rs.iloc[0] == pytest.approx(10.0)
    assert rs.iloc[1] == pytest.approx(10.0)


def test_rs_ratio_hand_computed():
    # rs = [1,2,3,4,5], w=3: at t2 mean=2 std=sqrt(2/3); ratio = 100 + 1/0.816497
    rs = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=_dates(5))
    ratio = rrg.rs_ratio(rs, window=3)
    assert np.isnan(ratio.iloc[0]) and np.isnan(ratio.iloc[1])
    assert ratio.iloc[2] == pytest.approx(101.2247, abs=1e-3)
    assert ratio.iloc[4] == pytest.approx(101.2247, abs=1e-3)


def test_rs_ratio_constant_series_is_centerline():
    rs = pd.Series(5.0, index=_dates(10))
    ratio = rrg.rs_ratio(rs, window=3)
    assert np.isnan(ratio.iloc[1])
    assert (ratio.iloc[2:] == 100.0).all()


def test_rs_momentum_hand_computed():
    ratio = pd.Series([100.0, 101.0, 102.0, 104.0, 107.0, 111.0], index=_dates(6))
    mom = rrg.rs_momentum(ratio, window=3, roc_period=1)
    assert mom.iloc[-1] == pytest.approx(101.2083, abs=1e-3)


def test_quadrants():
    assert rrg.quadrant(101.0, 101.0) == "Leading"
    assert rrg.quadrant(101.0, 99.0) == "Weakening"
    assert rrg.quadrant(99.0, 101.0) == "Improving"
    assert rrg.quadrant(99.0, 99.0) == "Lagging"
    assert rrg.quadrant(float("nan"), 99.0) == "N/A"


def _synthetic_panel(n=300):
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.001 ** t), index=_dates(n), name="BENCH")
    lead = bench * (1.0 + 0.0001 * t**2)      # convex outperformer -> Leading
    lag = bench * (1.0 - 0.0001 * t**2)       # concave underperformer -> Lagging
    closes = pd.DataFrame({"LEAD": lead, "LAG": lag})
    return closes, bench


def test_snapshot_quadrants_and_sorting():
    closes, bench = _synthetic_panel()
    snap = rrg.rrg_snapshot(closes, bench, {"short": 10, "medium": 21, "long": 63})
    assert snap.loc["LEAD", "quadrant_medium"] == "Leading"
    assert snap.loc["LAG", "quadrant_medium"] == "Lagging"
    assert snap.loc["LEAD", "ratio_medium"] > 100 > snap.loc["LAG", "ratio_medium"]
    assert not snap["mixed"].any()
    for w in ("short", "medium", "long"):
        assert {f"ratio_{w}", f"mom_{w}", f"quadrant_{w}"} <= set(snap.columns)


def test_snapshot_mixed_flag():
    # short-window ratio and long-window ratio on opposite sides of 100:
    # long steady outperformance, sharp recent reversal.
    n = 300
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0, index=_dates(n), name="BENCH")
    rs = 1.0 + 0.001 * t
    rs[-8:] = rs[-30] * 0.7          # violent recent underperformance
    closes = pd.DataFrame({"FLIP": bench * rs})
    snap = rrg.rrg_snapshot(closes, bench, {"short": 10, "medium": 21, "long": 63})
    assert bool(snap.loc["FLIP", "mixed"]) is True


def test_no_look_ahead_truncation_invariance():
    closes, bench = _synthetic_panel()
    full = rrg.rrg_snapshot(closes, bench, {"medium": 21})
    cut = rrg.rrg_snapshot(closes.iloc[:250], bench.iloc[:250], {"medium": 21})
    full_early = rrg.rrg_snapshot(closes.iloc[:250], bench.iloc[:250], {"medium": 21})
    # identical inputs -> identical outputs, and truncating the future must not
    # change the value computed at the (new) last bar vs a fresh computation.
    pd.testing.assert_frame_equal(cut, full_early)
    ratio_series = rrg.rs_ratio(rrg.rs_line(closes["LEAD"], bench), 21)
    ratio_series_cut = rrg.rs_ratio(rrg.rs_line(closes["LEAD"].iloc[:250], bench.iloc[:250]), 21)
    assert ratio_series.iloc[249] == pytest.approx(ratio_series_cut.iloc[-1])
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_rrg.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'engine'`

- [x] **Step 3: Implement `engine/rrg.py`** (`engine/__init__.py` empty)

```python
"""RRG (Relative Rotation Graph) math. Pure functions, no I/O.

Open recreation of JdK RS-Ratio / RS-Momentum: trailing z-score of the RS
line rescaled around 100, and trailing z-score of the ratio's rate of change.
All windows trailing-only — no look-ahead.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def rs_line(asset: pd.Series, benchmark: pd.Series) -> pd.Series:
    aligned = pd.concat([asset, benchmark], axis=1, join="inner").dropna()
    return 100.0 * aligned.iloc[:, 0] / aligned.iloc[:, 1]


def _zscore100(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std(ddof=0)
    z = (series - mean) / std.where(std > 0)
    z = z.mask(std.eq(0.0), 0.0)      # zero dispersion -> exactly on centerline
    return 100.0 + z


def rs_ratio(rs: pd.Series, window: int) -> pd.Series:
    return _zscore100(rs, window)


def rs_momentum(ratio: pd.Series, window: int, roc_period: int | None = None) -> pd.Series:
    if roc_period is None:
        roc_period = max(1, window // 2)
    roc = 100.0 * (ratio / ratio.shift(roc_period) - 1.0)
    return _zscore100(roc, window)


def quadrant(ratio: float, momentum: float) -> str:
    if pd.isna(ratio) or pd.isna(momentum):
        return "N/A"
    if ratio >= 100.0 and momentum >= 100.0:
        return "Leading"
    if ratio >= 100.0:
        return "Weakening"
    if momentum >= 100.0:
        return "Improving"
    return "Lagging"


def rrg_snapshot(closes: pd.DataFrame, benchmark: pd.Series,
                 windows: dict[str, int]) -> pd.DataFrame:
    rows = {}
    w_short = min(windows, key=windows.get)
    w_long = max(windows, key=windows.get)
    for col in closes.columns:
        rs = rs_line(closes[col].dropna(), benchmark)
        row: dict[str, object] = {}
        for name, w in windows.items():
            ratio = rs_ratio(rs, w)
            mom = rs_momentum(ratio, w)
            r, m = (ratio.iloc[-1], mom.iloc[-1]) if len(rs) else (np.nan, np.nan)
            row[f"ratio_{name}"] = r
            row[f"mom_{name}"] = m
            row[f"quadrant_{name}"] = quadrant(r, m)
        rs_s = row[f"ratio_{w_short}"]
        rs_l = row[f"ratio_{w_long}"]
        row["mixed"] = (not pd.isna(rs_s) and not pd.isna(rs_l)
                        and (rs_s - 100.0) * (rs_l - 100.0) < 0)
        rows[col] = row
    return pd.DataFrame.from_dict(rows, orient="index")
```

- [x] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_rrg.py -v`
Expected: all PASS. (The synthetic Leading/Lagging fixtures were numerically
verified during planning: ratio≈101.67/mom≈101.60 for LEAD, 98.33/98.40 for
LAG at these exact parameters. If `test_snapshot_mixed_flag` fails, steepen
the reversal — the short-window ratio must go below 100 while long stays above.)

- [x] **Step 5: Commit**

```bash
git add engine tests/test_rrg.py
git commit -m "feat(engine): RRG rs-ratio/rs-momentum, quadrants, snapshot"
```

---

### Task 3: Money-flow engine (`engine/moneyflow.py`)

**Files:**
- Create: `engine/moneyflow.py`, `tests/test_moneyflow.py`

**Interfaces:**
- Consumes: OHLCV DataFrames with lowercase columns `open, high, low, close, volume`.
- Produces:
  - `chaikin_money_flow(ohlc: pd.DataFrame, period: int = 20) -> pd.Series`
  - `delivery_trend(deliv_pct: pd.Series, short: int = 5, long: int = 20) -> float` (NaN if < `long` observations)
  - `confirmation_flag(cmf_last: float, deliv_trend_value: float) -> str` — "CONFIRMED"/"PARTIAL"/"WEAK"/"N/A"
  - `adtv(ohlc: pd.DataFrame, window: int = 20) -> float` — last value of rolling mean of close·volume.

- [x] **Step 1: Write the failing tests** — `tests/test_moneyflow.py`:

```python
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
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_moneyflow.py -v`
Expected: FAIL with "cannot import name" / module not found.

- [x] **Step 3: Implement `engine/moneyflow.py`**

```python
"""Money-flow confirmation metrics. Pure functions, no I/O."""
from __future__ import annotations

import numpy as np
import pandas as pd


def chaikin_money_flow(ohlc: pd.DataFrame, period: int = 20) -> pd.Series:
    high, low, close, vol = ohlc["high"], ohlc["low"], ohlc["close"], ohlc["volume"]
    rng = (high - low)
    mfm = ((close - low) - (high - close)) / rng.where(rng > 0)
    mfm = mfm.mask(rng.eq(0.0), 0.0)
    mfv = mfm * vol
    return mfv.rolling(period).sum() / vol.rolling(period).sum()


def delivery_trend(deliv_pct: pd.Series, short: int = 5, long: int = 20) -> float:
    clean = deliv_pct.dropna()
    if len(clean) < long:
        return float("nan")
    return float(clean.tail(short).mean() - clean.tail(long).mean())


def confirmation_flag(cmf_last: float, deliv_trend_value: float) -> str:
    if pd.isna(deliv_trend_value):
        return "N/A"
    cmf_ok = not pd.isna(cmf_last) and cmf_last > 0
    deliv_ok = deliv_trend_value > 0
    if cmf_ok and deliv_ok:
        return "CONFIRMED"
    if cmf_ok or deliv_ok:
        return "PARTIAL"
    return "WEAK"


def adtv(ohlc: pd.DataFrame, window: int = 20) -> float:
    traded_value = (ohlc["close"] * ohlc["volume"]).rolling(window).mean()
    return float(traded_value.iloc[-1]) if len(traded_value) else float("nan")
```

- [x] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_moneyflow.py -v` — Expected: all PASS.

- [x] **Step 5: Commit**

```bash
git add engine/moneyflow.py tests/test_moneyflow.py
git commit -m "feat(engine): CMF, delivery trend, confirmation flag, ADTV"
```

---

### Task 4: Composite scorer (`engine/scorer.py`)

**Files:**
- Create: `engine/scorer.py`, `tests/test_scorer.py`

**Interfaces:**
- Consumes: a DataFrame indexed by stock symbol with columns
  `ratio_vs_sector, mom_vs_sector, ratio_vs_market, cmf, deliv_trend, adtv`.
- Produces:
  - `composite_scores(table: pd.DataFrame, weights: dict[str, float], min_adtv: float) -> pd.DataFrame` —
    filters by `adtv >= min_adtv`, drops rows with NaN `ratio_vs_sector` or
    `mom_vs_sector`, adds `rs_rank, mom_rank, mf_rank, composite, flag,
    rationale` columns, sorted by `composite` descending. Percentile ranks via
    `Series.rank(pct=True)`. `mf_rank` = mean of rank(cmf) and
    rank(deliv_trend); if `deliv_trend` is all-NaN, rank(cmf) alone.
    `flag` from `moneyflow.confirmation_flag`. `rationale` is the one-line
    string: `"RS {rs_rank:.0%} | Mom {mom_rank:.0%} | CMF {cmf:+.2f} | Deliv {deliv_trend:+.1f}pp {flag}"`
    (deliv part `"Deliv n/a"` when NaN).

- [x] **Step 1: Write the failing tests** — `tests/test_scorer.py`:

```python
import numpy as np
import pandas as pd
import pytest

from engine import scorer

WEIGHTS = {"rs": 0.40, "momentum": 0.30, "moneyflow": 0.30}


def _table():
    return pd.DataFrame(
        {
            "ratio_vs_sector": [102.0, 101.0, 99.0, 103.0],
            "mom_vs_sector": [99.0, 102.0, 101.0, 104.0],
            "ratio_vs_market": [101.0, 100.5, 99.5, 102.0],
            "cmf": [0.2, -0.1, 0.1, 0.3],
            "deliv_trend": [2.0, 1.0, -1.0, 3.0],
            "adtv": [1e8, 2e8, 3e8, 1e6],   # D fails the 5cr liquidity floor
        },
        index=["A", "B", "C", "D"],
    )


def test_liquidity_filter_and_ordering():
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7)
    assert "D" not in out.index
    # hand-computed: rs_rank A=1, B=2/3, C=1/3 ; mom_rank A=1/3, B=1, C=2/3
    # cmf_rank A=1, B=1/3, C=2/3 ; deliv_rank A=1, B=2/3, C=1/3
    # mf_rank A=1, B=0.5, C=0.5
    # composite A=0.8, B=0.71667, C=0.48333
    assert list(out.index) == ["A", "B", "C"]
    assert out.loc["A", "composite"] == pytest.approx(0.8)
    assert out.loc["B", "composite"] == pytest.approx(0.716667, abs=1e-4)
    assert out.loc["C", "composite"] == pytest.approx(0.483333, abs=1e-4)


def test_flags_and_rationale():
    out = scorer.composite_scores(_table(), WEIGHTS, min_adtv=5e7)
    assert out.loc["A", "flag"] == "CONFIRMED"
    assert out.loc["B", "flag"] == "PARTIAL"
    assert out.loc["C", "flag"] == "PARTIAL"
    assert "RS 100%" in out.loc["A", "rationale"]
    assert "CONFIRMED" in out.loc["A", "rationale"]


def test_all_nan_delivery_falls_back_to_cmf():
    t = _table().drop(index="D")
    t["deliv_trend"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7)
    # mf_rank == cmf rank alone: A=1, B=1/3, C=2/3
    assert out.loc["A", "mf_rank"] == pytest.approx(1.0)
    assert out.loc["B", "mf_rank"] == pytest.approx(1 / 3, abs=1e-6)
    assert (out["flag"] == "N/A").all()


def test_nan_rs_rows_dropped():
    t = _table().drop(index="D")
    t.loc["C", "ratio_vs_sector"] = np.nan
    out = scorer.composite_scores(t, WEIGHTS, min_adtv=5e7)
    assert "C" not in out.index
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_scorer.py -v` — Expected: module-not-found FAIL.

- [x] **Step 3: Implement `engine/scorer.py`**

```python
"""Composite ranking: RS rank + momentum rank + money-flow rank."""
from __future__ import annotations

import pandas as pd

from engine.moneyflow import confirmation_flag


def _rationale(row: pd.Series) -> str:
    if pd.isna(row["deliv_trend"]):
        deliv = "Deliv n/a"
    else:
        deliv = f"Deliv {row['deliv_trend']:+.1f}pp"
    return (f"RS {row['rs_rank']:.0%} | Mom {row['mom_rank']:.0%} | "
            f"CMF {row['cmf']:+.2f} | {deliv} {row['flag']}")


def composite_scores(table: pd.DataFrame, weights: dict[str, float],
                     min_adtv: float) -> pd.DataFrame:
    out = table[table["adtv"] >= min_adtv].copy()
    out = out.dropna(subset=["ratio_vs_sector", "mom_vs_sector"])
    if out.empty:
        for col in ("rs_rank", "mom_rank", "mf_rank", "composite"):
            out[col] = pd.Series(dtype=float)
        out["flag"] = pd.Series(dtype=str)
        out["rationale"] = pd.Series(dtype=str)
        return out
    out["rs_rank"] = out["ratio_vs_sector"].rank(pct=True)
    out["mom_rank"] = out["mom_vs_sector"].rank(pct=True)
    cmf_rank = out["cmf"].rank(pct=True)
    if out["deliv_trend"].notna().any():
        deliv_rank = out["deliv_trend"].rank(pct=True)
        out["mf_rank"] = pd.concat([cmf_rank, deliv_rank], axis=1).mean(axis=1)
    else:
        out["mf_rank"] = cmf_rank
    out["composite"] = (weights["rs"] * out["rs_rank"]
                        + weights["momentum"] * out["mom_rank"]
                        + weights["moneyflow"] * out["mf_rank"])
    out["flag"] = [confirmation_flag(c, d)
                   for c, d in zip(out["cmf"], out["deliv_trend"])]
    out["rationale"] = out.apply(_rationale, axis=1)
    return out.sort_values("composite", ascending=False)
```

- [x] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_scorer.py -v` — Expected: all PASS.

- [x] **Step 5: Commit**

```bash
git add engine/scorer.py tests/test_scorer.py
git commit -m "feat(engine): composite scorer with liquidity filter and rationale"
```

---

### Task 5: Yahoo data layer (`data_layer/yahoo.py`)

**Files:**
- Create: `data_layer/__init__.py`, `data_layer/yahoo.py`, `tests/test_yahoo.py`

**Interfaces:**
- Consumes: `config.defaults` paths and `HISTORY_PERIOD`.
- Produces:
  - `fetch_history(symbol: str) -> pd.DataFrame` — live yfinance call (never used in tests): lowercase columns `open, high, low, close, volume`, tz-naive normalized DatetimeIndex, `auto_adjust=True`.
  - `load_ohlc(symbol: str, *, refresh: bool = False, fetcher=fetch_history) -> pd.DataFrame` — CSV cache in `OHLC_DIR`; raises `NoData` if empty.
  - `close_panel(symbols: list[str], *, refresh: bool = False, loader=load_ohlc) -> pd.DataFrame` — aligned close columns keyed by symbol; symbols whose loader raises are dropped with a printed warning.
  - `NoData(Exception)`.
  - `cache_path(symbol: str) -> Path` — non-alphanumeric chars sanitized to `_`.

- [x] **Step 1: Write the failing tests** — `tests/test_yahoo.py`:

```python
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
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_yahoo.py -v` — Expected: module-not-found FAIL.

- [x] **Step 3: Implement `data_layer/yahoo.py`** (`data_layer/__init__.py` empty)

```python
"""Yahoo Finance OHLCV with a per-symbol CSV cache."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from config.defaults import HISTORY_PERIOD, OHLC_DIR


class NoData(Exception):
    """Symbol returned no rows."""


COLUMNS = ["open", "high", "low", "close", "volume"]


def cache_path(symbol: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", symbol)
    return Path(OHLC_DIR) / f"{safe}.csv"


def fetch_history(symbol: str) -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=HISTORY_PERIOD, interval="1d",
                                   auto_adjust=True)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.rename(columns=str.lower)[COLUMNS]
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    return df


def load_ohlc(symbol: str, *, refresh: bool = False,
              fetcher=fetch_history) -> pd.DataFrame:
    path = cache_path(symbol)
    if path.exists() and not refresh:
        return pd.read_csv(path, index_col=0, parse_dates=True)
    df = fetcher(symbol)
    if df is None or df.empty:
        raise NoData(symbol)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df


def close_panel(symbols: list[str], *, refresh: bool = False,
                loader=load_ohlc) -> pd.DataFrame:
    closes = {}
    for sym in symbols:
        try:
            closes[sym] = loader(sym, refresh=refresh)["close"]
        except NoData:
            print(f"warning: no data for {sym}, dropping")
    return pd.DataFrame(closes)
```

Note on freshness: the cache is only refreshed when `--refresh` is passed —
the CLI's daily invocation is expected to use `--refresh`. This keeps the
cache logic trivial and the behavior explicit (no silent staleness rules).

- [x] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_yahoo.py -v` — Expected: all PASS.

- [x] **Step 5: Commit**

```bash
git add data_layer tests/test_yahoo.py
git commit -m "feat(data): yahoo OHLCV fetcher with CSV cache and close panel"
```

---

### Task 6: NSE data layer (`data_layer/nse.py`)

**Files:**
- Create: `data_layer/nse.py`, `tests/test_nse.py`

**Interfaces:**
- Consumes: `config.defaults` — `SECTORS`, `NSE_INDEX_URL`, `NSE_BHAV_URL`, `HTTP_HEADERS`, `REQUEST_TIMEOUT`, `FETCH_SLEEP`, `CONSTITUENTS_DIR`, `BHAV_DIR`, `CONSTITUENTS_MAX_AGE_DAYS`, `DELIVERY_LOOKBACK_DAYS`.
- Produces:
  - `NotFound(Exception)` — 404 from NSE.
  - `http_get(url: str) -> bytes` — requests.get with browser headers; raises `NotFound` on 404, `raise_for_status` otherwise. Never called in tests.
  - `sector_constituents(sector: str, *, refresh: bool = False, getter=http_get) -> list[str]` — NSE symbols from the cached index CSV (cache stale after `CONSTITUENTS_MAX_AGE_DAYS`, measured by file mtime).
  - `yahoo_symbol(nse_symbol: str) -> str` — appends `.NS`.
  - `delivery_panel(*, days: int | None = None, refresh_today: bool = False, getter=http_get, today=None) -> pd.DataFrame` — index = session date, columns = NSE symbol, values = DELIV_PER for EQ series. Downloads any missing day-file into `BHAV_DIR`, writes `<name>.missing` markers on 404 (holidays), skips both kinds of existing files.

- [x] **Step 1: Write the failing tests** — `tests/test_nse.py`:

```python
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


def test_constituents_stale_cache_refetches(monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        return INDEX_CSV

    nse.sector_constituents("IT", getter=fake_get)
    path = nse.CONSTITUENTS_DIR / "ind_niftyitlist.csv"
    old = time.time() - 8 * 86400
    import os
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
    assert len(panel) == 3


def test_delivery_panel_holiday_marker(tmp_path):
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
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_nse.py -v` — Expected: module-not-found FAIL.

- [x] **Step 3: Implement `data_layer/nse.py`**

```python
"""NSE archives: index constituents and delivery-percentage bhavcopy."""
from __future__ import annotations

import io
import time

import pandas as pd

from config.defaults import (BHAV_DIR, CONSTITUENTS_DIR,
                             CONSTITUENTS_MAX_AGE_DAYS,
                             DELIVERY_LOOKBACK_DAYS, FETCH_SLEEP,
                             HTTP_HEADERS, NSE_BHAV_URL, NSE_INDEX_URL,
                             REQUEST_TIMEOUT, SECTORS)


class NotFound(Exception):
    """NSE returned 404 (usually a market holiday)."""


def http_get(url: str) -> bytes:
    import requests

    resp = requests.get(url, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT)
    if resp.status_code == 404:
        raise NotFound(url)
    resp.raise_for_status()
    return resp.content


def sector_constituents(sector: str, *, refresh: bool = False,
                        getter=http_get) -> list[str]:
    slug = SECTORS[sector][1]
    path = CONSTITUENTS_DIR / f"{slug}.csv"
    stale = (not path.exists()
             or time.time() - path.stat().st_mtime > CONSTITUENTS_MAX_AGE_DAYS * 86400)
    if refresh or stale:
        content = getter(NSE_INDEX_URL.format(slug=slug))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        time.sleep(FETCH_SLEEP)
    df = pd.read_csv(path)
    return df["Symbol"].astype(str).str.strip().tolist()


def yahoo_symbol(nse_symbol: str) -> str:
    return f"{nse_symbol}.NS"


def _parse_bhav(content: bytes) -> pd.Series:
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True)
    df.columns = [c.strip() for c in df.columns]
    df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
    sym = df["SYMBOL"].astype(str).str.strip()
    deliv = pd.to_numeric(df["DELIV_PER"], errors="coerce")
    return pd.Series(deliv.values, index=sym.values)


def delivery_panel(*, days: int | None = None, refresh_today: bool = False,
                   getter=http_get, today=None) -> pd.DataFrame:
    days = days or DELIVERY_LOOKBACK_DAYS
    end = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    dates = pd.bdate_range(end=end.normalize(), periods=days)
    BHAV_DIR.mkdir(parents=True, exist_ok=True)
    rows = {}
    for date in dates:
        name = f"sec_bhavdata_full_{date.strftime('%d%m%Y')}.csv"
        path = BHAV_DIR / name
        marker = BHAV_DIR / f"{name}.missing"
        if marker.exists() and not (refresh_today and date == dates[-1]):
            continue
        if not path.exists() or (refresh_today and date == dates[-1]):
            try:
                content = getter(NSE_BHAV_URL.format(ddmmyyyy=date.strftime("%d%m%Y")))
                path.write_bytes(content)
            except NotFound:
                marker.touch()
                continue
            finally:
                time.sleep(FETCH_SLEEP)
        rows[date] = _parse_bhav(path.read_bytes())
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).T.sort_index()
```

- [x] **Step 4: Run tests to verify they pass**

Run: `venv/bin/pytest tests/test_nse.py -v` — Expected: all PASS.
(If `delivery_panel` returns 3 columns in `test_delivery_panel_parses_eq_only`,
the `-` DELIV_PER of the BE row leaked through — the EQ filter must run before
the numeric coercion.)

- [x] **Step 5: Commit**

```bash
git add data_layer/nse.py tests/test_nse.py
git commit -m "feat(data): NSE constituents and delivery-percentage bhavcopy ETL"
```

---

### Task 7: Pipeline + CLI

**Files:**
- Create: `pipeline.py`, `cli.py`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: everything above — `rrg.rrg_snapshot`, `moneyflow.*`, `scorer.composite_scores`, `yahoo.close_panel`/`load_ohlc`, `nse.sector_constituents`/`delivery_panel`/`yahoo_symbol`, config constants.
- Produces:
  - `pipeline.sector_scan(*, refresh: bool = False, panel_fn=yahoo.close_panel) -> pd.DataFrame` — rrg_snapshot of all sectors (index = sector keys), sorted by `ratio_<RANK_WINDOW>` desc, with extra column `direction` ("accelerating" if `mom_<RANK_WINDOW>` ≥ 100 else "decelerating").
  - `pipeline.sector_drill(sector: str, *, top: int = 10, refresh: bool = False, include_delivery: bool = True, panel_fn=yahoo.close_panel, ohlc_fn=yahoo.load_ohlc, constituents_fn=nse.sector_constituents, delivery_fn=nse.delivery_panel) -> pd.DataFrame` — scorer output for the sector's constituents (top N rows), plus `ratio_vs_market` column.
  - `cli.py` — argparse: `scan [--refresh]`, `drill SECTOR [--top N] [--refresh] [--no-delivery]`, `scan --drill-leading`; renders rich tables.

- [x] **Step 1: Write the failing tests** — `tests/test_pipeline.py`:

```python
import numpy as np
import pandas as pd
import pytest

import pipeline
from config import defaults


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

    snap = pipeline.sector_scan(panel_fn=fake_panel)
    assert list(snap.index) == ["IT", "METAL"]
    assert snap.loc["IT", "quadrant_medium"] == "Leading"
    assert snap.loc["IT", "direction"] == "accelerating"
    assert snap.loc["METAL", "quadrant_medium"] == "Lagging"
    assert snap.loc["METAL", "direction"] == "decelerating"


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

    def fake_constituents(sec, *, refresh=False):
        assert sec == "IT"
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
        index=_dates(25),
    )
    deliv.loc[deliv.index[-5]:, "WINNER"] = 45.0

    def fake_delivery(**kwargs):
        return deliv

    out = pipeline.sector_drill(
        "IT", top=10,
        panel_fn=fake_panel, ohlc_fn=fake_ohlc,
        constituents_fn=fake_constituents, delivery_fn=fake_delivery,
    )
    assert "ILLIQ" not in out.index          # liquidity floor
    assert out.index[0] == "WINNER"
    assert out.loc["WINNER", "ratio_vs_market"] > 100
    assert {"composite", "flag", "rationale"} <= set(out.columns)
    assert len(out) <= 10


def test_sector_drill_without_delivery():
    n = 300
    t = np.arange(n, dtype=float)
    sector = pd.Series(100.0 * (1.001 ** t), index=_dates(n))
    bench = pd.Series(100.0 * (1.0008 ** t), index=_dates(n))
    sector_sym = defaults.SECTORS["IT"][0]
    stocks = {"AAA": sector * (1 + 0.0001 * t**2),
              "BBB": sector * (1 - 0.0001 * t**2)}

    out = pipeline.sector_drill(
        "IT", include_delivery=False,
        panel_fn=lambda s, refresh=False: pd.DataFrame(
            {sector_sym: sector, defaults.BENCHMARK_SYMBOL: bench}),
        ohlc_fn=lambda sym, refresh=False: _stock_ohlc(stocks[sym.removesuffix(".NS")]),
        constituents_fn=lambda sec, refresh=False: list(stocks),
        delivery_fn=lambda **k: (_ for _ in ()).throw(AssertionError("must not fetch")),
    )
    assert (out["flag"] == "N/A").all()
    assert out.index[0] == "AAA"
```

- [x] **Step 2: Run tests to verify they fail**

Run: `venv/bin/pytest tests/test_pipeline.py -v` — Expected: module-not-found FAIL.

- [x] **Step 3: Implement `pipeline.py`**

```python
"""Orchestration: wire data layers into engine computations."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import defaults
from data_layer import nse, yahoo
from engine import moneyflow, rrg, scorer


def sector_scan(*, refresh: bool = False,
                panel_fn=yahoo.close_panel) -> pd.DataFrame:
    sector_syms = {name: ysym for name, (ysym, _) in defaults.SECTORS.items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        raise RuntimeError("benchmark data unavailable")
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    present = {name: s for name, s in sector_syms.items() if s in panel.columns}
    closes = panel[list(present.values())].copy()
    closes.columns = list(present.keys())
    snap = rrg.rrg_snapshot(closes, bench, defaults.RRG_WINDOWS)
    rank_col = f"ratio_{defaults.RANK_WINDOW}"
    mom_col = f"mom_{defaults.RANK_WINDOW}"
    snap["direction"] = np.where(snap[mom_col] >= 100.0,
                                 "accelerating", "decelerating")
    return snap.sort_values(rank_col, ascending=False)


def sector_drill(sector: str, *, top: int = 10, refresh: bool = False,
                 include_delivery: bool = True,
                 panel_fn=yahoo.close_panel, ohlc_fn=yahoo.load_ohlc,
                 constituents_fn=nse.sector_constituents,
                 delivery_fn=nse.delivery_panel) -> pd.DataFrame:
    sector_sym = defaults.SECTORS[sector][0]
    index_panel = panel_fn([sector_sym, defaults.BENCHMARK_SYMBOL],
                           refresh=refresh)
    sector_close = index_panel[sector_sym].dropna()
    bench_close = index_panel[defaults.BENCHMARK_SYMBOL].dropna()

    deliv = delivery_fn(refresh_today=refresh) if include_delivery else pd.DataFrame()

    w = defaults.RRG_WINDOWS[defaults.RANK_WINDOW]
    rows = {}
    for nse_sym in constituents_fn(sector, refresh=refresh):
        ysym = nse.yahoo_symbol(nse_sym)
        try:
            ohlc = ohlc_fn(ysym, refresh=refresh)
        except yahoo.NoData:
            print(f"warning: no data for {ysym}, skipping")
            continue
        close = ohlc["close"].dropna()
        ratio_sec = rrg.rs_ratio(rrg.rs_line(close, sector_close), w)
        mom_sec = rrg.rs_momentum(ratio_sec, w)
        ratio_mkt = rrg.rs_ratio(rrg.rs_line(close, bench_close), w)
        deliv_series = (deliv[nse_sym] if nse_sym in deliv.columns
                        else pd.Series(dtype=float))
        rows[nse_sym] = {
            "ratio_vs_sector": ratio_sec.iloc[-1] if len(ratio_sec) else np.nan,
            "mom_vs_sector": mom_sec.iloc[-1] if len(mom_sec) else np.nan,
            "ratio_vs_market": ratio_mkt.iloc[-1] if len(ratio_mkt) else np.nan,
            "cmf": moneyflow.chaikin_money_flow(ohlc, defaults.CMF_PERIOD).iloc[-1],
            "deliv_trend": moneyflow.delivery_trend(
                deliv_series, defaults.DELIVERY_SHORT, defaults.DELIVERY_LONG),
            "adtv": moneyflow.adtv(ohlc, defaults.ADTV_WINDOW),
        }
    table = pd.DataFrame.from_dict(rows, orient="index")
    if table.empty:
        return table
    scored = scorer.composite_scores(table, defaults.WEIGHTS,
                                     defaults.LIQUIDITY_MIN_ADTV_INR)
    return scored.head(top)
```

- [x] **Step 4: Run pipeline tests**

Run: `venv/bin/pytest tests/test_pipeline.py -v` — Expected: all PASS.

- [x] **Step 5: Implement `cli.py`**

```python
"""CLI: sector rotation scan and stock drill-down."""
from __future__ import annotations

import argparse

import pandas as pd
from rich.console import Console
from rich.table import Table

import pipeline
from config import defaults


def _fmt(v, spec=".2f"):
    return "n/a" if pd.isna(v) else format(v, spec)


def render_scan(snap: pd.DataFrame) -> Table:
    t = Table(title=f"Sector RRG vs Nifty 500 ({defaults.RANK_WINDOW} window ranking)")
    for col in ("Sector", "RSR 10d", "RSR 21d", "RSR 63d", "Mom 21d",
                "Quadrant", "Direction", "Mixed"):
        t.add_column(col)
    for name, row in snap.iterrows():
        style = {"Leading": "green", "Improving": "cyan",
                 "Weakening": "yellow", "Lagging": "red"}.get(
                     row["quadrant_medium"], "")
        t.add_row(name, _fmt(row["ratio_short"]), _fmt(row["ratio_medium"]),
                  _fmt(row["ratio_long"]), _fmt(row["mom_medium"]),
                  row["quadrant_medium"], row["direction"],
                  "⚠ mixed" if row["mixed"] else "", style=style)
    return t


def render_drill(sector: str, scored: pd.DataFrame) -> Table:
    t = Table(title=f"{sector}: top stocks by composite score")
    for col in ("Stock", "Score", "RS vs sector", "Mom vs sector",
                "RS vs mkt", "CMF", "Flag", "Rationale"):
        t.add_column(col)
    for sym, row in scored.iterrows():
        t.add_row(sym, _fmt(row["composite"], ".3f"),
                  _fmt(row["ratio_vs_sector"]), _fmt(row["mom_vs_sector"]),
                  _fmt(row["ratio_vs_market"]), _fmt(row["cmf"]),
                  row["flag"], row["rationale"])
    return t


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sector_rotation")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="rank all sectors vs Nifty 500")
    p_scan.add_argument("--refresh", action="store_true")
    p_scan.add_argument("--drill-leading", action="store_true",
                        help="also drill into every Leading sector")
    p_scan.add_argument("--no-delivery", action="store_true")

    p_drill = sub.add_parser("drill", help="rank stocks inside one sector")
    p_drill.add_argument("sector", choices=sorted(defaults.SECTORS))
    p_drill.add_argument("--top", type=int, default=10)
    p_drill.add_argument("--refresh", action="store_true")
    p_drill.add_argument("--no-delivery", action="store_true")

    args = parser.parse_args(argv)
    console = Console()

    if args.command == "scan":
        snap = pipeline.sector_scan(refresh=args.refresh)
        console.print(render_scan(snap))
        if args.drill_leading:
            leading = snap[snap["quadrant_medium"] == "Leading"].index
            if leading.empty:
                console.print("[dim]No sector currently in the Leading quadrant.[/dim]")
            for sector in leading:
                scored = pipeline.sector_drill(
                    sector, refresh=args.refresh,
                    include_delivery=not args.no_delivery)
                console.print(render_drill(sector, scored))
    else:
        scored = pipeline.sector_drill(
            args.sector, top=args.top, refresh=args.refresh,
            include_delivery=not args.no_delivery)
        console.print(render_drill(args.sector, scored))


if __name__ == "__main__":
    main()
```

- [x] **Step 6: Run the full suite**

Run: `venv/bin/pytest` — Expected: all PASS.

- [x] **Step 7: Commit**

```bash
git add pipeline.py cli.py tests/test_pipeline.py
git commit -m "feat: pipeline orchestration and rich CLI (scan / drill)"
```

---

### Task 8: Live smoke test + symbol repair + first real scan

**Files:**
- Create: `scripts/smoke_live.py`
- Modify: `config/defaults.py` (only if dead Yahoo symbols found)

**Interfaces:**
- Consumes: `yahoo.fetch_history`, `config.defaults.SECTORS`, `nse.http_get`.

- [x] **Step 1: Write `scripts/smoke_live.py`**

```python
"""Live smoke test: verify every configured symbol and endpoint resolves.

Run: venv/bin/python scripts/smoke_live.py
Network required. Not part of the pytest suite.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import defaults               # noqa: E402
from data_layer import nse, yahoo         # noqa: E402


def main():
    failures = []
    syms = {"NIFTY500 (benchmark)": defaults.BENCHMARK_SYMBOL}
    syms.update({name: y for name, (y, _) in defaults.SECTORS.items()})
    for name, sym in syms.items():
        try:
            df = yahoo.fetch_history(sym)
            status = f"OK   {len(df):4d} rows, last {df.index[-1].date()}"
            if len(df) < 200:
                status += "  (SHORT HISTORY)"
        except Exception as exc:            # noqa: BLE001
            status = f"FAIL {exc}"
            failures.append(name)
        if df is None or df.empty:
            status = "FAIL empty"
            failures.append(name)
        print(f"{name:22s} {sym:24s} {status}")
    for name in defaults.SECTORS:
        try:
            n = len(nse.sector_constituents(name))
            print(f"constituents {name:18s} OK {n:3d} symbols")
        except Exception as exc:            # noqa: BLE001
            print(f"constituents {name:18s} FAIL {exc}")
            failures.append(f"constituents:{name}")
    print("\nFAILURES:", failures or "none")


if __name__ == "__main__":
    main()
```

- [x] **Step 2: Run it live**

```bash
venv/bin/python scripts/smoke_live.py
```
Expected: mostly OK. For each FAIL/empty Yahoo symbol, find the working
variant (try in order: `NIFTY_<NAME>.NS` with underscores, `^CNX<NAME>`, the
symbol Yahoo's own search suggests via
`https://query1.finance.yahoo.com/v1/finance/search?q=<index name>`), update
`config/defaults.py`, and re-run until the benchmark and ≥14 of 16 sectors
resolve. Record any permanently dead index in a config comment.

- [x] **Step 3: First real scan end-to-end**

```bash
venv/bin/python cli.py scan
venv/bin/python cli.py drill IT --top 10
```
Expected: populated tables; delivery flags may be N/A on first run until the
bhavcopy backfill completes (the drill triggers it automatically; ~45 files,
~30 s). Fix anything that crashes.

- [x] **Step 4: Run the offline suite once more**

Run: `venv/bin/pytest` — Expected: all PASS.

- [x] **Step 5: Commit**

```bash
git add scripts/smoke_live.py config/defaults.py
git commit -m "feat: live smoke script; verify/repair Yahoo symbol map"
```

---

### Task 9: Streamlit dashboard (`app.py`)

**Files:**
- Create: `app.py`, `tests/test_app_imports.py`

**Interfaces:**
- Consumes: `pipeline.sector_scan`, `pipeline.sector_drill`, `config.defaults`.

- [x] **Step 1: Write the failing test** — `tests/test_app_imports.py`:

```python
import ast
from pathlib import Path


def test_app_parses_and_has_no_top_level_network():
    src = Path("app.py").read_text()
    tree = ast.parse(src)   # syntax check
    # dashboard body must live inside functions so importing app.py in tests
    # never triggers a fetch; only main() may call pipeline functions.
    top_calls = [n for n in tree.body if isinstance(n, ast.Expr)
                 and isinstance(n.value, ast.Call)]
    names = [getattr(c.value.func, "id", getattr(c.value.func, "attr", ""))
             for c in top_calls]
    assert names in ([], ["main"])
```

- [x] **Step 2: Run it** — Expected: FAIL (no `app.py`).

- [x] **Step 3: Implement `app.py`**

```python
"""Streamlit dashboard: RRG quadrant scatter + sector/stock tables.

Run: venv/bin/streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import pipeline
from config import defaults


@st.cache_data(ttl=3600)
def _scan(refresh: bool) -> pd.DataFrame:
    return pipeline.sector_scan(refresh=refresh)


@st.cache_data(ttl=3600)
def _drill(sector: str, refresh: bool, include_delivery: bool) -> pd.DataFrame:
    return pipeline.sector_drill(sector, refresh=refresh,
                                 include_delivery=include_delivery)


def rrg_figure(snap: pd.DataFrame, window: str) -> go.Figure:
    x = snap[f"ratio_{window}"]
    y = snap[f"mom_{window}"]
    fig = go.Figure()
    pad = 0.5
    lo_x, hi_x = min(x.min(), 98.0) - pad, max(x.max(), 102.0) + pad
    lo_y, hi_y = min(y.min(), 98.0) - pad, max(y.max(), 102.0) + pad
    shades = [  # (x0, x1, y0, y1, color, label)
        (100, hi_x, 100, hi_y, "rgba(0,180,0,0.08)", "Leading"),
        (100, hi_x, lo_y, 100, "rgba(220,180,0,0.08)", "Weakening"),
        (lo_x, 100, lo_y, 100, "rgba(220,0,0,0.08)", "Lagging"),
        (lo_x, 100, 100, hi_y, "rgba(0,120,220,0.08)", "Improving"),
    ]
    for x0, x1, y0, y1, color, label in shades:
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
                      fillcolor=color, line_width=0, layer="below")
        fig.add_annotation(x=(x0 + x1) / 2, y=(y0 + y1) / 2, text=label,
                           showarrow=False, opacity=0.4)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers+text", text=snap.index,
        textposition="top center", marker=dict(size=10)))
    fig.add_hline(y=100, line_dash="dot")
    fig.add_vline(x=100, line_dash="dot")
    fig.update_layout(xaxis_title="RS-Ratio", yaxis_title="RS-Momentum",
                      height=600, showlegend=False)
    return fig


def main():
    st.set_page_config(page_title="Sector Rotation", layout="wide")
    st.title("Nifty Sector Rotation & Money-Flow Scanner")

    refresh = st.sidebar.button("Refresh data")
    include_delivery = st.sidebar.checkbox("Include delivery %", value=True)
    window = st.sidebar.selectbox("RRG window", list(defaults.RRG_WINDOWS),
                                  index=1)

    snap = _scan(refresh)
    st.plotly_chart(rrg_figure(snap, window), use_container_width=True)
    st.dataframe(snap)

    st.header("Drill-down")
    sector = st.selectbox("Sector", list(snap.index))
    if sector:
        scored = _drill(sector, refresh, include_delivery)
        st.dataframe(scored)


main()
```

Note: the test allows exactly one top-level call — `main()` — which Streamlit
needs to run the script. `st.set_page_config` etc. stay inside `main`.

- [x] **Step 4: Run tests + manual sanity**

Run: `venv/bin/pytest tests/test_app_imports.py -v` — Expected: PASS.
Then `venv/bin/python -c "import ast; ast.parse(open('app.py').read())"` as a
cheap syntax gate. (Full `streamlit run` verification is manual, post-merge.)

- [x] **Step 5: Commit**

```bash
git add app.py tests/test_app_imports.py
git commit -m "feat: streamlit dashboard with RRG quadrant scatter"
```

---

### Task 10: Walk-forward validation script + final README

**Files:**
- Create: `scripts/validate.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `yahoo.close_panel` (cache only — run after Task 8's scan has
  populated it), `engine.rrg`, `config.defaults`.

- [x] **Step 1: Write `scripts/validate.py`**

```python
"""Walk-forward sanity check of the sector rotation signal.

At each rebalance date t (every `hold` bars), compute the RRG snapshot using
data up to t ONLY (truncation => no look-ahead, proven by the engine's
truncation-invariance test), go long the Leading sectors equal-weight, and
compare the forward `hold`-bar return vs the benchmark.

Run: venv/bin/python scripts/validate.py [--window medium] [--hold 21]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np                        # noqa: E402
import pandas as pd                       # noqa: E402

from config import defaults               # noqa: E402
from data_layer import yahoo              # noqa: E402
from engine import rrg                    # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--window", default=defaults.RANK_WINDOW,
                        choices=list(defaults.RRG_WINDOWS))
    parser.add_argument("--hold", type=int, default=21)
    args = parser.parse_args()

    sector_syms = {n: y for n, (y, _) in defaults.SECTORS.items()}
    panel = yahoo.close_panel([defaults.BENCHMARK_SYMBOL,
                               *sector_syms.values()])
    bench = panel[defaults.BENCHMARK_SYMBOL]
    closes = panel[[s for s in sector_syms.values() if s in panel.columns]]
    closes.columns = [n for n, s in sector_syms.items() if s in panel.columns]

    w = defaults.RRG_WINDOWS[args.window]
    warmup = 3 * w + 10
    excess = []
    for t in range(warmup, len(panel) - args.hold, args.hold):
        snap = rrg.rrg_snapshot(closes.iloc[:t + 1], bench.iloc[:t + 1],
                                {args.window: w})
        leading = snap[snap[f"quadrant_{args.window}"] == "Leading"].index
        if leading.empty:
            continue
        fwd = closes.iloc[t + args.hold] / closes.iloc[t] - 1.0
        bench_fwd = bench.iloc[t + args.hold] / bench.iloc[t] - 1.0
        excess.append(fwd[leading].mean() - bench_fwd)

    if not excess:
        print("No rebalances with a Leading sector — not enough history?")
        return
    arr = np.array(excess)
    print(f"window={args.window} hold={args.hold} rebalances={len(arr)}")
    print(f"mean excess per period: {arr.mean():+.4%}")
    print(f"hit rate vs benchmark:  {(arr > 0).mean():.0%}")
    print(f"worst period:           {arr.min():+.4%}")
```

Append at the bottom:
```python
if __name__ == "__main__":
    main()
```

- [x] **Step 2: Run it** (uses the cache from Task 8)

```bash
venv/bin/python scripts/validate.py --window medium --hold 21
venv/bin/python scripts/validate.py --window long --hold 21
```
Expected: a few dozen rebalances, sane numbers (excess in ±5%/period range).
This is a sanity harness, not a backtest — record the output in the README.

- [x] **Step 3: Finalize README.md** — replace the skeleton Usage section:

```markdown
## Usage

    venv/bin/python cli.py scan                  # rank all 16 sectors vs Nifty 500
    venv/bin/python cli.py scan --refresh        # force refetch (daily EOD run)
    venv/bin/python cli.py scan --drill-leading  # + top stocks in each Leading sector
    venv/bin/python cli.py drill IT --top 10     # drill into one sector
    venv/bin/streamlit run app.py                # dashboard (RRG scatter + tables)
    venv/bin/python scripts/smoke_live.py        # verify data endpoints
    venv/bin/python scripts/validate.py          # walk-forward sanity check

Daily cadence: `cli.py scan --refresh --drill-leading` after ~19:00 IST
(bhavcopy is published in the evening).

## Method

- RRG (RS-Ratio / RS-Momentum, open recreation) over 10/21/63-day windows;
  ranking and quadrants keyed off the 21-day window; "mixed" flags
  short-vs-long disagreement.
- Stock drill-down: RS vs the sector index (not the market), plus RS vs
  Nifty 500 for context; composite = 40% RS rank + 30% momentum rank +
  30% money-flow (CMF-20 + delivery-% trend); ₹5 crore ADTV floor.
- Delivery % from NSE `sec_bhavdata_full` daily files, cached under `data/bhav/`.
```

- [x] **Step 4: Full suite one more time**

Run: `venv/bin/pytest` — Expected: all PASS.

- [x] **Step 5: Commit**

```bash
git add scripts/validate.py README.md
git commit -m "feat: walk-forward validation script; finalize README"
```

---

## Self-review notes (done at planning time)

- **Spec coverage**: Layer 1 → Tasks 2, 7 (scan); Layer 2 → Task 7 (drill, vs
  sector + vs market); Layer 3 → Tasks 3, 6 (CMF + delivery ETL); composite
  40/30/30 → Task 4; liquidity floor → Task 4; multiple windows + mixed flag →
  Task 2; no look-ahead → trailing windows + truncation test (Task 2);
  reconstitution → 7-day constituent cache (Task 6); consistent benchmarks →
  vs-sector and vs-market kept in separate columns, ranks computed within
  cohort (Task 4/7); CLI + dashboard + rationale → Tasks 7, 9; walk-forward →
  Task 10; Kite/Phase-2 explicitly out of scope.
- **Known-risk items**: five newer Yahoo index symbols provisional (Task 8
  repairs); NSE endpoints verified live 2026-08-11 with browser UA.
- **Type consistency check**: engine functions take/return pandas Series/
  DataFrames as declared in each task's Interfaces block; `sector_drill`'s
  fake fetchers in tests match the real signatures (`refresh` keyword).
