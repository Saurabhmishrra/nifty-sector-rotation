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
