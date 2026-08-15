"""Streamlit cockpit: headline cards, the RRG map, and the tables under it.

Run: venv/bin/streamlit run app.py

Composition only — every figure, string, and table shape lives in viz/.
"""
from __future__ import annotations

import hashlib
import os

import pandas as pd
import streamlit as st

import pipeline
import publish_store
from config import defaults
from data_layer import atomic
from viz import copy as C
from viz import growth as growth_view
from viz import rrg_chart, summary, tables, theme

PUBLISH_DIR = defaults.PROJECT_ROOT / "publish"
REFRESH_LOCK = defaults.DATA_DIR / "refresh.lock"


def _truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() not in ("", "0", "false", "no")


def _deployed() -> bool:
    """True unless this environment has explicitly opted into mutation.

    Read-only is the default. The previous flag failed *open*: with
    SR_DEPLOYED absent or misspelled, a public app showed the Refresh button
    and let any visitor trigger NSE traffic and cache writes. Mutation is now
    opt-in via SR_ALLOW_LOCAL_REFRESH=1, so every unknown environment — a new
    host, a typo'd secret, a forgotten config — lands in published mode.

    SR_DEPLOYED is still honoured so existing deployments keep working, but it
    is no longer what makes a deployment safe.
    """
    if _truthy("SR_DEPLOYED"):
        return True
    return not _truthy("SR_ALLOW_LOCAL_REFRESH")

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


# Deploy-mode readers: keyed on the manifest's generated_at so a data push
# invalidates the cache; short TTL so a redeployed container notices too.
@st.cache_data(ttl=3600)
def _growth(code_version: str):
    return pipeline.sector_growth()


@st.cache_data(ttl=600)
def _scan_published(generated_at: str) -> pd.DataFrame:
    return publish_store.read_scan(PUBLISH_DIR)


@st.cache_data(ttl=600)
def _growth_published(generated_at: str):
    return publish_store.read_growth(PUBLISH_DIR)


@st.cache_data(ttl=600)
def _trails_published(window: str, generated_at: str) -> dict:
    return publish_store.read_trails(PUBLISH_DIR, window)


@st.cache_data(ttl=600)
def _drill_published(sector: str, generated_at: str) -> pd.DataFrame:
    return publish_store.read_drill(PUBLISH_DIR, sector)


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
    # One grid, not one st.column per card — see summary.cards_html.
    st.markdown(summary.cards_html(cards), unsafe_allow_html=True)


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

    deployed = _deployed()
    window = st.sidebar.selectbox("Time frame", list(defaults.RRG_WINDOWS), index=1)
    show_trails = st.sidebar.checkbox("Show rotation trails", value=True)

    generated_at = ""
    if deployed:
        refresh = False
        include_delivery = True
        code_version = ""
        st.sidebar.caption("Data updates daily after market close (IST).")
        try:
            generated_at = publish_store.read_manifest(PUBLISH_DIR)["generated_at"]
            snap = _scan_published(generated_at)
        except FileNotFoundError:
            st.error("No published data yet — run scripts/publish.py and push.")
            return
        except publish_store.BundleInvalid as exc:
            st.error("The published data looks wrong, so nothing is being "
                     f"shown rather than showing something misleading.\n\n"
                     f"**Problem:** {exc}")
            st.caption("Fix: re-run `scripts/publish.py` on the machine that "
                       "builds the bundle, then commit and push.")
            return
    else:
        refresh = st.sidebar.button("Refresh data")
        include_delivery = st.sidebar.checkbox("Include delivery %", value=True)
        code_version = _code_version()
        if refresh:
            # Serialise across sessions, and clear the caches only once the
            # refresh has actually succeeded: clearing first meant a failed
            # refresh threw away a perfectly good cached scan.
            with atomic.refresh_lock(REFRESH_LOCK, blocking=False) as acquired:
                if not acquired:
                    st.warning("A refresh is already running in another "
                               "session — showing the current data.")
                    snap = _scan(code_version)
                else:
                    try:
                        snap = pipeline.sector_scan(refresh=True,
                                                    capture_membership=True)
                    except Exception as exc:            # noqa: BLE001
                        st.error(f"Refresh failed ({exc}). Showing the last "
                                 f"good data instead.")
                        snap = _scan(code_version)
                    else:
                        _scan.clear()
                        _drill.clear()
                        _trails.clear()
                        _growth.clear()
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
    if not show_trails:
        trails = None
    elif deployed:
        trails = _trails_published(window, generated_at)
    else:
        trails = _trails(window, code_version)
    st.plotly_chart(
        rrg_chart.rrg_figure(snap, window, trails=trails,
                             highlight=None if highlight == "All" else highlight),
        use_container_width=True)
    _render_legend()

    st.divider()
    st.subheader("Every sector")
    frame, config = tables.sector_table(snap, window)
    st.dataframe(frame, column_config=config, use_container_width=True)

    st.subheader(C.GROWTH_HEADING)
    st.caption(C.GROWTH_BLURB)
    excess, bench_ret = (_growth_published(generated_at) if deployed
                         else _growth(code_version))
    if excess.empty:
        st.info("Not enough history yet for the growth view.")
    else:
        st.dataframe(growth_view.style_growth(growth_view.growth_table(excess)),
                     use_container_width=True)
        market_line = growth_view.market_caption(bench_ret)
        if market_line:
            st.caption(market_line)

    st.subheader("Inside a sector")
    sector = st.selectbox("Sector", list(snap.index), key="drill")
    if sector:
        if deployed:
            scored = _drill_published(sector, generated_at)
        elif refresh:
            scored = pipeline.sector_drill(sector, refresh=True,
                                           include_delivery=include_delivery)
        else:
            scored = _drill(sector, include_delivery, code_version)
        if scored.empty:
            reason = ""
            if deployed:
                try:
                    reason = publish_store.read_manifest(
                        PUBLISH_DIR).get("unavailable", {}).get(sector, "")
                except Exception:                       # noqa: BLE001
                    reason = ""
            if reason:
                st.warning(f"{sector}: not published in today's bundle "
                           f"({reason}). Showing nothing rather than "
                           f"yesterday's ranking.")
            else:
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
