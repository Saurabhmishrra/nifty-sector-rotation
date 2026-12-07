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


def _bundle_root(universe_key: str):
    return (PUBLISH_DIR if universe_key == defaults.DEFAULT_UNIVERSE
            else PUBLISH_DIR / universe_key)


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
def _scan(universe_key: str, code_version: str) -> pd.DataFrame:
    return pipeline.sector_scan(refresh=False, universe_key=universe_key)


@st.cache_data(ttl=3600)
def _drill(sector: str, include_delivery: bool, code_version: str) -> pd.DataFrame:
    return pipeline.sector_drill(sector, refresh=False,
                                 include_delivery=include_delivery)


@st.cache_data(ttl=3600)
def _trails(universe_key: str, window: str, code_version: str) -> dict:
    return pipeline.sector_trails(window=window, universe_key=universe_key)


# Deploy-mode readers: keyed on the manifest's generated_at so a data push
# invalidates the cache; short TTL so a redeployed container notices too.
@st.cache_data(ttl=3600)
def _growth(universe_key: str, code_version: str):
    return pipeline.sector_growth(universe_key=universe_key)


@st.cache_data(ttl=3600)
def _leaders(universe_key: str, code_version: str):
    return (pipeline.sector_leaders(universe_key=universe_key),
            defaults.LEADERS_HORIZON)


@st.cache_data(ttl=600)
def _scan_published(universe_key: str, generated_at: str) -> pd.DataFrame:
    return publish_store.read_scan(_bundle_root(universe_key))


@st.cache_data(ttl=600)
def _growth_published(universe_key: str, generated_at: str):
    return publish_store.read_growth(_bundle_root(universe_key))


@st.cache_data(ttl=600)
def _trails_published(universe_key: str, window: str,
                      generated_at: str) -> dict:
    return publish_store.read_trails(_bundle_root(universe_key), window)


@st.cache_data(ttl=600)
def _drill_published(universe_key: str, sector: str,
                     generated_at: str) -> pd.DataFrame:
    return publish_store.read_drill(_bundle_root(universe_key), sector)


@st.cache_data(ttl=600)
def _leaders_published(universe_key: str, generated_at: str):
    return publish_store.read_leaders(_bundle_root(universe_key))


@st.cache_data(ttl=600)
def _validate_published(universe_key: str, generated_at: str) -> dict:
    """Validate the complete generation before any part reaches the UI."""
    return publish_store.validate_bundle(_bundle_root(universe_key))


def freshness(snap) -> tuple[str, bool]:
    """Caption text plus whether the cockpit should degrade.

    A cockpit that silently presents stale data as current is worse than no
    cockpit, so lag and incomplete coverage both desaturate the page.
    """
    as_of = snap.attrs.get("as_of")
    coverage = snap.attrs.get("coverage", len(snap))
    fallback = defaults.universe_indices(
        snap.attrs.get("universe_key", defaults.DEFAULT_UNIVERSE))
    universe = snap.attrs.get("universe", len(fallback))
    label = f"{coverage}/{universe}"
    if as_of is None:
        return C.FRESHNESS_STALE.format(date="unknown", coverage=label), True
    date = pd.Timestamp(as_of).date()
    # Measured against the last session NSE should have published, not against
    # today: before the evening archives land, today's close does not exist
    # anywhere, and calling that "STALE" burned the warning on normal data.
    lag = len(pd.bdate_range(pd.Timestamp(as_of).normalize(),
                             pipeline.expected_session())) - 1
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


def _local_sector_view(universe_key: str, window: str, code_version: str,
                       refresh: bool,
                       show_trails: bool):
    """Return the snapshot and its trails as one coherent render pair.

    Normal reruns retain the independent Streamlit caches.  A Refresh data
    action bypasses them, derives both artifacts from one freshly fetched
    price panel, and invalidates the old entries only after that pair succeeds.
    """
    def cached_view():
        snap = _scan(universe_key, code_version)
        trails = (_trails(universe_key, window, code_version)
                  if show_trails else None)
        return snap, trails

    if not refresh:
        return cached_view()

    with atomic.refresh_lock(REFRESH_LOCK, blocking=False) as acquired:
        if not acquired:
            st.warning("A refresh is already running in another session — "
                       "showing the current data.")
            return cached_view()
        try:
            snap, trails = pipeline.sector_snapshot_and_trails(
                window=window, refresh=True, capture_membership=True,
                universe_key=universe_key)
        except Exception as exc:                    # noqa: BLE001
            st.error(f"Refresh failed ({exc}). Showing the last good data "
                     f"instead.")
            return cached_view()

        _scan.clear()
        _drill.clear()
        _trails.clear()
        _growth.clear()
        _leaders.clear()
        return snap, trails if show_trails else None


def main():
    st.set_page_config(page_title="Sector Rotation", layout="wide")

    deployed = _deployed()
    universe_key = st.sidebar.radio(
        "Universe", list(defaults.UNIVERSE_KEYS),
        format_func=lambda key: defaults.UNIVERSE_LABELS[key])
    noun = defaults.UNIVERSE_NOUNS[universe_key]
    bundle_root = _bundle_root(universe_key)
    window = st.sidebar.selectbox("Time frame", list(defaults.RRG_WINDOWS), index=1)
    show_trails = st.sidebar.checkbox("Show rotation trails", value=True)

    generated_at = ""
    if deployed:
        refresh = False
        include_delivery = True
        code_version = ""
        st.sidebar.caption("Data updates daily after market close (IST).")
        try:
            generated_at = publish_store.read_manifest(bundle_root)["generated_at"]
            _validate_published(universe_key, generated_at)
            snap = _scan_published(universe_key, generated_at)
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
        trails = (_trails_published(universe_key, window, generated_at)
                  if show_trails else None)
    else:
        refresh = st.sidebar.button("Refresh data")
        include_delivery = st.sidebar.checkbox("Include delivery %", value=True)
        code_version = _code_version()
        snap, trails = _local_sector_view(
            universe_key, window, code_version, refresh, show_trails)

    caption, degraded = freshness(snap)
    st.markdown(theme.page_css(degraded), unsafe_allow_html=True)
    show_raw = st.sidebar.checkbox(C.RAW_TOGGLE_LABEL, value=False,
                                   help=C.RAW_TOGGLE_HELP)

    st.markdown(
        f"<div class='cockpit-header'><h1>Nifty {noun.title()} Rotation</h1>"
        f"<p class='cockpit-sub'>Which {noun} is winning, "
        f"and what is turning</p>"
        f"<p class='cockpit-freshness{' stale' if degraded else ''}'>"
        f"{caption}</p></div>", unsafe_allow_html=True)

    errors = snap.attrs.get("membership_snapshot_errors", [])
    if errors:
        st.warning("Membership snapshots failed for: " + ", ".join(errors))

    _render_cards(summary.headline_cards(snap, window))
    st.divider()

    # The map is the page. It answers "where is the market rotating" in one
    # look, and the stock list directly under it answers "so what do I buy" —
    # same question, one level down. Nothing goes between them.
    keys = list(snap.index)                       # already sorted strongest-first
    st.subheader(C.for_noun(C.MAP_HEADING, noun))
    st.caption(C.MAP_BLURB)

    # One control for the whole section. There used to be two sector dropdowns
    # on the page — "Highlight" over the map and "Sector" over the stock table
    # — which asked the reader to make the same choice twice and gave the first
    # one nothing visible to do. This picks the sector once: it grows on the
    # map, brightens its trail, and fills the table below.
    labels = {C.sector_name(k): k for k in keys}
    picked = (st.selectbox(C.for_noun(C.FOCUS_LABEL, noun), list(labels),
                           key=f"focus_{universe_key}",
                           help=C.for_noun(C.FOCUS_HELP, noun))
              if labels else None)
    sector = labels.get(picked) if picked else None
    highlight = sector
    st.plotly_chart(
        rrg_chart.rrg_figure(snap, window, trails=trails, highlight=highlight),
        width="stretch")
    _render_legend()

    st.divider()
    st.subheader(C.DRILL_HEADING.format(sector=picked) if picked
                 else C.DRILL_HEADING.format(sector=f"this {noun}"))
    st.caption(C.for_noun(C.DRILL_BLURB, noun))
    if sector:
        if deployed:
            scored = _drill_published(universe_key, sector, generated_at)
        elif refresh:
            try:
                scored = pipeline.sector_drill(
                    sector, refresh=True, include_delivery=include_delivery)
            except Exception as exc:                 # noqa: BLE001
                st.error(f"Stock refresh failed ({exc}). Showing the last "
                         "good ranking instead.")
                scored = _drill(sector, include_delivery, code_version)
        else:
            scored = _drill(sector, include_delivery, code_version)
        if scored.empty:
            reason = ""
            if deployed:
                try:
                    reason = publish_store.read_manifest(
                        bundle_root).get("unavailable", {}).get(sector, "")
                except Exception:                       # noqa: BLE001
                    reason = ""
            if reason:
                st.warning(f"{picked}: not published in today's bundle "
                           f"({reason}). Showing nothing rather than "
                           f"yesterday's ranking.")
            else:
                st.info(f"{picked}: nothing to rank — no history, or no "
                        f"constituent cleared the liquidity filter.")
        else:
            stock_frame = tables.stock_table(
                scored, raw=show_raw, index_noun=noun)
            st.dataframe(stock_frame,
                         column_config=tables.stock_column_config(
                             stock_frame, index_noun=noun),
                         width="stretch")

    with st.expander(f"Every {noun}, in a table"):
        frame, config = tables.sector_table(
            snap, window, index_label=noun.title())
        st.dataframe(frame, column_config=config, width="stretch")

    st.divider()
    st.subheader(C.for_noun(C.GROWTH_HEADING, noun))
    st.caption(C.for_noun(C.GROWTH_BLURB, noun))
    excess, bench_ret = (_growth_published(universe_key, generated_at)
                         if deployed else _growth(universe_key, code_version))
    if excess.empty:
        st.info("Not enough history yet for the growth view.")
    else:
        # Context, like the strip itself: if the leaders are missing the table
        # loses a column, not its meaning.
        try:
            leaders, leaders_horizon = (
                _leaders_published(universe_key, generated_at)
                if deployed else _leaders(universe_key, code_version))
        except Exception as exc:                     # noqa: BLE001
            print(f"warning: leaders column unavailable: {exc}")
            leaders, leaders_horizon = {}, ""
        frame = growth_view.growth_table(
            excess, leaders=leaders, leaders_horizon=leaders_horizon,
            index_label=noun.title())
        st.dataframe(
            growth_view.style_growth(frame),
            column_config=growth_view.growth_column_config(frame, leaders_horizon),
            width="stretch")
        market_line = growth_view.market_caption(bench_ret)
        if market_line:
            st.caption(market_line)


# Streamlit executes this file as __main__, so the guard runs the dashboard
# under `streamlit run` while keeping the module importable for tests.
if __name__ == "__main__":
    main()
