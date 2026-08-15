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


def test_cards_html_is_one_grid_so_every_card_shares_a_height():
    """Cards must live in a single grid container. One markdown block per
    Streamlit column gives each card its natural height, so whichever card's
    text wraps ends up taller than the rest."""
    snap = _snap([_row("IT", 102.0, 101.0, "Leading")])
    markup = summary.cards_html(summary.headline_cards(snap))
    assert markup.count("cockpit-cards") == 1
    assert markup.count("cockpit-card'") == 4
    assert markup.startswith("<div class='cockpit-cards'>")
    assert markup.endswith("</div>")


def test_cards_html_escapes_its_content():
    cards = [summary.Card("EYEBROW", "<script>x</script>", "note & more", "#fff")]
    markup = summary.cards_html(cards)
    assert "<script>" not in markup
    assert "&amp;" in markup


def test_empty_snapshot_still_returns_four_cards():
    snap = pd.DataFrame(columns=["ratio_medium", "mom_medium",
                                 "quadrant_medium", "mixed"])
    cards = summary.headline_cards(snap)
    assert len(cards) == 4
    assert all(c.value == C.NOTHING for c in cards)
