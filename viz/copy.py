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
                        "Relative strength is above its recent norm and improving."),
    "Weakening": Quadrant("Weakening", "AHEAD BUT FADING", "Weakening",
                          "Relative strength is above its recent norm, but fading."),
    "Improving": Quadrant("Improving", "BEHIND BUT TURNING", "Improving",
                          "Relative strength is below its recent norm, but turning up."),
    "Lagging": Quadrant("Lagging", "BEHIND & SLIPPING", "Lagging",
                        "Relative strength is below its recent norm and weakening."),
    "Neutral": Quadrant("Neutral", "MOVING WITH THE MARKET", "Neutral",
                        "Too close to its recent relative-strength norm to call."),
    "N/A": Quadrant("N/A", "NOT ENOUGH HISTORY", "N/A",
                    "Not enough price history to place this yet."),
}


def quadrant_copy(name: str) -> Quadrant:
    return QUADRANTS.get(name, QUADRANTS["N/A"])


AXIS_X = Axis("RELATIVE STRENGTH  →",
              "100 = recent relative-strength norm vs market  ·  right = above it")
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

GROWTH_HEADING = "How much each sector beat the market by"
GROWTH_BLURB = ("Excess return versus the Nifty 500 — not the sector's total "
                "return and not a signal. Positive means the sector did better "
                "over that stretch.")
HORIZON_LABELS = {"1M": "1 month", "3M": "3 months",
                  "6M": "6 months", "12M": "12 months"}

# "Which stocks carried it" was wrong on any losing row: FMCG is -9.5% over
# three months while its strongest constituent is +28%. These are the best
# names in the sector, which is not the same claim as the sector doing well.
LEADERS_COLUMN = "Best vs market ({horizon})"
LEADERS_HELP = ("The constituents with the biggest excess return over the "
                "same stretch, measured against the same Nifty 500. Liquid "
                "current members only; membership changes during the period "
                "are not reconstructed. A sector can be behind the market and "
                "still hold stocks well ahead of it. This is what already "
                "happened — not a pick or the ranking above.")


def leaders_phrase(picks) -> str:
    """'COFORGE +37%, OFSS +26%' — name and number stay together.

    Names alone would invite the reader to assume they are ordered by
    something other than the return the row is already showing.
    """
    if not picks:
        return "—"
    return ", ".join(f"{symbol} {value:+.0%}" for symbol, value in picks)

HEADLINE_FASTEST = "STRONGEST RELATIVE TREND"
HEADLINE_ROTATING_IN = "ROTATING IN"
HEADLINE_LOSING_STEAM = "LOSING STEAM"
HEADLINE_NOISE = "TREAT AS NOISE"
NOTHING = "none"


# --- Plain-English rendering of the internal numbers -------------------------
#
# The dashboard was showing its own machinery: "Vs sector 103.28" is a z-score
# rescaled around 100, whose whole cohort range is about 98–104. A reader sees
# a price or a percentage. Meanwhile the percentile rank we already compute
# says the useful thing outright, so that is what gets shown.

from config.defaults import SECTOR_DISPLAY_NAMES


def sector_name(key: str) -> str:
    """'CONSUMER_DUR' is a storage key, not a label."""
    return SECTOR_DISPLAY_NAMES.get(key, key.replace("_", " ").title())


def rank_phrase(rank: float, noun: str = "sector") -> str:
    """A percentile within the drilled sector, said plainly."""
    if rank is None or rank != rank:            # NaN
        return "—"
    if rank >= 0.999:
        return f"Strongest in {noun}"
    if rank >= 0.80:
        return "Top 20%"
    if rank >= 2 / 3:
        return "Upper third"
    if rank >= 1 / 3:
        return "Middle third"
    if rank >= 0.20:
        return "Lower third"
    return "Bottom 20%"


def moneyflow_phrase(flag: str) -> str:
    """The confirmation flag already blends CMF and delivery — say what it
    means rather than printing both raw inputs next to their own summary."""
    return {
        "CONFIRMED": "Buying confirmed",
        "PARTIAL": "Mixed confirmation",
        "WEAK": "Buying not confirmed",
        "N/A": "No delivery data",
    }.get(flag, flag)


STOCK_TABLE_HELP = {
    "Score": "Blend of strength, momentum and money flow. Higher is stronger.",
    "Strength in sector": "Where this stock ranks against others in the same sector.",
    "Momentum": "Whether that strength is building or fading.",
    "Money flow": "Whether buying volume and delivery back the move up.",
}

RAW_TOGGLE_LABEL = "Show raw numbers"
RAW_TOGGLE_HELP = ("Adds the underlying RRG values (rescaled around 100), "
                   "CMF and delivery change in percentage points.")

# One control governs the map and the stock table, so it is labelled for what
# the reader gets, not for what it does to the chart. "Highlight" named a
# visual effect and read as decorative; this names the outcome.
FOCUS_LABEL = "Pick a sector"
FOCUS_HELP = ("Grows it on the map, brightens its path, and lists its stocks "
              "below. Opens on the strongest sector.")

# The heading carries the choice, so the table never floats without saying
# which sector it belongs to.
DRILL_HEADING = "Leading stocks in {sector}"
DRILL_BLURB = ("Ranked inside the sector, so a stock scores well on its own "
               "merit rather than because its whole sector is hot.")
MAP_HEADING = "Where every sector sits"
MAP_BLURB = ("Right of centre means relative strength is above its recent norm; "
             "above centre means that strength is still building.")


def for_noun(sector_copy: str, noun: str) -> str:
    """Adapt approved sector copy for another index universe."""
    if noun not in {"sector", "theme"}:
        raise ValueError(f"unsupported index noun {noun!r}")
    return sector_copy if noun == "sector" else sector_copy.replace("sector", noun)
