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

GROWTH_HEADING = "How much each sector actually gained"
GROWTH_BLURB = ("Plain returns against the market — not a signal, just what "
                "has been working. Positive means it beat the Nifty 500 over "
                "that stretch.")
HORIZON_LABELS = {"1M": "1 month", "3M": "3 months",
                  "6M": "6 months", "12M": "12 months"}

HEADLINE_FASTEST = "FASTEST RIGHT NOW"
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


def rank_phrase(rank: float) -> str:
    """A percentile within the drilled sector, said plainly."""
    if rank is None or rank != rank:            # NaN
        return "—"
    if rank >= 0.999:
        return "Strongest in sector"
    if rank >= 0.80:
        return "Top 20%"
    if rank >= 0.60:
        return "Upper third"
    if rank >= 0.40:
        return "Middle"
    if rank >= 0.20:
        return "Lower third"
    return "Weakest in sector"


def moneyflow_phrase(flag: str) -> str:
    """The confirmation flag already blends CMF and delivery — say what it
    means rather than printing both raw inputs next to their own summary."""
    return {
        "CONFIRMED": "Buying confirmed",
        "PARTIAL": "Mixed signals",
        "WEAK": "No buying",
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

DRILL_HEADING = "Which stocks are leading"
DRILL_BLURB = ("Ranked inside the sector, so a stock scores well on its own "
               "merit rather than because its whole sector is hot.")
MAP_HEADING = "Where every sector sits"
MAP_BLURB = ("Right of centre is ahead of the market; above centre means that "
             "lead is still building.")
