"""The plain-English answer layer: four cards that say what the map shows."""
from __future__ import annotations

import html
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
    if not len(frame):
        return C.NOTHING
    return ", ".join(C.sector_name(k) for k in frame.index[:limit])


def cards_html(cards: list[Card]) -> str:
    """All four cards inside one grid.

    They must be a single grid rather than one markdown block per Streamlit
    column: `height: 100%` resolves against the parent, and a Streamlit column
    wrapper has no definite height, so per-column cards take their natural
    height and whichever card's text happens to wrap stands proud of the row.
    A grid with stretched items makes every card as tall as the tallest.
    """
    cells = "".join(
        f"<div class='cockpit-card' style='--accent:{html.escape(card.accent)}'>"
        f"<div class='cockpit-eyebrow'>{html.escape(card.eyebrow)}</div>"
        f"<div class='value'>{html.escape(card.value)}</div>"
        f"<div class='note'>{html.escape(card.note)}</div>"
        "</div>"
        for card in cards)
    return f"<div class='cockpit-cards'>{cells}</div>"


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
        Card(C.HEADLINE_FASTEST, C.sector_name(by_ratio.index[0]), top_copy.blurb,
             QUADRANT_COLOR.get(top[quadrant], PALETTE["structure"])),
        Card(C.HEADLINE_ROTATING_IN, _names(improving),
             C.quadrant_copy("Improving").blurb, QUADRANT_COLOR["Improving"]),
        Card(C.HEADLINE_LOSING_STEAM, _names(weakening),
             C.quadrant_copy("Weakening").blurb, QUADRANT_COLOR["Weakening"]),
        Card(C.HEADLINE_NOISE, _names(mixed),
             "Short and medium term disagree — wait for them to line up.",
             PALETTE["neutral"]),
    ]
