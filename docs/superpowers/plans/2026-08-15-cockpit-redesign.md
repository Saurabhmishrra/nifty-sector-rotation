# Dashboard Cockpit Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Streamlit dashboard as a designed cockpit — plain-English headline cards, an RRG map with rotation trails, and styled tables — without touching any scoring or RRG mathematics.

**Architecture:** A new pure-function `viz/` package (theme, copy, chart, summary, tables) that takes frames and returns figures/strings/config; `app.py` becomes composition only. `engine/rrg.py` gains a pure `rrg_trail()`; `pipeline.py` gains `sector_trails()` built from the already-cached close panel.

**Tech Stack:** Python 3.11, pandas, plotly.graph_objects, streamlit 1.61 (`st.column_config.ProgressColumn` confirmed available), pytest.

## Global Constraints

- Repo root: `~/Documents/Nifty Sector rotation` (path contains spaces — quote it). Branch `main`, no remote.
- Run everything as `venv/bin/pytest` / `venv/bin/python`.
- Presentation only: no change to scoring, ranking, or RRG maths. Identical numbers in, better presentation out.
- Colour is strict — green = ahead and extending, amber = ahead but fading, blue = behind but turning, red = behind and slipping, grey = neutral band, desaturated teal-grey = structure only (axes, rails, grid). Data problems are signalled by desaturation and text, never by an accent hue.
- Two encodings beyond colour: hollow dot = `mixed` flag set (short vs medium disagree); faded = data behind (`as_of` lag or coverage below universe).
- Neutral rows (either axis within `defaults.RRG_NEUTRAL_BAND` of 100) are never forced into a quadrant.
- Every quadrant string the engine can emit — `Leading`, `Weakening`, `Improving`, `Lagging`, `Neutral`, `N/A` — must have plain-English copy.
- No network in tests. `viz/` functions take frames and return values; they never fetch.
- Commit after each task. Do not commit `data/`, `venv/`, or `REVIEW-NOTES.md`.

---

### Task 1: Plain-English copy (`viz/copy.py`)

**Files:**
- Create: `viz/__init__.py`, `viz/copy.py`, `tests/test_viz_copy.py`

**Interfaces:**
- Produces:
  - `QUADRANTS: dict[str, Quadrant]` where `Quadrant` is a `NamedTuple(plain: str, technical: str, blurb: str, key: str)`
  - `quadrant_copy(name: str) -> Quadrant` — falls back to the `N/A` entry for unknown input, never raises
  - `AXIS_X`, `AXIS_Y`: `NamedTuple(title: str, subtitle: str)`
  - `LEGEND: tuple[tuple[str, str], ...]` — (mark, explanation) pairs
  - `FRESHNESS_OK`, `FRESHNESS_LAGGING`, `FRESHNESS_STALE`: str templates taking `{date}` and `{coverage}`

- [ ] **Step 1: Write the failing test** — `tests/test_viz_copy.py`:

```python
import pytest

from viz import copy as C


ENGINE_QUADRANTS = ["Leading", "Weakening", "Improving", "Lagging", "Neutral", "N/A"]


def test_every_engine_quadrant_has_copy():
    for name in ENGINE_QUADRANTS:
        q = C.quadrant_copy(name)
        assert q.plain and q.technical and q.blurb
        assert q.plain == q.plain.upper(), "plain label is the loud one, keep it uppercase"


def test_plain_labels_are_distinct():
    plains = [C.quadrant_copy(n).plain for n in ENGINE_QUADRANTS]
    assert len(set(plains)) == len(plains)


def test_unknown_quadrant_falls_back_and_does_not_raise():
    assert C.quadrant_copy("nonsense").plain == C.quadrant_copy("N/A").plain


def test_axis_copy_explains_the_centerline():
    assert "100" in C.AXIS_X.subtitle
    assert "market" in C.AXIS_X.subtitle.lower()
    assert C.AXIS_Y.title and C.AXIS_Y.subtitle


def test_legend_covers_every_encoding():
    marks = " ".join(m for m, _ in C.LEGEND).lower()
    for encoding in ("filled", "hollow", "faded", "trail"):
        assert encoding in marks


def test_freshness_templates_format():
    assert "2026-08-14" in C.FRESHNESS_OK.format(date="2026-08-14", coverage="16/16")
    assert "16/16" in C.FRESHNESS_STALE.format(date="2026-08-14", coverage="16/16")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/pytest tests/test_viz_copy.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'viz'`

- [ ] **Step 3: Implement** — `viz/__init__.py` empty; `viz/copy.py`:

```python
"""Every user-facing string. One source of truth so the CLI and the dashboard
cannot drift apart, and so plain English is a tested property rather than a
habit."""
from __future__ import annotations

from typing import NamedTuple


class Quadrant(NamedTuple):
    key: str
    plain: str
    technical: str
    blurb: str


class Axis(NamedTuple):
    title: str
    subtitle: str


QUADRANTS: dict[str, Quadrant] = {
    "Leading": Quadrant("Leading", "AHEAD & SPEEDING UP", "Leading",
                        "Beating the market, and the lead is growing."),
    "Weakening": Quadrant("Weakening", "AHEAD BUT FADING", "Weakening",
                          "Still beating the market, but the lead is shrinking."),
    "Improving": Quadrant("Improving", "BEHIND BUT TURNING", "Improving",
                          "Still behind the market, but closing the gap."),
    "Lagging": Quadrant("Lagging", "BEHIND & SLIPPING", "Lagging",
                        "Behind the market and losing more ground."),
    "Neutral": Quadrant("Neutral", "MOVING WITH THE MARKET", "Neutral",
                        "Too close to the market to call either way."),
    "N/A": Quadrant("N/A", "NOT ENOUGH HISTORY", "N/A",
                    "Not enough price history to place this yet."),
}


def quadrant_copy(name: str) -> Quadrant:
    return QUADRANTS.get(name, QUADRANTS["N/A"])


AXIS_X = Axis("RELATIVE STRENGTH  →",
              "100 = moving with the market  ·  right = ahead")
AXIS_Y = Axis("MOMENTUM  ↑",
              "above 100 = strength building")

LEGEND: tuple[tuple[str, str], ...] = (
    ("Filled dot", "Short and medium term agree"),
    ("Hollow dot", "Mixed signal — short and medium term disagree, treat as noise"),
    ("Faded", "Data is older than expected"),
    ("Trail", "Where it has been over the last 6 weeks"),
)

FRESHNESS_OK = "Prices as of {date}  ·  coverage {coverage}"
FRESHNESS_LAGGING = "Prices as of {date} — a session behind  ·  coverage {coverage}"
FRESHNESS_STALE = "STALE — prices as of {date}  ·  coverage {coverage}"

HEADLINE_FASTEST = "FASTEST RIGHT NOW"
HEADLINE_ROTATING_IN = "ROTATING IN"
HEADLINE_LOSING_STEAM = "LOSING STEAM"
HEADLINE_NOISE = "TREAT AS NOISE"
NOTHING = "none"
```

- [ ] **Step 4: Run it to verify it passes**

Run: `venv/bin/pytest tests/test_viz_copy.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add viz/__init__.py viz/copy.py tests/test_viz_copy.py
git commit -m "feat(viz): plain-English copy as a tested single source of truth"
```

---

### Task 2: RRG trails (`engine/rrg.py` + `pipeline.py`)

**Files:**
- Modify: `engine/rrg.py` (append `rrg_trail`), `pipeline.py` (append `sector_trails`)
- Modify: `tests/test_rrg.py`, `tests/test_pipeline.py`

**Interfaces:**
- Consumes: existing `rrg.rs_line`, `rrg.rs_ratio`, `rrg.rs_momentum`, `defaults.RRG_WINDOWS`, `defaults.RANK_WINDOW`, `market.close_panel`.
- Produces:
  - `rrg.rrg_trail(rs: pd.Series, window: int, points: int = 6, step: int = 5) -> pd.DataFrame` — columns `ratio`, `mom`, DatetimeIndex ascending, at most `points` rows, last row is the current position. Returns an empty frame with those columns when there is no usable history.
  - `pipeline.sector_trails(*, window: str | None = None, points: int = 6, refresh: bool = False, panel_fn=market.close_panel) -> dict[str, pd.DataFrame]`

- [ ] **Step 1: Write the failing tests** — append to `tests/test_rrg.py`:

```python
def test_rrg_trail_returns_requested_points_ending_at_now():
    closes, bench = _synthetic_panel()
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert list(trail.columns) == ["ratio", "mom"]
    assert len(trail) == 6
    assert trail.index.is_monotonic_increasing
    full_ratio = rrg.rs_ratio(rs, 21)
    full_mom = rrg.rs_momentum(full_ratio, 21)
    assert trail["ratio"].iloc[-1] == pytest.approx(full_ratio.iloc[-1])
    assert trail["mom"].iloc[-1] == pytest.approx(full_mom.iloc[-1])


def test_rrg_trail_degrades_when_history_is_short():
    closes, bench = _synthetic_panel(n=80)
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert 0 < len(trail) < 6


def test_rrg_trail_empty_when_no_usable_history():
    closes, bench = _synthetic_panel(n=10)
    rs = rrg.rs_line(closes["LEAD"], bench)
    trail = rrg.rrg_trail(rs, window=21, points=6, step=5)
    assert trail.empty
    assert list(trail.columns) == ["ratio", "mom"]
```

Append to `tests/test_pipeline.py`:

```python
def test_sector_trails_one_frame_per_sector():
    panel = _sector_panel()

    def fake_panel(symbols, *, refresh=False):
        return panel[[s for s in symbols if s in panel.columns]]

    trails = pipeline.sector_trails(points=4, panel_fn=fake_panel)
    assert set(trails) == {"IT", "METAL"}
    for frame in trails.values():
        assert list(frame.columns) == ["ratio", "mom"]
        assert len(frame) <= 4
```

- [ ] **Step 2: Run them to verify they fail**

Run: `venv/bin/pytest tests/test_rrg.py tests/test_pipeline.py -q -k "trail"`
Expected: FAIL — `AttributeError: module 'engine.rrg' has no attribute 'rrg_trail'`

- [ ] **Step 3: Implement** — append to `engine/rrg.py`:

```python
def rrg_trail(rs: pd.Series, window: int, points: int = 6,
              step: int = 5) -> pd.DataFrame:
    """The last `points` RRG positions, sampled every `step` bars.

    Same trailing-only series the snapshot reads its final value from, so a
    trail can never show a position the snapshot would not have shown on that
    date.
    """
    ratio = rs_ratio(rs, window)
    mom = rs_momentum(ratio, window)
    frame = pd.DataFrame({"ratio": ratio, "mom": mom}).dropna()
    if frame.empty:
        return pd.DataFrame(columns=["ratio", "mom"])
    sampled = frame.iloc[::-1].iloc[::step].iloc[::-1]   # keep the last bar exactly
    return sampled.tail(points)
```

Append to `pipeline.py`:

```python
def sector_trails(*, window: str | None = None, points: int = 6,
                  refresh: bool = False,
                  panel_fn=market.close_panel) -> dict[str, pd.DataFrame]:
    """Recent RRG path per sector, for the map's trails.

    Reads the same cached close panel as `sector_scan`, so it never fetches.
    """
    window = window or defaults.RANK_WINDOW
    w = defaults.RRG_WINDOWS[window]
    sector_syms = {name: ysym for name, (ysym, _) in defaults.SECTORS.items()}
    panel = panel_fn([defaults.BENCHMARK_SYMBOL, *sector_syms.values()],
                     refresh=refresh)
    if defaults.BENCHMARK_SYMBOL not in panel.columns:
        return {}
    bench = panel[defaults.BENCHMARK_SYMBOL].dropna()
    trails = {}
    for name, sym in sector_syms.items():
        if sym not in panel.columns:
            continue
        rs = rrg.rs_line(panel[sym].dropna(), bench)
        trail = rrg.rrg_trail(rs, w, points=points)
        if not trail.empty:
            trails[name] = trail
    return trails
```

- [ ] **Step 4: Run them to verify they pass**

Run: `venv/bin/pytest tests/test_rrg.py tests/test_pipeline.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add engine/rrg.py pipeline.py tests/test_rrg.py tests/test_pipeline.py
git commit -m "feat(engine): rrg_trail and pipeline.sector_trails for rotation paths"
```

---

### Task 3: Theme (`viz/theme.py`)

**Files:**
- Create: `viz/theme.py`, `tests/test_viz_theme.py`

**Interfaces:**
- Produces:
  - `PALETTE: dict[str, str]` with keys `bg, panel, grid, text, text_dim, structure, leading, weakening, improving, lagging, neutral`
  - `QUADRANT_COLOR: dict[str, str]` mapping engine quadrant name → hex
  - `fill(hex_color: str, alpha: float) -> str` → `rgba(...)` string
  - `MONO: str` font stack
  - `page_css(degraded: bool) -> str` — a `<style>` block; when `degraded` is True it desaturates the app container

- [ ] **Step 1: Write the failing test** — `tests/test_viz_theme.py`:

```python
import re

from viz import theme


def test_every_quadrant_has_a_colour():
    for name in ("Leading", "Weakening", "Improving", "Lagging", "Neutral", "N/A"):
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", theme.QUADRANT_COLOR[name])


def test_direction_and_structure_never_share_a_hue():
    directions = {theme.QUADRANT_COLOR[n]
                  for n in ("Leading", "Weakening", "Improving", "Lagging")}
    assert theme.PALETTE["structure"] not in directions
    assert theme.PALETTE["grid"] not in directions


def test_neutral_is_not_a_direction_colour():
    directions = {theme.QUADRANT_COLOR[n]
                  for n in ("Leading", "Weakening", "Improving", "Lagging")}
    assert theme.QUADRANT_COLOR["Neutral"] not in directions


def test_fill_builds_rgba():
    assert theme.fill("#3f9e6a", 0.08) == "rgba(63,158,106,0.08)"


def test_page_css_degrades_only_when_asked():
    assert "saturate" not in theme.page_css(degraded=False)
    assert "saturate" in theme.page_css(degraded=True)
    assert theme.page_css(degraded=False).lstrip().startswith("<style>")
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/pytest tests/test_viz_theme.py -q`
Expected: FAIL — `ImportError: cannot import name 'theme' from 'viz'`

- [ ] **Step 3: Implement** — `viz/theme.py`:

```python
"""The visual grammar in one place: palette, fonts, page chrome.

Colour is strict. Green means ahead and extending, amber ahead but fading,
blue behind but turning, red behind and slipping, grey the neutral band.
Structure — axes, rails, grid — is a desaturated teal-grey and never borrows a
direction hue. Data problems desaturate the page; they never get an accent
colour, because amber already means something.
"""
from __future__ import annotations

PALETTE = {
    "bg": "#0d0f12",
    "panel": "#14171c",
    "grid": "#1e232a",
    "text": "#e6e8ea",
    "text_dim": "#8b9199",
    "structure": "#5a6b73",
    "leading": "#3f9e6a",
    "weakening": "#c9a227",
    "improving": "#4f86c6",
    "lagging": "#c05a5a",
    "neutral": "#6b7280",
}

QUADRANT_COLOR = {
    "Leading": PALETTE["leading"],
    "Weakening": PALETTE["weakening"],
    "Improving": PALETTE["improving"],
    "Lagging": PALETTE["lagging"],
    "Neutral": PALETTE["neutral"],
    "N/A": PALETTE["neutral"],
}

MONO = ('ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace')


def fill(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def page_css(degraded: bool = False) -> str:
    degrade = ""
    if degraded:
        degrade = """
    .stApp { filter: saturate(0.35); }
    """
    return f"""<style>
    .stApp {{ background: {PALETTE['bg']}; }}
    .block-container {{ padding-top: 2.5rem; max-width: 1500px; }}
    h1, h2, h3 {{ font-family: {MONO}; letter-spacing: 0.06em; }}
    .cockpit-eyebrow {{
        font-family: {MONO}; font-size: 0.72rem; letter-spacing: 0.18em;
        text-transform: uppercase; color: {PALETTE['text_dim']};
    }}
    .cockpit-card {{
        background: {PALETTE['panel']};
        border: 1px solid {PALETTE['grid']};
        border-left: 3px solid var(--accent, {PALETTE['structure']});
        border-radius: 6px; padding: 0.85rem 1rem; height: 100%;
    }}
    .cockpit-card .value {{
        font-family: {MONO}; font-size: 1.05rem; color: {PALETTE['text']};
        margin-top: 0.35rem; line-height: 1.5;
    }}
    .cockpit-card .note {{
        font-size: 0.78rem; color: {PALETTE['text_dim']}; margin-top: 0.3rem;
    }}
    .cockpit-chip {{
        font-family: {MONO}; font-size: 0.72rem; letter-spacing: 0.08em;
        padding: 0.2rem 0.55rem; border-radius: 999px;
        border: 1px solid currentColor;
    }}
    {degrade}
    </style>"""
```

- [ ] **Step 4: Run it to verify it passes**

Run: `venv/bin/pytest tests/test_viz_theme.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add viz/theme.py tests/test_viz_theme.py
git commit -m "feat(viz): strict palette and page chrome"
```

---

### Task 4: Headline strip (`viz/summary.py`)

**Files:**
- Create: `viz/summary.py`, `tests/test_viz_summary.py`

**Interfaces:**
- Consumes: `viz.copy` (headline constants, `quadrant_copy`), `viz.theme.QUADRANT_COLOR`.
- Produces:
  - `Card = NamedTuple(eyebrow: str, value: str, note: str, accent: str)`
  - `headline_cards(snap: pd.DataFrame, rank_window: str = "medium") -> list[Card]` — exactly four cards, in the order fastest / rotating in / losing steam / noise. Empty categories render `copy.NOTHING`, never a blank card.

- [ ] **Step 1: Write the failing test** — `tests/test_viz_summary.py`:

```python
import pandas as pd

from viz import copy as C
from viz import summary


def _snap(rows):
    return pd.DataFrame(rows).set_index("sector")


def _row(sector, ratio, mom, quadrant, mixed=False):
    return {"sector": sector, "ratio_medium": ratio, "mom_medium": mom,
            "quadrant_medium": quadrant, "mixed": mixed}


def test_four_cards_in_a_fixed_order():
    snap = _snap([_row("IT", 102.0, 101.0, "Leading"),
                  _row("METAL", 98.0, 101.0, "Improving")])
    cards = summary.headline_cards(snap)
    assert [c.eyebrow for c in cards] == [
        C.HEADLINE_FASTEST, C.HEADLINE_ROTATING_IN,
        C.HEADLINE_LOSING_STEAM, C.HEADLINE_NOISE]


def test_fastest_is_the_highest_ratio():
    snap = _snap([_row("IT", 102.0, 101.0, "Leading"),
                  _row("AUTO", 104.0, 101.0, "Leading")])
    assert "AUTO" in summary.headline_cards(snap)[0].value


def test_rotating_in_lists_improving_by_momentum():
    snap = _snap([_row("A", 99.0, 101.0, "Improving"),
                  _row("B", 99.0, 102.0, "Improving"),
                  _row("C", 101.0, 101.0, "Leading")])
    value = summary.headline_cards(snap)[1].value
    assert value.index("B") < value.index("A")
    assert "C" not in value


def test_empty_categories_say_none_rather_than_blank():
    snap = _snap([_row("IT", 102.0, 101.0, "Leading")])
    cards = summary.headline_cards(snap)
    assert cards[1].value == C.NOTHING      # nothing improving
    assert cards[3].value == C.NOTHING      # nothing mixed
    assert all(c.value for c in cards)


def test_noise_card_lists_mixed_sectors():
    snap = _snap([_row("IT", 102.0, 101.0, "Leading", mixed=True),
                  _row("AUTO", 103.0, 101.0, "Leading")])
    assert "IT" in summary.headline_cards(snap)[3].value


def test_empty_snapshot_still_returns_four_cards():
    snap = pd.DataFrame(columns=["ratio_medium", "mom_medium",
                                 "quadrant_medium", "mixed"])
    cards = summary.headline_cards(snap)
    assert len(cards) == 4
    assert all(c.value == C.NOTHING for c in cards)
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/pytest tests/test_viz_summary.py -q`
Expected: FAIL — `ImportError: cannot import name 'summary' from 'viz'`

- [ ] **Step 3: Implement** — `viz/summary.py`:

```python
"""The plain-English answer layer: four cards that say what the map shows."""
from __future__ import annotations

from typing import NamedTuple

import pandas as pd

from viz import copy as C
from viz.theme import PALETTE, QUADRANT_COLOR


class Card(NamedTuple):
    eyebrow: str
    value: str
    note: str
    accent: str


def _names(frame: pd.DataFrame, limit: int = 3) -> str:
    return ", ".join(frame.index[:limit]) if len(frame) else C.NOTHING


def headline_cards(snap: pd.DataFrame, rank_window: str = "medium") -> list[Card]:
    ratio = f"ratio_{rank_window}"
    mom = f"mom_{rank_window}"
    quadrant = f"quadrant_{rank_window}"

    if snap.empty:
        return [Card(e, C.NOTHING, "", PALETTE["structure"]) for e in
                (C.HEADLINE_FASTEST, C.HEADLINE_ROTATING_IN,
                 C.HEADLINE_LOSING_STEAM, C.HEADLINE_NOISE)]

    by_ratio = snap.sort_values(ratio, ascending=False)
    top = by_ratio.iloc[0]
    top_copy = C.quadrant_copy(top[quadrant])

    improving = snap[snap[quadrant] == "Improving"].sort_values(mom, ascending=False)
    weakening = snap[snap[quadrant] == "Weakening"].sort_values(mom)
    mixed = snap[snap["mixed"].fillna(False).astype(bool)]

    return [
        Card(C.HEADLINE_FASTEST, by_ratio.index[0], top_copy.blurb,
             QUADRANT_COLOR.get(top[quadrant], PALETTE["structure"])),
        Card(C.HEADLINE_ROTATING_IN, _names(improving),
             C.quadrant_copy("Improving").blurb, QUADRANT_COLOR["Improving"]),
        Card(C.HEADLINE_LOSING_STEAM, _names(weakening),
             C.quadrant_copy("Weakening").blurb, QUADRANT_COLOR["Weakening"]),
        Card(C.HEADLINE_NOISE, _names(mixed),
             "Short and medium term disagree — wait for them to line up.",
             PALETTE["neutral"]),
    ]
```

- [ ] **Step 4: Run it to verify it passes**

Run: `venv/bin/pytest tests/test_viz_summary.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add viz/summary.py tests/test_viz_summary.py
git commit -m "feat(viz): plain-English headline cards"
```

---

### Task 5: The map (`viz/rrg_chart.py`)

**Files:**
- Create: `viz/rrg_chart.py`, `tests/test_viz_rrg_chart.py`
- Modify: `tests/test_app_imports.py` (repoint the existing quadrant test at the new module)

**Interfaces:**
- Consumes: `viz.theme` (`PALETTE`, `QUADRANT_COLOR`, `fill`, `MONO`), `viz.copy` (`AXIS_X`, `AXIS_Y`, `quadrant_copy`), `defaults.RRG_NEUTRAL_BAND`.
- Produces:
  - `rrg_figure(snap: pd.DataFrame, window: str, trails: dict[str, pd.DataFrame] | None = None, highlight: str | None = None) -> go.Figure`

- [ ] **Step 1: Write the failing test** — `tests/test_viz_rrg_chart.py`:

```python
import pandas as pd

from viz import rrg_chart
from viz.theme import QUADRANT_COLOR


def _snap():
    return pd.DataFrame(
        {"ratio_medium": [102.0, 98.0, 100.0],
         "mom_medium": [101.0, 98.5, 100.0],
         "quadrant_medium": ["Leading", "Lagging", "Neutral"],
         "mixed": [False, True, False]},
        index=["IT", "METAL", "FMCG"])


def _trail():
    return pd.DataFrame({"ratio": [101.0, 101.5, 102.0],
                         "mom": [100.2, 100.6, 101.0]},
                        index=pd.bdate_range("2026-07-01", periods=3))


def test_four_quadrant_regions_are_shaded():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    assert len(rects) == 4


def test_quadrants_are_labelled_in_plain_english():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    text = " ".join(a.text for a in fig.layout.annotations)
    for plain in ("AHEAD & SPEEDING UP", "AHEAD BUT FADING",
                  "BEHIND BUT TURNING", "BEHIND & SLIPPING"):
        assert plain in text


def test_mixed_rows_render_hollow_and_confirmed_rows_filled():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    points = [t for t in fig.data if t.mode and "markers" in t.mode]
    colors = {}
    for trace in points:
        for name, inner in zip(trace.text, trace.marker.color
                               if isinstance(trace.marker.color, (list, tuple))
                               else [trace.marker.color] * len(trace.text)):
            colors[name] = inner
    assert colors["METAL"] == "rgba(0,0,0,0)"        # hollow: mixed
    assert colors["IT"] == QUADRANT_COLOR["Leading"]  # filled: confirmed


def test_neutral_row_uses_the_neutral_colour():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    line_colors = []
    for trace in fig.data:
        if trace.mode and "markers" in trace.mode and trace.marker.line.color:
            lc = trace.marker.line.color
            line_colors += list(lc) if isinstance(lc, (list, tuple)) else [lc]
    assert QUADRANT_COLOR["Neutral"] in line_colors


def test_trails_are_drawn_only_when_supplied():
    without = rrg_chart.rrg_figure(_snap(), "medium")
    with_trail = rrg_chart.rrg_figure(_snap(), "medium", trails={"IT": _trail()})
    assert len(with_trail.data) > len(without.data)
    assert any(t.mode == "lines" for t in with_trail.data)


def test_highlight_dims_the_others():
    fig = rrg_chart.rrg_figure(_snap(), "medium",
                               trails={"IT": _trail(), "METAL": _trail()},
                               highlight="IT")
    widths = {t.name: t.line.width for t in fig.data if t.mode == "lines"}
    assert widths["trail-IT"] > widths["trail-METAL"]


def test_axis_titles_explain_the_centerline():
    fig = rrg_chart.rrg_figure(_snap(), "medium")
    assert "100" in fig.layout.xaxis.title.text
    assert "MOMENTUM" in fig.layout.yaxis.title.text
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/pytest tests/test_viz_rrg_chart.py -q`
Expected: FAIL — `ImportError: cannot import name 'rrg_chart' from 'viz'`

- [ ] **Step 3: Implement** — `viz/rrg_chart.py`:

```python
"""The map. One rule: everything is a position relative to the market, and
the centerline at 100 is the only reference."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from config import defaults
from viz import copy as C
from viz.theme import MONO, PALETTE, QUADRANT_COLOR, fill

_TRAIL_STRONG = 2.2
_TRAIL_FAINT = 0.8


def _bounds(values: pd.Series, floor: float, ceil: float, pad: float):
    lo = min(values.min(), floor) - pad if len(values) else floor - pad
    hi = max(values.max(), ceil) + pad if len(values) else ceil + pad
    return lo, hi


def rrg_figure(snap: pd.DataFrame, window: str,
               trails: dict[str, pd.DataFrame] | None = None,
               highlight: str | None = None) -> go.Figure:
    x = snap[f"ratio_{window}"]
    y = snap[f"mom_{window}"]
    quadrants = snap[f"quadrant_{window}"]
    mixed = snap["mixed"].fillna(False).astype(bool)

    lo_x, hi_x = _bounds(x, 98.0, 102.0, 0.6)
    lo_y, hi_y = _bounds(y, 98.0, 102.0, 0.6)

    fig = go.Figure()

    regions = [
        ("Leading", 100, hi_x, 100, hi_y, "right", "top"),
        ("Weakening", 100, hi_x, lo_y, 100, "right", "bottom"),
        ("Lagging", lo_x, 100, lo_y, 100, "left", "bottom"),
        ("Improving", lo_x, 100, 100, hi_y, "left", "top"),
    ]
    for key, x0, x1, y0, y1, xside, yside in regions:
        color = QUADRANT_COLOR[key]
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
                      fillcolor=fill(color, 0.06), line_width=0, layer="below")
        text = C.quadrant_copy(key)
        fig.add_annotation(
            x=x1 if xside == "right" else x0,
            y=y1 if yside == "top" else y0,
            xanchor="right" if xside == "right" else "left",
            yanchor="top" if yside == "top" else "bottom",
            xshift=-10 if xside == "right" else 10,
            yshift=-8 if yside == "top" else 8,
            text=f"<b>{text.plain}</b><br><span style='font-size:0.72em'>"
                 f"{text.technical}</span>",
            showarrow=False, align="right" if xside == "right" else "left",
            font=dict(family=MONO, size=11, color=fill(color, 0.75)))

    # trails first so the current dots sit on top
    for name, frame in (trails or {}).items():
        if frame.empty:
            continue
        strong = highlight is None or name == highlight
        color = QUADRANT_COLOR.get(quadrants.get(name, "N/A"), PALETTE["neutral"])
        fig.add_trace(go.Scatter(
            x=frame["ratio"], y=frame["mom"], mode="lines", name=f"trail-{name}",
            line=dict(color=fill(color, 0.55 if strong else 0.18),
                      width=_TRAIL_STRONG if strong else _TRAIL_FAINT,
                      shape="spline"),
            hoverinfo="skip", showlegend=False))

    face, edge = [], []
    for name in snap.index:
        color = QUADRANT_COLOR.get(quadrants.loc[name], PALETTE["neutral"])
        dim = highlight is not None and name != highlight
        edge.append(fill(color, 0.35) if dim else color)
        face.append("rgba(0,0,0,0)" if mixed.loc[name]
                    else (fill(color, 0.35) if dim else color))

    fig.add_trace(go.Scatter(
        x=x, y=y, mode="markers+text", text=list(snap.index),
        textposition="top center", name="sectors", showlegend=False,
        textfont=dict(family=MONO, size=11, color=PALETTE["text"]),
        marker=dict(size=13, color=face,
                    line=dict(color=edge, width=2)),
        customdata=[[C.quadrant_copy(q).plain] for q in quadrants],
        hovertemplate="<b>%{text}</b><br>%{customdata[0]}"
                      "<br>strength %{x:.2f} · momentum %{y:.2f}<extra></extra>"))

    band = defaults.RRG_NEUTRAL_BAND
    for value, axis in ((100.0, "x"), (100.0, "y")):
        add = fig.add_vline if axis == "x" else fig.add_hline
        add(**{axis: value}, line=dict(color=PALETTE["structure"],
                                       width=1, dash="dot"))
    fig.add_shape(type="rect", x0=100 - band, x1=100 + band, y0=lo_y, y1=hi_y,
                  fillcolor=fill(PALETTE["neutral"], 0.05), line_width=0,
                  layer="below")
    fig.add_shape(type="rect", x0=lo_x, x1=hi_x, y0=100 - band, y1=100 + band,
                  fillcolor=fill(PALETTE["neutral"], 0.05), line_width=0,
                  layer="below")

    fig.update_layout(
        height=640, showlegend=False,
        paper_bgcolor=PALETTE["bg"], plot_bgcolor=PALETTE["bg"],
        margin=dict(t=16, b=64, l=72, r=24),
        font=dict(family=MONO, color=PALETTE["text_dim"]),
        xaxis=dict(title=dict(
            text=f"{C.AXIS_X.title}<br><span style='font-size:0.78em'>"
                 f"{C.AXIS_X.subtitle}</span>", font=dict(size=12)),
            range=[lo_x, hi_x], gridcolor=PALETTE["grid"],
            zeroline=False, showline=False),
        yaxis=dict(title=dict(
            text=f"{C.AXIS_Y.title}<br><span style='font-size:0.78em'>"
                 f"{C.AXIS_Y.subtitle}</span>", font=dict(size=12)),
            range=[lo_y, hi_y], gridcolor=PALETTE["grid"],
            zeroline=False, showline=False),
        hoverlabel=dict(font_family=MONO))
    return fig
```

- [ ] **Step 4: Repoint the old chart test**

In `tests/test_app_imports.py`, delete `test_rrg_figure_shades_four_quadrants` and
`test_rrg_figure_always_shows_all_four_quadrants` (the ones calling
`app_module.rrg_figure`) — `tests/test_viz_rrg_chart.py` now covers both, and
Task 6 removes `rrg_figure` from `app.py`.

- [ ] **Step 5: Run it to verify it passes**

Run: `venv/bin/pytest tests/test_viz_rrg_chart.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add viz/rrg_chart.py tests/test_viz_rrg_chart.py tests/test_app_imports.py
git commit -m "feat(viz): RRG map with trails, plain-English quadrants, hollow mixed dots"
```

---

### Task 6: Tables and cockpit composition (`viz/tables.py`, `app.py`)

**Files:**
- Create: `viz/tables.py`, `tests/test_viz_tables.py`
- Modify: `app.py` (replace `rrg_figure`, `sector_view`, `stock_view`, `main`)
- Modify: `tests/test_app_imports.py`

**Interfaces:**
- Consumes: everything from Tasks 1–5, plus `pipeline.sector_scan`, `pipeline.sector_drill`, `pipeline.sector_trails`.
- Produces:
  - `tables.sector_table(snap, rank_window="medium") -> tuple[pd.DataFrame, dict]` — frame plus `st.column_config` mapping
  - `tables.stock_table(scored) -> tuple[pd.DataFrame, dict]`
  - `app.freshness(snap) -> tuple[str, bool]` — caption text and whether the page should degrade

- [ ] **Step 1: Write the failing test** — `tests/test_viz_tables.py`:

```python
import pandas as pd

from viz import tables


def _snap():
    return pd.DataFrame(
        {"ratio_short": [101.0], "ratio_medium": [102.0], "ratio_long": [103.0],
         "mom_medium": [101.0], "quadrant_medium": ["Leading"],
         "direction": ["accelerating"], "mixed": [False]},
        index=["IT"])


def _scored():
    return pd.DataFrame(
        {"composite": [0.8], "ratio_vs_sector": [102.0], "mom_vs_sector": [101.0],
         "ratio_vs_market": [103.0], "cmf": [0.25], "deliv_trend": [1.5],
         "flag": ["CONFIRMED"], "score_mode": ["cmf+delivery"],
         "as_of": [pd.Timestamp("2026-08-14")],
         "delivery_as_of": [pd.Timestamp("2026-08-14")],
         "rationale": ["RS 100% | Mom 100%"]},
        index=["INFY"])


def test_sector_table_uses_plain_quadrant_names():
    frame, config = tables.sector_table(_snap())
    assert frame.loc["IT", "What it's doing"] == "AHEAD & SPEEDING UP"
    assert set(config) <= set(frame.columns)


def test_sector_table_keeps_the_ranking_number_for_the_bar():
    frame, config = tables.sector_table(_snap())
    assert frame.loc["IT", "Strength"] == 102.0


def test_mixed_becomes_a_worded_column():
    snap = _snap()
    snap.loc["IT", "mixed"] = True
    frame, _ = tables.sector_table(snap)
    assert "Mixed" in frame.loc["IT", "Agreement"]


def test_stock_table_columns_are_worded():
    frame, config = tables.stock_table(_scored())
    for column in ("Score", "Vs sector", "Vs market", "Money flow", "Why"):
        assert column in frame.columns
    assert set(config) <= set(frame.columns)


def test_stock_table_survives_an_empty_frame():
    empty = _scored().iloc[0:0]
    frame, config = tables.stock_table(empty)
    assert frame.empty
    assert isinstance(config, dict)
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/pytest tests/test_viz_tables.py -q`
Expected: FAIL — `ImportError: cannot import name 'tables' from 'viz'`

- [ ] **Step 3: Implement** — `viz/tables.py`:

```python
"""Table shaping: worded columns and Streamlit column configs."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from viz import copy as C


def sector_table(snap: pd.DataFrame, rank_window: str = "medium"):
    if snap.empty:
        return pd.DataFrame(), {}
    frame = pd.DataFrame(index=snap.index)
    frame["What it's doing"] = [C.quadrant_copy(q).plain
                                for q in snap[f"quadrant_{rank_window}"]]
    frame["Strength"] = snap[f"ratio_{rank_window}"].round(2)
    frame["Momentum"] = snap[f"mom_{rank_window}"].round(2)
    frame["10-day"] = snap["ratio_short"].round(2)
    frame["63-day"] = snap["ratio_long"].round(2)
    frame["Agreement"] = ["Mixed — treat as noise" if bool(m) else "Agrees"
                          for m in snap["mixed"].fillna(False)]
    lo = float(min(frame["Strength"].min(), 98.0))
    hi = float(max(frame["Strength"].max(), 102.0))
    config = {
        "Strength": st.column_config.ProgressColumn(
            "Strength", help="100 = moving with the market",
            format="%.2f", min_value=lo, max_value=hi),
    }
    return frame, config


def stock_table(scored: pd.DataFrame):
    columns = ["Score", "Vs sector", "Momentum", "Vs market", "Money flow",
               "Delivery", "Confirmation", "Why"]
    if scored.empty:
        return pd.DataFrame(columns=columns), {}
    frame = pd.DataFrame(index=scored.index)
    frame["Score"] = scored["composite"].round(3)
    frame["Vs sector"] = scored["ratio_vs_sector"].round(2)
    frame["Momentum"] = scored["mom_vs_sector"].round(2)
    frame["Vs market"] = scored["ratio_vs_market"].round(2)
    frame["Money flow"] = scored["cmf"].round(3)
    frame["Delivery"] = scored["deliv_trend"].round(2)
    frame["Confirmation"] = scored["flag"]
    frame["Why"] = scored["rationale"]
    config = {
        "Score": st.column_config.ProgressColumn(
            "Score", help="Blend of relative strength, momentum and money flow",
            format="%.3f", min_value=0.0, max_value=1.0),
    }
    return frame, config
```

- [ ] **Step 4: Rewrite `app.py`**

Replace the whole file below the cache helpers (keep `_code_version`, `_CACHED_SOURCES`,
`_scan`, `_drill` exactly as they are, and add `_trails`):

```python
@st.cache_data(ttl=3600)
def _trails(window: str, code_version: str) -> dict:
    return pipeline.sector_trails(window=window)


def freshness(snap) -> tuple[str, bool]:
    """Caption text plus whether the cockpit should degrade."""
    as_of = snap.attrs.get("as_of")
    coverage = snap.attrs.get("coverage", len(snap))
    universe = snap.attrs.get("universe", len(defaults.SECTORS))
    label = f"{coverage}/{universe}"
    if as_of is None:
        return C.FRESHNESS_STALE.format(date="unknown", coverage=label), True
    date = pd.Timestamp(as_of).date()
    lag = len(pd.bdate_range(pd.Timestamp(as_of).normalize(),
                             pd.Timestamp.today().normalize())) - 1
    incomplete = coverage < universe
    if lag > defaults.MAX_PRICE_LAG_BDAYS or incomplete:
        return C.FRESHNESS_STALE.format(date=date, coverage=label), True
    if lag >= 1:
        return C.FRESHNESS_LAGGING.format(date=date, coverage=label), False
    return C.FRESHNESS_OK.format(date=date, coverage=label), False


def _render_cards(cards) -> None:
    for column, card in zip(st.columns(len(cards)), cards):
        with column:
            st.markdown(
                f"<div class='cockpit-card' style='--accent:{card.accent}'>"
                f"<div class='cockpit-eyebrow'>{card.eyebrow}</div>"
                f"<div class='value'>{card.value}</div>"
                f"<div class='note'>{card.note}</div></div>",
                unsafe_allow_html=True)


def main():
    st.set_page_config(page_title="Sector Rotation", layout="wide")

    refresh = st.sidebar.button("Refresh data")
    window = st.sidebar.selectbox("Time frame", list(defaults.RRG_WINDOWS), index=1)
    show_trails = st.sidebar.checkbox("Show rotation trails", value=True)
    include_delivery = st.sidebar.checkbox("Include delivery %", value=True)

    code_version = _code_version()
    if refresh:
        _scan.clear()
        _drill.clear()
        _trails.clear()
        snap = pipeline.sector_scan(refresh=True, capture_membership=True)
    else:
        snap = _scan(code_version)

    caption, degraded = freshness(snap)
    st.markdown(theme.page_css(degraded), unsafe_allow_html=True)
    st.title("Nifty Sector Rotation")
    st.markdown(
        "<div class='cockpit-eyebrow'>Which part of the market is winning, "
        "and what is turning</div>", unsafe_allow_html=True)
    (st.error if degraded else st.caption)(caption)

    errors = snap.attrs.get("membership_snapshot_errors", [])
    if errors:
        st.warning("Membership snapshots failed for: " + ", ".join(errors))

    _render_cards(summary.headline_cards(snap, window))
    st.divider()

    highlight = st.selectbox("Highlight a sector", ["All"] + list(snap.index))
    trails = _trails(window, code_version) if show_trails else None
    st.plotly_chart(
        rrg_chart.rrg_figure(snap, window, trails=trails,
                             highlight=None if highlight == "All" else highlight),
        use_container_width=True)

    for mark, meaning in C.LEGEND:
        st.markdown(f"<span class='cockpit-eyebrow'>{mark}</span> "
                    f"<span style='color:{theme.PALETTE['text_dim']}'>— {meaning}"
                    "</span>", unsafe_allow_html=True)

    st.divider()
    st.subheader("Every sector")
    frame, config = tables.sector_table(snap, window)
    st.dataframe(frame, column_config=config, use_container_width=True)

    st.subheader("Inside a sector")
    sector = st.selectbox("Sector", list(snap.index), key="drill")
    if sector:
        scored = (pipeline.sector_drill(sector, refresh=True,
                                        include_delivery=include_delivery)
                  if refresh else _drill(sector, include_delivery, code_version))
        if scored.empty:
            st.info(f"{sector}: nothing to rank — no history, or no "
                    f"constituent cleared the liquidity filter.")
        else:
            stock_frame, stock_config = tables.stock_table(scored)
            st.dataframe(stock_frame, column_config=stock_config,
                         use_container_width=True)
```

The imports at the top of `app.py` become:

```python
import hashlib

import pandas as pd
import streamlit as st

import pipeline
from config import defaults
from viz import copy as C
from viz import rrg_chart, summary, tables, theme
```

(`plotly.graph_objects` is no longer imported by `app.py` — the figure lives in
`viz/rrg_chart.py`.)

- [ ] **Step 5: Update `tests/test_app_imports.py`**

Replace the `_scored`-based `test_stock_view_columns` and `test_sector_view_columns_and_rounding`
with a freshness test, since `sector_view`/`stock_view` have moved into `viz/tables.py`:

```python
def test_freshness_degrades_when_stale_or_incomplete(app_module):
    import pandas as pd
    fresh = pd.DataFrame(index=["IT"])
    fresh.attrs.update({"as_of": pd.Timestamp.today().normalize(),
                        "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(fresh)
    assert not degraded and "coverage 16/16" in text

    incomplete = pd.DataFrame(index=["IT"])
    incomplete.attrs.update({"as_of": pd.Timestamp.today().normalize(),
                             "coverage": 12, "universe": 16})
    _, degraded = app_module.freshness(incomplete)
    assert degraded

    old = pd.DataFrame(index=["IT"])
    old.attrs.update({"as_of": pd.Timestamp.today().normalize() - pd.Timedelta(days=30),
                      "coverage": 16, "universe": 16})
    text, degraded = app_module.freshness(old)
    assert degraded and text.startswith("STALE")
```

Also update `test_cached_wrappers_take_the_code_version` to cover `_trails`:

```python
    for fn in (app_module._scan, app_module._drill, app_module._trails):
```

- [ ] **Step 6: Run the full suite**

Run: `venv/bin/pytest`
Expected: all PASS.

- [ ] **Step 7: Launch and look at it**

```bash
venv/bin/streamlit run app.py --server.headless true --server.port 8899
```
Confirm: cards render, trails draw, hollow dots appear for mixed sectors,
highlight dims the rest, tables show worded columns with progress bars.

- [ ] **Step 8: Commit**

```bash
git add viz/tables.py app.py tests/test_viz_tables.py tests/test_app_imports.py
git commit -m "feat(app): cockpit layout — headline cards, map, worded tables"
```

---

### Task 7: README

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Document the visual grammar**

Add after the Method section:

```markdown
## Reading the dashboard

    venv/bin/streamlit run app.py

The four cards answer the question in plain English; the map shows the detail.

- **Position** is everything: 100 on either axis means "same as the market".
  Right of centre is ahead, above centre is gaining strength.
- **A hollow dot** means the 10-day and 21-day readings disagree. Treat it as
  noise until they line up.
- **Faded** means the data is behind. If prices are stale or a sector is
  missing, the whole page desaturates rather than quietly showing old numbers.
- **The trail** is the last six weeks, so you can see whether a sector is
  arriving in a quadrant or leaving it.

Colour is strict: green is ahead and extending, amber ahead but fading, blue
behind but turning, red behind and slipping, grey inside the neutral band.
Greys and teals are structure — axes and rails — and never mean direction.
```

- [ ] **Step 2: Run the suite once more**

Run: `venv/bin/pytest`
Expected: all PASS.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: how to read the cockpit"
```

---

## Self-review notes

- **Spec coverage**: visual grammar → Task 3 (palette/CSS) + Task 5 (encodings);
  headline strip → Task 4; map with trails, plain quadrants, neutral handling →
  Tasks 2 and 5; tables → Task 6; honest degradation → Task 6 (`freshness` +
  `page_css(degraded=True)`); `viz/` structure → Tasks 1, 3, 4, 5, 6; testing
  requirements → each task's test step; out-of-scope items (no maths changes,
  no hosting, CLI untouched beyond shared copy) respected throughout.
- **Placeholder scan**: no TBDs; every code step carries real code.
- **Type consistency**: `Card(eyebrow, value, note, accent)` in Task 4 matches
  `_render_cards` in Task 6; `rrg_figure(snap, window, trails, highlight)` in
  Task 5 matches its call in Task 6; `sector_trails(window=..., points=...)`
  in Task 2 matches `_trails` in Task 6; `quadrant_copy` returns `Quadrant`
  with `.plain`/`.technical`/`.blurb` used consistently in Tasks 4, 5, 6.
- **Known risk**: `test_mixed_rows_render_hollow_and_confirmed_rows_filled`
  reads Plotly marker colours, which are returned as tuples for per-point
  arrays. If the assertion shape fails, read `fig.data[i].marker.color`
  directly and compare lists — do not weaken the assertion to "not empty".
