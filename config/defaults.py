"""Central configuration. Everything tunable lives here."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OHLC_DIR = DATA_DIR / "ohlc"
BHAV_DIR = DATA_DIR / "bhav"
CONSTITUENTS_DIR = DATA_DIR / "constituents"

BENCHMARK_SYMBOL = "^CRSLDX"          # Nifty 500 on Yahoo

# sector key -> (yahoo_symbol, nse_constituents_slug)
# Verified live 2026-08-11 via scripts/smoke_live.py. HEALTHCARE, OIL_GAS and
# CONSUMER_DUR resolve on Yahoo but are quote-only (one row of history, no
# daily series at any period/start), so sector_scan drops them with a warning
# until a Kite/NSE historical source lands. Their constituent lists are fine —
# `drill` on them still fails the history guard, by design.
SECTORS = {
    "AUTO":         ("^CNXAUTO", "ind_niftyautolist"),
    "BANK":         ("^NSEBANK", "ind_niftybanklist"),
    "FIN_SERVICE":  ("NIFTY_FIN_SERVICE.NS", "ind_niftyfinancelist"),
    "FMCG":         ("^CNXFMCG", "ind_niftyfmcglist"),
    "IT":           ("^CNXIT", "ind_niftyitlist"),
    "MEDIA":        ("^CNXMEDIA", "ind_niftymedialist"),
    "METAL":        ("^CNXMETAL", "ind_niftymetallist"),
    "PHARMA":       ("^CNXPHARMA", "ind_niftypharmalist"),
    "HEALTHCARE":   ("NIFTY_HEALTHCARE.NS", "ind_niftyhealthcarelist"),
    "PSU_BANK":     ("^CNXPSUBANK", "ind_niftypsubanklist"),
    "PVT_BANK":     ("NIFTY_PVT_BANK.NS", "ind_nifty_privatebanklist"),
    "REALTY":       ("^CNXREALTY", "ind_niftyrealtylist"),
    "ENERGY":       ("^CNXENERGY", "ind_niftyenergylist"),
    "OIL_GAS":      ("NIFTY_OIL_AND_GAS.NS", "ind_niftyoilgaslist"),
    "INFRA":        ("^CNXINFRA", "ind_niftyinfralist"),
    "CONSUMER_DUR": ("NIFTY_CONSR_DURBL.NS", "ind_niftyconsumerdurableslist"),
}

RRG_WINDOWS = {"short": 10, "medium": 21, "long": 63}   # trading days
RANK_WINDOW = "medium"                                   # window used for ranking/quadrant

# 10y spans several regimes, so walk-forward validation isn't fitted to one.
# All index symbols carry full daily history back to 2016 (checked 2026-08-11).
HISTORY_PERIOD = "10y"       # yfinance period for a full fetch
CMF_PERIOD = 20
DELIVERY_SHORT = 5           # sessions in the short delivery average
DELIVERY_LONG = 20           # sessions in the long delivery average
DELIVERY_LOOKBACK_DAYS = 45  # business days of bhavcopy files to keep
LIQUIDITY_MIN_ADTV_INR = 5e7 # ₹5 crore average daily traded value
ADTV_WINDOW = 20

WEIGHTS = {"rs": 0.40, "momentum": 0.30, "moneyflow": 0.30}

NSE_INDEX_URL = "https://nsearchives.nseindia.com/content/indices/{slug}.csv"
NSE_BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}
REQUEST_TIMEOUT = 30
FETCH_SLEEP = 0.35           # polite delay between NSE downloads, seconds
CONSTITUENTS_MAX_AGE_DAYS = 7
