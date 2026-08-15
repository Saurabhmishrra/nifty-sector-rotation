# Dashboard Cockpit Redesign — Design Spec

Status: approved by the user 2026-08-15 (scope: full cockpit; trails: yes;
wording: plain English leads).

## Goal

Rebuild the Streamlit dashboard so it reads as one designed instrument rather
than a Plotly default with dataframes under it, and so someone who has never
heard of an RRG can still answer "which sector is strongest, and what is
turning?" in a few seconds.

Reference: the Terra CPR research cockpit (`~/Documents/New project/Terra_CPR`,
`DASHBOARD.md`). Its grammar is adapted, not copied.

## Visual grammar

Terra CPR works because one organizing rule governs every element, and two
encodings carry meaning beyond colour. This dashboard needs its own rule.

**The rule: everything is a position relative to the market.** The centerline
at 100 is the single reference. Every mark is placed, coloured, or sized by
where it sits against that line.

**Colour is strict.**

| Hue | Meaning | Never used for |
| --- | --- | --- |
| green | ahead of the market, and extending | anything else |
| amber | ahead of the market, but fading | data problems |
| blue | behind the market, but turning up | structure |
| red | behind the market, and slipping | errors |
| grey | inside the neutral band — too close to call | direction |
| desaturated teal-grey | structure only: axes, rails, centerlines, grid | direction |

Structure and direction never share a hue. Data problems are signalled by
desaturation and explicit text, never by an accent colour, because amber is
already spoken for.

**Two encodings beyond colour:**

- **A hollow dot has not cleared the agreement check.** It is the existing
  `mixed` flag: the short (10d) and medium (21d) RS-Ratios sit on opposite
  sides of 100. In practice this is the most common reason a reading should
  not be acted on, so it gets its own visual channel instead of a checkbox
  column in a table.
- **Faded means the data is behind.** Driven by `as_of` lag and sector
  coverage. If the snapshot is stale or coverage is below the full universe,
  the whole cockpit desaturates and the age becomes prominent. A cockpit that
  silently presents stale data as current is worse than no cockpit.

## Layout

Top to bottom:

1. **Header** — title, one-line description, and a freshness chip carrying the
   `as_of` date and `coverage`/`universe`. The chip is green when current,
   amber when lagging, red when stale or incomplete.
2. **Headline strip** — four cards in ordinary sentences, the plain-English
   answer layer:
   - `FASTEST RIGHT NOW` — highest RS-Ratio sector, with its plain quadrant name
   - `ROTATING IN` — up to three `Improving` sectors, strongest momentum first
   - `LOSING STEAM` — up to three `Weakening` sectors, weakest momentum first
   - `TREAT AS NOISE` — sectors whose `mixed` flag is set, or "none"
3. **The map** — the RRG scatter, large, with trails.
4. **Sector table** — sorted rows with an inline RS-Ratio bar, plain quadrant
   name, and the agreement flag as a chip.
5. **Drill-down** — sector picker, then per-stock rows with a composite score
   bar, confirmation chip, and rationale.

## The map

- Quadrant corners are labelled in plain English first, with the technical name
  small and dim beneath: `AHEAD & SPEEDING UP` over `Leading`.
- Axis titles carry a subtitle rather than a bare label:
  x = `RELATIVE STRENGTH →` / `100 = moving with the market · right = ahead`,
  y = `MOMENTUM ↑` / `above 100 = strength building`.
- A bottom legend explains every mark in words: filled, hollow, faded, trail.
- **Trails**: each sector's last 6 weekly positions, drawn as a thin fading
  line into the current dot. Rendered at low opacity by default so sixteen of
  them read as texture rather than spaghetti. A highlight selector brings one
  sector forward and dims the rest; a toggle switches trails off entirely.
- **Neutral** sectors (either axis within `RRG_NEUTRAL_BAND` of 100) render as
  a grey dot and are never forced into a quadrant.

## Structure

A new `viz/` package, so `app.py` returns to composition only:

| File | Responsibility |
| --- | --- |
| `viz/theme.py` | palette, font stack, and the page CSS — the one place the grammar is defined |
| `viz/copy.py` | every plain-English string, so the CLI and dashboard cannot drift apart |
| `viz/rrg_chart.py` | the Plotly figure: quadrants, trails, legend |
| `viz/summary.py` | the headline strip, computed from a snapshot |
| `viz/tables.py` | column configs and renamed frames for the two tables |

Engine and pipeline additions:

- `engine/rrg.py` gains `rrg_trail(rs, window, points, step)` returning the last
  `points` positions sampled every `step` bars, from the series `rs_ratio` and
  `rs_momentum` already compute. Pure, no I/O.
- `pipeline.py` gains `sector_trails(...)` returning `dict[str, DataFrame]`,
  built from the same cached close panel the scan uses. No new fetching:
  verified 2026-08-15 that the cache holds 197 usable RRG history points and 40
  weekly positions per sector.

Everything in `viz/` is a pure function taking frames and returning figures,
strings, or config — testable exactly like the existing
`test_rrg_figure_shades_four_quadrants`.

## Testing

- `viz/copy.py`: every quadrant the engine can emit, including `Neutral` and
  `N/A`, has plain-English copy — a missing key must fail a test, not render
  blank in the UI.
- `viz/summary.py`: headline cards against a constructed snapshot, including
  the empty cases (no Improving sectors, no mixed sectors).
- `viz/rrg_chart.py`: four quadrant regions shaded, trails present when passed
  and absent when not, hollow markers for `mixed` rows, neutral rows grey.
- `engine/rrg.py`: `rrg_trail` returns the requested number of points, in
  chronological order, ending at the current position, and degrades to fewer
  points rather than raising when history is short.
- The existing `test_app_imports.py` guarantees continue to hold: no top-level
  calls, and `code_version` still reaches both cached wrappers.

## Out of scope

- Changing any scoring, ranking, or RRG mathematics. This is presentation only;
  identical numbers in, better presentation out.
- Hosting or deployment.
- The CLI's rich tables, beyond importing shared copy from `viz/copy.py`.
