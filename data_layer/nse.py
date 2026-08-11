"""NSE archives: index constituents and delivery-percentage bhavcopy."""
from __future__ import annotations

import io
import time

import pandas as pd

from config.defaults import (BHAV_DIR, CONSTITUENTS_DIR,
                             CONSTITUENTS_MAX_AGE_DAYS,
                             DELIVERY_LOOKBACK_DAYS, FETCH_SLEEP,
                             HTTP_HEADERS, NSE_BHAV_URL, NSE_INDEX_URL,
                             REQUEST_TIMEOUT, SECTORS)


class NotFound(Exception):
    """NSE returned 404 (usually a market holiday)."""


def http_get(url: str) -> bytes:
    import requests

    resp = requests.get(url, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT)
    if resp.status_code == 404:
        raise NotFound(url)
    resp.raise_for_status()
    return resp.content


def sector_constituents(sector: str, *, refresh: bool = False,
                        getter=http_get) -> list[str]:
    slug = SECTORS[sector][1]
    path = CONSTITUENTS_DIR / f"{slug}.csv"
    stale = (not path.exists()
             or time.time() - path.stat().st_mtime > CONSTITUENTS_MAX_AGE_DAYS * 86400)
    if refresh or stale:
        content = getter(NSE_INDEX_URL.format(slug=slug))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        time.sleep(FETCH_SLEEP)
    df = pd.read_csv(path)
    return df["Symbol"].astype(str).str.strip().tolist()


def yahoo_symbol(nse_symbol: str) -> str:
    return f"{nse_symbol}.NS"


def _parse_bhav(content: bytes) -> tuple[pd.Timestamp, pd.Series]:
    """Return (session date from the payload, delivery % by symbol).

    The date comes from DATE1 rather than the filename: NSE occasionally
    serves a previous session's file at a given date's URL.
    """
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True)
    df.columns = [c.strip() for c in df.columns]
    date = pd.to_datetime(df["DATE1"].astype(str).str.strip().iloc[0],
                          format="%d-%b-%Y")
    df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
    sym = df["SYMBOL"].astype(str).str.strip()
    deliv = pd.to_numeric(df["DELIV_PER"], errors="coerce")
    return date, pd.Series(deliv.values, index=sym.values)


def delivery_panel(*, days: int | None = None, refresh_today: bool = False,
                   getter=http_get, today=None) -> pd.DataFrame:
    days = days or DELIVERY_LOOKBACK_DAYS
    end = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    dates = pd.bdate_range(end=end.normalize(), periods=days)
    BHAV_DIR.mkdir(parents=True, exist_ok=True)
    rows = {}
    for date in dates:
        name = f"sec_bhavdata_full_{date.strftime('%d%m%Y')}.csv"
        path = BHAV_DIR / name
        marker = BHAV_DIR / f"{name}.missing"
        if marker.exists() and not (refresh_today and date == dates[-1]):
            continue
        if not path.exists() or (refresh_today and date == dates[-1]):
            try:
                content = getter(NSE_BHAV_URL.format(ddmmyyyy=date.strftime("%d%m%Y")))
                path.write_bytes(content)
            except NotFound:
                marker.touch()
                continue
            finally:
                time.sleep(FETCH_SLEEP)
        session, deliv = _parse_bhav(path.read_bytes())
        rows[session] = deliv          # keyed by the real session, so a
                                       # re-served stale file collapses
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).T.sort_index()
