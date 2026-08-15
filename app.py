"""Streamlit cockpit: headline cards, the RRG map, and the tables under it.

Run: venv/bin/streamlit run app.py

Composition only — every figure, string, and table shape lives in viz/.
"""
from __future__ import annotations

import hashlib

import pandas as pd
import streamlit as st

import pipeline
from config import defaults
from viz import copy as C
from viz import rrg_chart, summary, tables, theme

# Modules whose code determines the shape of the cached frames.
_CACHED_SOURCES = (
    [defaults.PROJECT_ROOT / "pipeline.py", defaults.PROJECT_ROOT / "config" / "defaults.py"]
    + sorted((defaults.PROJECT_ROOT / "engine").glob("*.py"))
    + sorted((defaults.PROJECT_ROOT / "data_layer").glob("*.py"))
)


def _code_version() -> str:
    """Fingerprint of the modules that build the cached frames.

    `st.cache_data` keys on the decorated function's own code and arguments,
    not on the functions it calls. Editing pipeline.py or the engine under a
    running server therefore leaves pre-edit frames in the cache while the
    reloaded view code expects the new columns. Passing this fingerprint as an
    argument turns any such edit into a cache miss.
    """
    digest = hashlib.sha256()
    for path in _CACHED_SOURCES:
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


@st.cache_data(ttl=3600)
def _scan(code_version: str) -> pd.DataFrame:
    return pipeline.sector_scan(refresh=False)


@st.cache_data(ttl=3600)
def _drill(sector: str, include_delivery: bool, code_version: str) -> pd.DataFrame:
    return pipeline.sector_drill(sector, refresh=False,
                                 include_delivery=include_delivery)


@st.cache_data(ttl=3600)
def _trails(window: str, code_version: str) -> dict:
    return pipeline.sector_trails(window=window)


def freshness(snap) -> tuple[str, bool]:
    """Caption text plus whether the cockpit should degrade.

    A cockpit that silently presents stale data as current is worse than no
    cockpit, so lag and incomplete coverage both desaturate the page.
    """
    as_of = snap.attrs.get("as_of")
    coverage = snap.attrs.get("coverage", len(snap))
    universe = snap.attrs.get("universe", len(defaults.SECTORS))
    label = f"{coverage}/{universe}"
    if as_of is None:
        return C.FRESHNESS_STALE.format(date="unknown", coverage=label), True
    date = pd.Timestamp(as_of).date()
    lag = len(pd.bdate_range(pd.Timestamp(as_of).normalize(),
                             pd.Timestamp.today().normalize())) - 1
    if lag > defaults.MAX_PRICE_LAG_BDAYS or coverage < universe:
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


def _render_legend() -> None:
    items = "".join(
        f"<span style='margin-right:1.6rem'>"
        f"<span class='cockpit-eyebrow'>{mark}</span> "
        f"<span style='color:{theme.PALETTE['text_dim']};font-size:0.8rem'>"
        f"— {meaning}</span></span>"
        for mark, meaning in C.LEGEND)
    st.markdown(f"<div style='margin-top:-0.5rem'>{items}</div>",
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
    st.markdown("<div class='cockpit-eyebrow'>Which part of the market is "
                "winning, and what is turning</div>", unsafe_allow_html=True)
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
    _render_legend()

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


# Streamlit executes this file as __main__, so the guard runs the dashboard
# under `streamlit run` while keeping the module importable for tests.
if __name__ == "__main__":
    main()
