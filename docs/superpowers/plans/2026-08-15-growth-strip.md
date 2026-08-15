# Growth Strip Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show each sector's plain excess return over 1M/3M/6M/12M — the "broader picture" layer — as display only, changing no scoring or signal logic.

**Architecture:** `engine/growth.py` (pure return maths) → `pipeline.sector_growth()` (same cached panel, no new fetching) → `viz/growth.py` (worded, coloured table) → `app.py` section + publish bundle so deploy mode shows it too.

**Tech Stack:** Python 3.11, pandas, Streamlit Styler (no new deps).

## Global Constraints

- Repo `~/Documents/Nifty Sector rotation` (quote the path); run via `venv/bin/...`.
- **Display only.** No change to RRG, scoring, ranking, or the composite. This is context, not signal — it deliberately has no validation gate because nothing acts on it.
- Returns are stored as fractions (0.183 = +18.3%) in the engine and formatted at the view layer.
- Strict colour rule holds: green = ahead of the market, red = behind. Grey/teal stays structure.
- A horizon with insufficient history is `NaN` and renders as `—`. Never silently short-changed to a shorter window.
- No network in tests.

---

### Task 1: `engine/growth.py`

**Files:**
- Create: `engine/growth.py`, `tests/test_growth.py`

**Interfaces:**
- Produces:
  - `HORIZONS: dict[str, int]` = `{"1M": 21, "3M": 63, "6M": 126, "12M": 252}`
  - `total_returns(closes: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame` — index = columns of `closes`, columns = horizon labels, values = simple return over the last N bars as a fraction; `NaN` when history is short.
  - `benchmark_returns(benchmark: pd.Series, horizons=HORIZONS) -> pd.Series` — index = horizon labels.
  - `excess_returns(closes, benchmark, horizons=HORIZONS) -> pd.DataFrame` — `total_returns` minus the benchmark's return for the same horizon, on the inner-joined date index.

- [ ] **Step 1: Write the failing test** — `tests/test_growth.py`:

```python
import numpy as np
import pandas as pd
import pytest

from engine import growth


def _panel(n=300):
    idx = pd.bdate_range("2025-01-01", periods=n)
    t = np.arange(n, dtype=float)
    bench = pd.Series(100.0 * (1.001 ** t), index=idx)
    closes = pd.DataFrame({"FAST": bench * (1.0 + 0.002 * t),
                           "SLOW": bench * (1.0 - 0.0005 * t)}, index=idx)
    return closes, bench


def test_total_return_is_a_simple_fraction_over_the_window():
    idx = pd.bdate_range("2025-01-01", periods=30)
    closes = pd.DataFrame({"X": np.linspace(100.0, 130.0, 30)}, index=idx)
    out = growth.total_returns(closes, {"1M": 21})
    expected = closes["X"].iloc[-1] / closes["X"].iloc[-22] - 1.0
    assert out.loc["X", "1M"] == pytest.approx(expected)


def test_short_history_is_nan_not_a_shorter_window():
    idx = pd.bdate_range("2025-01-01", periods=10)
    closes = pd.DataFrame({"X": np.linspace(100.0, 110.0, 10)}, index=idx)
    out = growth.total_returns(closes, {"1M": 21, "3M": 63})
    assert np.isnan(out.loc["X", "1M"])
    assert np.isnan(out.loc["X", "3M"])


def test_excess_is_sector_minus_benchmark():
    closes, bench = _panel()
    total = growth.total_returns(closes, {"3M": 63})
    bench_ret = growth.benchmark_returns(bench, {"3M": 63})
    excess = growth.excess_returns(closes, bench, {"3M": 63})
    assert excess.loc["FAST", "3M"] == pytest.approx(
        total.loc["FAST", "3M"] - bench_ret["3M"])
    assert excess.loc["FAST", "3M"] > 0      # outperformer
    assert excess.loc["SLOW", "3M"] < 0      # underperformer


def test_columns_follow_horizon_order_not_dict_luck():
    closes, bench = _panel()
    out = growth.excess_returns(closes, bench)
    assert list(out.columns) == ["1M", "3M", "6M", "12M"]


def test_all_horizons_nan_when_panel_is_tiny_but_shape_survives():
    idx = pd.bdate_range("2025-01-01", periods=5)
    closes = pd.DataFrame({"X": [1.0, 2, 3, 4, 5]}, index=idx)
    bench = pd.Series([1.0, 1, 1, 1, 1], index=idx)
    out = growth.excess_returns(closes, bench)
    assert list(out.index) == ["X"]
    assert out.isna().all().all()


def test_benchmark_alignment_uses_shared_dates():
    closes, bench = _panel()
    excess_full = growth.excess_returns(closes, bench, {"1M": 21})
    excess_trimmed = growth.excess_returns(closes, bench.iloc[5:], {"1M": 21})
    # trimming leading benchmark history must not change the latest reading
    assert excess_full.loc["FAST", "1M"] == pytest.approx(
        excess_trimmed.loc["FAST", "1M"])
```

- [ ] **Step 2: Run to verify failure** — `venv/bin/pytest tests/test_growth.py -q` → module not found.

- [ ] **Step 3: Implement `engine/growth.py`**

```python
"""Plain multi-horizon growth: how far ahead of the market each sector is.

Context, not signal. Nothing scores or ranks off this — it exists so the
question "what has actually been working lately" has a legible answer that
needs no RRG vocabulary.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Trading days, so 1M/3M/6M/12M are calendar-honest approximations.
HORIZONS = {"1M": 21, "3M": 63, "6M": 126, "12M": 252}


def _window_return(series: pd.Series, bars: int) -> float:
    clean = series.dropna()
    if len(clean) < bars + 1:
        return float("nan")
    return float(clean.iloc[-1] / clean.iloc[-(bars + 1)] - 1.0)


def total_returns(closes: pd.DataFrame,
                  horizons: dict[str, int] | None = None) -> pd.DataFrame:
    horizons = horizons or HORIZONS
    return pd.DataFrame(
        {label: {name: _window_return(closes[name], bars)
                 for name in closes.columns}
         for label, bars in horizons.items()},
        columns=list(horizons))


def benchmark_returns(benchmark: pd.Series,
                      horizons: dict[str, int] | None = None) -> pd.Series:
    horizons = horizons or HORIZONS
    return pd.Series({label: _window_return(benchmark, bars)
                      for label, bars in horizons.items()},
                     index=list(horizons))


def excess_returns(closes: pd.DataFrame, benchmark: pd.Series,
                   horizons: dict[str, int] | None = None) -> pd.DataFrame:
    horizons = horizons or HORIZONS
    aligned = closes.join(benchmark.rename("__bench__"), how="inner")
    bench = aligned["__bench__"]
    assets = aligned.drop(columns="__bench__")
    total = total_returns(assets, horizons)
    bench_ret = benchmark_returns(bench, horizons)
    return total.sub(bench_ret, axis=1)
```

- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Commit** — `git add engine/growth.py tests/test_growth.py && git commit -m "feat(engine): multi-horizon excess returns (display context)"`

---

### Task 2: `pipeline.sector_growth` + deeper index cache

**Files:**
- Modify: `pipeline.py` (append `sector_growth`), `config/defaults.py` (`INDEX_LOOKBACK_BDAYS` 260 → 300), `tests/test_pipeline.py`

**Interfaces:**
- Produces: `pipeline.sector_growth(*, refresh=False, panel_fn=market.close_panel) -> tuple[pd.DataFrame, pd.Series]` — (excess frame indexed by sector key, benchmark returns per horizon).

**Why the lookback bump:** 12M needs 253 bars; the cache holds 247 at 260 lookback, so the 12M column is `NaN` today. 300 gives headroom. This only lengthens history — it cannot change any existing reading — and costs ~53 extra small NSE downloads once, on the next `--refresh`.

- [ ] **Step 1: Write the failing test** — append to `tests/test_pipeline.py`:

```python
def test_sector_growth_returns_excess_and_benchmark():
    panel = _sector_panel()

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
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement** — append to `pipeline.py`:

```python
def sector_growth(*, refresh: bool = False,
                  panel_fn=market.close_panel) -> tuple[pd.DataFrame, pd.Series]:
    """Plain excess return per sector over 1M/3M/6M/12M.

    Display context only — nothing ranks or scores off this. Reads the same
    cached close panel as `sector_scan`, so it never fetches.
    """
    sector_syms = {name: ysym for name, (ysym, _) in defaults.SECTORS.items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        return pd.DataFrame(), pd.Series(dtype=float)
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    present = {name: s for name, s in sector_syms.items() if s in panel.columns}
    closes = panel[list(present.values())].copy()
    closes.columns = list(present.keys())
    return growth.excess_returns(closes, bench), growth.benchmark_returns(bench)
```

Add `growth` to the `from engine import ...` line in `pipeline.py`.

In `config/defaults.py` change:

```python
INDEX_LOOKBACK_BDAYS = 300   # 12M growth needs 253 bars; 300 leaves headroom
```

- [ ] **Step 4: Run to verify pass**, then `venv/bin/pytest`.
- [ ] **Step 5: Commit** — `git add pipeline.py config/defaults.py tests/test_pipeline.py && git commit -m "feat(pipeline): sector_growth; deepen index cache for the 12M horizon"`

---

### Task 3: `viz/growth.py` + copy + app section

**Files:**
- Create: `viz/growth.py`, `tests/test_viz_growth.py`
- Modify: `viz/copy.py` (headings), `app.py` (section + cached reader)

**Interfaces:**
- Produces:
  - `viz.growth.growth_table(excess: pd.DataFrame, sort_by: str = "3M") -> pd.DataFrame` — worded index/columns (`"1 month"`, `"3 months"`, `"6 months"`, `"12 months"`), values still fractions, sorted by `sort_by` descending with `NaN` last.
  - `viz.growth.style_growth(frame: pd.DataFrame)` — pandas Styler: `+0.0%` format, `—` for NaN, green above zero and red below (theme colours).
  - `viz.growth.market_caption(bench_ret: pd.Series) -> str` — e.g. `"Nifty 500 itself: +2.1% (1 month) · +5.4% (3 months) · … · — (12 months)"`.
  - `viz.copy.GROWTH_HEADING`, `GROWTH_BLURB`, `HORIZON_LABELS`.

- [ ] **Step 1: Write the failing test** — `tests/test_viz_growth.py`:

```python
import numpy as np
import pandas as pd

from viz import growth as vg


def _excess():
    return pd.DataFrame(
        {"1M": [0.02, -0.01, 0.005], "3M": [0.06, -0.03, np.nan],
         "6M": [0.09, -0.04, 0.01], "12M": [np.nan, np.nan, np.nan]},
        index=["IT", "METAL", "FMCG"])


def test_columns_are_worded_and_ordered():
    table = vg.growth_table(_excess())
    assert list(table.columns) == ["1 month", "3 months", "6 months", "12 months"]


def test_sorted_by_the_chosen_horizon_with_missing_last():
    table = vg.growth_table(_excess(), sort_by="3M")
    assert list(table.index) == ["IT", "METAL", "FMCG"]   # FMCG's 3M is NaN


def test_values_stay_fractions_for_the_formatter():
    table = vg.growth_table(_excess())
    assert table.loc["IT", "3 months"] == 0.06


def test_styler_renders_percentages_and_em_dash_for_missing():
    html = vg.style_growth(vg.growth_table(_excess())).to_html()
    assert "+6.0%" in html
    assert "—" in html          # the all-NaN 12M column


def test_market_caption_names_every_horizon_and_marks_missing():
    caption = vg.market_caption(
        pd.Series({"1M": 0.021, "3M": 0.054, "6M": 0.08, "12M": np.nan}))
    assert "+2.1%" in caption and "1 month" in caption
    assert "12 months" in caption and "—" in caption


def test_empty_frame_does_not_raise():
    table = vg.growth_table(pd.DataFrame(columns=["1M", "3M", "6M", "12M"]))
    assert table.empty
    assert vg.market_caption(pd.Series(dtype=float)) == ""
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement** — add to `viz/copy.py`:

```python
GROWTH_HEADING = "How much each sector actually gained"
GROWTH_BLURB = ("Plain returns against the market — not a signal, just what "
                "has been working. Positive means it beat the Nifty 500 over "
                "that stretch.")
HORIZON_LABELS = {"1M": "1 month", "3M": "3 months",
                  "6M": "6 months", "12M": "12 months"}
```

Create `viz/growth.py`:

```python
"""The growth strip: plain excess returns, worded and coloured.

Context, not signal — so it carries no quadrant vocabulary at all.
"""
from __future__ import annotations

import pandas as pd

from viz import copy as C
from viz.theme import PALETTE

_MISSING = "—"


def growth_table(excess: pd.DataFrame, sort_by: str = "3M") -> pd.DataFrame:
    if excess.empty:
        return pd.DataFrame(columns=list(C.HORIZON_LABELS.values()))
    ordered = [h for h in C.HORIZON_LABELS if h in excess.columns]
    table = excess[ordered].rename(columns=C.HORIZON_LABELS)
    key = C.HORIZON_LABELS.get(sort_by, sort_by)
    if key in table.columns:
        table = table.sort_values(key, ascending=False, na_position="last")
    return table


def _colour(value) -> str:
    if pd.isna(value):
        return f"color: {PALETTE['text_dim']}"
    if value > 0:
        return f"color: {PALETTE['leading']}"
    if value < 0:
        return f"color: {PALETTE['lagging']}"
    return f"color: {PALETTE['neutral']}"


def style_growth(frame: pd.DataFrame):
    return (frame.style
            .format(lambda v: _MISSING if pd.isna(v) else f"{v:+.1%}")
            .map(_colour))


def market_caption(bench_ret: pd.Series) -> str:
    if bench_ret.empty:
        return ""
    parts = []
    for horizon, label in C.HORIZON_LABELS.items():
        if horizon not in bench_ret.index:
            continue
        value = bench_ret[horizon]
        shown = _MISSING if pd.isna(value) else f"{value:+.1%}"
        parts.append(f"{shown} ({label})")
    return "Nifty 500 itself: " + "  ·  ".join(parts)
```

- [ ] **Step 4: Wire into `app.py`**

Add the cached readers next to the others:

```python
@st.cache_data(ttl=3600)
def _growth(code_version: str):
    return pipeline.sector_growth()


@st.cache_data(ttl=600)
def _growth_published(generated_at: str):
    return publish_store.read_growth(PUBLISH_DIR)
```

Import `growth as growth_view` from `viz`, add `_growth.clear()` to the refresh
branch, and insert this section after the sector table and before
"Inside a sector":

```python
    st.subheader(C.GROWTH_HEADING)
    st.caption(C.GROWTH_BLURB)
    excess, bench_ret = (_growth_published(generated_at) if deployed
                         else _growth(code_version))
    if excess.empty:
        st.info("Not enough history yet for the growth view.")
    else:
        st.dataframe(growth_view.style_growth(growth_view.growth_table(excess)),
                     use_container_width=True)
        caption = growth_view.market_caption(bench_ret)
        if caption:
            st.caption(caption)
```

- [ ] **Step 5: Run `venv/bin/pytest`**, then look at the page.
- [ ] **Step 6: Commit** — `git add viz/growth.py viz/copy.py app.py tests/test_viz_growth.py && git commit -m "feat(viz): growth strip — plain excess returns by horizon"`

---

### Task 4: Publish bundle + README

**Files:**
- Modify: `publish_store.py`, `scripts/publish.py`, `README.md`, `tests/test_publish_store.py`, `tests/test_publish_script.py`

**Interfaces:**
- `publish_store.write_bundle(..., growth: tuple[pd.DataFrame, pd.Series] | None = None)` writes `growth.csv` and `growth_benchmark.csv`.
- `publish_store.read_growth(root) -> tuple[pd.DataFrame, pd.Series]` — empty pair when absent, so an old bundle still renders.

- [ ] **Step 1: Write the failing tests** — append to `tests/test_publish_store.py`:

```python
def test_growth_round_trip(tmp_path):
    excess = pd.DataFrame({"1M": [0.02], "3M": [0.05]}, index=["IT"])
    bench = pd.Series({"1M": 0.01, "3M": 0.03})
    ps.write_bundle(tmp_path, _scan(), {"medium": {}}, {}, growth=(excess, bench))
    back_excess, back_bench = ps.read_growth(tmp_path)
    assert back_excess.loc["IT", "3M"] == 0.05
    assert back_bench["1M"] == 0.01


def test_read_growth_on_a_bundle_without_it_is_empty(tmp_path):
    _write(tmp_path)
    excess, bench = ps.read_growth(tmp_path)
    assert excess.empty and bench.empty
```

- [ ] **Step 2: Run to verify failure.**

- [ ] **Step 3: Implement** — in `publish_store.py` add the `growth` parameter to `write_bundle`:

```python
    if growth is not None:
        excess, bench_ret = growth
        excess.to_csv(root / "growth.csv")
        bench_ret.to_frame("value").to_csv(root / "growth_benchmark.csv")
```

and the reader:

```python
def read_growth(root: Path) -> tuple[pd.DataFrame, pd.Series]:
    excess_path = Path(root) / "growth.csv"
    bench_path = Path(root) / "growth_benchmark.csv"
    if not excess_path.exists():
        return pd.DataFrame(), pd.Series(dtype=float)
    excess = pd.read_csv(excess_path, index_col=0)
    bench = (pd.read_csv(bench_path, index_col=0)["value"]
             if bench_path.exists() else pd.Series(dtype=float))
    return excess, bench
```

In `scripts/publish.py`, add a `growth_fn=pipeline.sector_growth` parameter to
`build_bundle`, call it, and pass the result through:

```python
    growth = growth_fn()
    publish_store.write_bundle(Path(root), scan, trails_by_window, drills,
                               growth=growth)
```

Update `tests/test_publish_script.py`'s `build_bundle` calls with a
`growth_fn=lambda **k: (pd.DataFrame({"1M": [0.01]}, index=["IT"]), pd.Series({"1M": 0.005}))`
stub and assert `growth.csv` exists.

- [ ] **Step 4: Rebuild the bundle for real**

```bash
venv/bin/python scripts/publish.py
```

- [ ] **Step 5: README** — add under "Reading the dashboard":

```markdown
Under the map, **How much each sector actually gained** shows plain excess
returns over 1, 3, 6 and 12 months — positive means it beat the Nifty 500 over
that stretch. This is context, not signal: nothing is scored or ranked from
it. A horizon shows `—` until the cache holds enough history (12 months needs
roughly a year of daily index files).
```

- [ ] **Step 6:** `venv/bin/pytest` → all PASS.
- [ ] **Step 7: Commit** — `git add publish_store.py scripts/publish.py README.md tests/ publish && git commit -m "feat: publish the growth strip; document it"`

---

## Self-review notes

- Spec coverage: engine maths → Task 1; pipeline + the 12M cache-depth problem → Task 2; view, wording, app section → Task 3; deploy-mode parity and docs → Task 4.
- Placeholders: none; every step carries real code.
- Type consistency: `sector_growth` returns `(DataFrame, Series)` in Task 2 and is unpacked that way in Tasks 3 and 4; `growth_table`/`style_growth`/`market_caption` signatures match their calls; `HORIZON_LABELS` keys match `growth.HORIZONS` keys.
- Known risk: `Styler.map` replaced `Styler.applymap` in pandas 2.1 — the repo is on pandas ≥2.2 so `.map` is correct; if a deprecation warning appears, do not silence it by reverting to `applymap`.
