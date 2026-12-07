"""Central configuration. Everything tunable lives here."""
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LEGACY_OHLC_DIR = DATA_DIR / "ohlc"
OHLC_DIR = DATA_DIR / "ohlc_price_v2"
BHAV_DIR = DATA_DIR / "bhav"
CONSTITUENTS_DIR = DATA_DIR / "constituents"
CONSTITUENTS_HISTORY_DIR = CONSTITUENTS_DIR / "history"
INDEX_CLOSE_DIR = DATA_DIR / "index_close"

BENCHMARK_SYMBOL = "^CRSLDX"          # Nifty 500 on Yahoo


@dataclass(frozen=True)
class IndexSpec:
    """Everything needed to price an index and drill into its members."""

    symbol: str
    constituents_slug: str
    official_name: str
    display_name: str
    category: str
    constituents_url: str | None = None


# Registry is the source of truth. Universes below only select keys from it;
# an index may deliberately appear in more than one view without duplicating
# its provider identifiers. Symbols are stable internal identifiers — current
# prices come from NSE's official all-indices archive, not Yahoo.
INDEX_REGISTRY = {
    "AUTO": IndexSpec(
        "^CNXAUTO", "ind_niftyautolist", "Nifty Auto", "Auto", "sector"),
    "BANK": IndexSpec(
        "^NSEBANK", "ind_niftybanklist", "Nifty Bank", "Banks", "sector"),
    "FIN_SERVICE": IndexSpec(
        "NIFTY_FIN_SERVICE.NS", "ind_niftyfinancelist",
        "Nifty Financial Services", "Financial Services", "sector"),
    "FMCG": IndexSpec(
        "^CNXFMCG", "ind_niftyfmcglist", "Nifty FMCG", "FMCG", "sector"),
    "IT": IndexSpec(
        "^CNXIT", "ind_niftyitlist", "Nifty IT", "IT", "sector"),
    "MEDIA": IndexSpec(
        "^CNXMEDIA", "ind_niftymedialist", "Nifty Media", "Media", "sector"),
    "METAL": IndexSpec(
        "^CNXMETAL", "ind_niftymetallist", "Nifty Metal", "Metals", "sector"),
    "PHARMA": IndexSpec(
        "^CNXPHARMA", "ind_niftypharmalist", "Nifty Pharma", "Pharma", "sector"),
    "HEALTHCARE": IndexSpec(
        "NIFTY_HEALTHCARE.NS", "ind_niftyhealthcarelist",
        "Nifty Healthcare Index", "Healthcare", "sector"),
    "PSU_BANK": IndexSpec(
        "^CNXPSUBANK", "ind_niftypsubanklist",
        "Nifty PSU Bank", "PSU Banks", "sector"),
    "PVT_BANK": IndexSpec(
        "NIFTY_PVT_BANK.NS", "ind_nifty_privatebanklist",
        "Nifty Private Bank", "Private Banks", "sector"),
    "REALTY": IndexSpec(
        "^CNXREALTY", "ind_niftyrealtylist", "Nifty Realty", "Realty", "sector"),
    "ENERGY": IndexSpec(
        "^CNXENERGY", "ind_niftyenergylist", "Nifty Energy", "Energy", "sector"),
    "OIL_GAS": IndexSpec(
        "NIFTY_OIL_AND_GAS.NS", "ind_niftyoilgaslist",
        "Nifty Oil & Gas", "Oil & Gas", "sector"),
    "INFRA": IndexSpec(
        "^CNXINFRA", "ind_niftyinfralist",
        "Nifty Infrastructure", "Infrastructure", "theme"),
    "CONSUMER_DUR": IndexSpec(
        "NIFTY_CONSR_DURBL.NS", "ind_niftyconsumerdurableslist",
        "Nifty Consumer Durables", "Consumer Durables", "sector"),
    "DEFENCE": IndexSpec(
        "NIFTY_IND_DEFENCE.NS", "ind_niftyindiadefence_list",
        "Nifty India Defence", "India Defence", "theme",
        "https://www.niftyindices.com/IndexConstituent/"
        "ind_niftyindiadefence_list.csv"),
}

DEFAULT_UNIVERSE = "core"
UNIVERSE_LABELS = {"core": "Core sectors", "themes": "Themes"}
UNIVERSE_NOUNS = {"core": "sector", "themes": "theme"}
UNIVERSE_KEYS = {
    # Preserve the validated original cohort exactly. Energy and Infrastructure
    # are also useful in the themes lens, so they intentionally appear there.
    "core": tuple(key for key in INDEX_REGISTRY if key != "DEFENCE"),
    "themes": ("DEFENCE", "ENERGY", "INFRA"),
}


def universe_indices(
    universe_key: str = DEFAULT_UNIVERSE,
) -> dict[str, tuple[str, str]]:
    """Legacy tuple shape at the boundary; registry remains authoritative."""
    try:
        keys = UNIVERSE_KEYS[universe_key]
    except KeyError as exc:
        raise ValueError(f"unknown universe {universe_key!r}") from exc
    return {key: (INDEX_REGISTRY[key].symbol,
                  INDEX_REGISTRY[key].constituents_slug) for key in keys}


# Compatibility aliases for validation scripts and external callers. Runtime
# paths should select a universe explicitly rather than assuming ``SECTORS``.
SECTORS = universe_indices("core")
THEMES = universe_indices("themes")
INDICES = {key: (spec.symbol, spec.constituents_slug)
           for key, spec in INDEX_REGISTRY.items()}

# Official names in NSE's daily ``ind_close_all_DDMMYYYY.csv`` archive.
INDEX_NAMES_BY_SYMBOL = {BENCHMARK_SYMBOL: "Nifty 500"}
INDEX_NAMES_BY_SYMBOL.update({spec.symbol: spec.official_name
                              for spec in INDEX_REGISTRY.values()})

RRG_WINDOWS = {"short": 10, "medium": 21, "long": 63}   # trading days
RANK_WINDOW = "medium"                                   # window used for ranking/quadrant
RRG_NEUTRAL_BAND = 0.10      # +/- points around either 100 axis is Neutral

# 10y spans several regimes, so walk-forward validation isn't fitted to one.
# All Core index symbols carry full daily history back to 2016 (checked
# 2026-08-11).
HISTORY_PERIOD = "10y"       # yfinance period for a full fetch
YAHOO_FETCH_RETRIES = 2
YAHOO_RETRY_SLEEP = 0.5
CMF_PERIOD = 20
DELIVERY_SHORT = 5           # sessions in the short delivery average
DELIVERY_LONG = 20           # sessions in the long delivery average
DELIVERY_LOOKBACK_DAYS = 90  # enough for 21-day stock RS ratio + momentum
EQUITY_LOOKBACK_BDAYS = 90
DELIVERY_RETRY_BDAYS = 5     # retry recent 404/stale payloads on refresh
MISSING_MARKER_TTL_HOURS = 24
MAX_DELIVERY_LAG_BDAYS = 2
LIQUIDITY_MIN_ADTV_INR = 5e7 # ₹5 crore average daily traded value
ADTV_WINDOW = 20

# The current RRG needs 157 observations for the 63-day ratio + momentum.
# One NSE daily archive contains every index, so one shared backfill covers all
# configured universes.
INDEX_LOOKBACK_BDAYS = 300   # 12M growth needs 253 bars; 300 leaves headroom
MAX_PRICE_LAG_BDAYS = 0
# NSE publishes the daily index and bhavcopy archives after the close, not at
# it. Before this hour the freshest close that can exist is the *previous*
# session, so "today" is the wrong yardstick for whether data is behind.
MARKET_TZ = "Asia/Kolkata"
EOD_PUBLISH_HOUR_IST = 19
VALIDATION_COST_BPS = 10.0

WEIGHTS = {"rs": 0.40, "momentum": 0.30, "moneyflow": 0.30}

NSE_INDEX_URL = "https://nsearchives.nseindia.com/content/indices/{slug}.csv"
NSE_BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
NSE_INDEX_CLOSE_URL = "https://nsearchives.nseindia.com/content/indices/ind_close_all_{ddmmyyyy}.csv"
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}
REQUEST_TIMEOUT = 30
NSE_FETCH_RETRIES = 3
NSE_RETRY_SLEEP = 0.5
FETCH_SLEEP = 0.35           # polite delay between NSE downloads, seconds
INDEX_FETCH_SLEEP = 0.05     # one small public archive file per session
CONSTITUENTS_MAX_AGE_DAYS = 7

# --- Hardening (external review, 2026-08-15) ---
# Percentile ranks over a tiny cohort are degenerate: a lone survivor that is
# worst on every axis still scores 1.000. Refuse to rank below this.
MIN_COHORT = 5
# Fraction of a sector's constituent list that must be priced before ranking.
MIN_PRICED_COVERAGE = 0.6
# A "20-session" delivery average must not silently span a much longer stretch.
DELIVERY_MAX_GAP_BDAYS = 3
# Minimum plausible row count for a real EQ bhavcopy payload.
MIN_BHAV_ROWS = 500
# Rate-limit backoff.
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_BASE_SLEEP = 1.5
RATE_LIMIT_MAX_SLEEP = 30.0
# Published-bundle contract version.
BUNDLE_SCHEMA = 1

# --- Leaders column on the growth strip ---
# Which stocks carried a sector's excess return. One horizon only, and it must
# be the one the table sorts on: a row that reads "+13.7% over 3 months" next
# to names picked over a different stretch invites the reader to connect two
# numbers that were never measured together.
LEADERS_HORIZON = "3M"
LEADERS_TOP = 3

# Index keys are storage identifiers, not labels. Nobody reads "CONSUMER_DUR".
SECTOR_DISPLAY_NAMES = {key: spec.display_name
                        for key, spec in INDEX_REGISTRY.items()}
