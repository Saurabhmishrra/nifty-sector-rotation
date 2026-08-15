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
