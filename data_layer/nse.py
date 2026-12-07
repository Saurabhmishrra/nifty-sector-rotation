"""NSE archives: index constituents and delivery-percentage bhavcopy."""
from __future__ import annotations

import io
import time
from pathlib import Path

import numpy as np
import pandas as pd

from data_layer import atomic
from config.defaults import (BHAV_DIR, CONSTITUENTS_DIR,
                             CONSTITUENTS_HISTORY_DIR,
                             CONSTITUENTS_MAX_AGE_DAYS,
                             DELIVERY_LOOKBACK_DAYS, DELIVERY_RETRY_BDAYS,
                             EQUITY_LOOKBACK_BDAYS, FETCH_SLEEP, HTTP_HEADERS, INDEX_CLOSE_DIR,
                             INDEX_FETCH_SLEEP, INDEX_LOOKBACK_BDAYS,
                             INDEX_NAMES_BY_SYMBOL, INDEX_REGISTRY,
                             MIN_BHAV_ROWS,
                             MISSING_MARKER_TTL_HOURS, RATE_LIMIT_BASE_SLEEP,
                             RATE_LIMIT_MAX_SLEEP, RATE_LIMIT_RETRIES,
                             NSE_BHAV_URL, NSE_FETCH_RETRIES,
                             NSE_INDEX_CLOSE_URL, NSE_INDEX_URL,
                             NSE_RETRY_SLEEP, REQUEST_TIMEOUT, INDICES)


class NotFound(Exception):
    """NSE returned 404 (usually a market holiday)."""


class RateLimited(Exception):
    """NSE blocked or throttled us (403/429/timeout).

    Distinct from NotFound: absence is a fact about the market, a block is a
    fact about us. Recording a block as a holiday would stop the day ever
    being retried.
    """


class NoConstituentSnapshot(Exception):
    """No point-in-time constituent snapshot exists on or before a date."""


def _backoff(attempt: int, retry_after: str | None, url: str) -> float:
    """Honour Retry-After, otherwise exponential with jitter.

    Jitter matters because every sector refresh hits the same host in a burst;
    without it, retries re-synchronise and hammer NSE in lockstep.
    """
    if retry_after:
        try:
            return min(float(retry_after), RATE_LIMIT_MAX_SLEEP)
        except ValueError:
            pass
    base = min(RATE_LIMIT_BASE_SLEEP * (2 ** attempt), RATE_LIMIT_MAX_SLEEP)
    # Deterministic per-URL jitter: no RNG state, but bursts still spread out.
    jitter = (hash(url) % 1000) / 1000.0 * base * 0.25
    return base + jitter


def http_get(url: str) -> bytes:
    import requests

    last_error = None
    for attempt in range(max(NSE_FETCH_RETRIES, RATE_LIMIT_RETRIES)):
        try:
            resp = requests.get(url, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 404:
                raise NotFound(url)
            if resp.status_code in (403, 429) or resp.status_code >= 500:
                last_error = RateLimited(f"{resp.status_code} for {url}")
                if attempt + 1 < RATE_LIMIT_RETRIES:
                    time.sleep(_backoff(attempt,
                                        resp.headers.get("Retry-After"), url))
                    continue
                raise last_error
            resp.raise_for_status()
            return resp.content
        except (NotFound, RateLimited):
            raise
        except requests.Timeout as exc:
            last_error = RateLimited(f"timeout for {url}: {exc}")
            if attempt + 1 < RATE_LIMIT_RETRIES:
                time.sleep(_backoff(attempt, None, url))
                continue
            raise last_error
        except requests.RequestException as exc:
            last_error = exc
            if attempt + 1 < NSE_FETCH_RETRIES:
                time.sleep(NSE_RETRY_SLEEP * (attempt + 1))
    raise last_error


def _atomic_write(path: Path, content: bytes) -> None:
    # Unique temp name in the destination directory: a fixed ".tmp" per target
    # let two concurrent writers clobber each other's partial file.
    atomic.write_bytes(path, content)


def _constituents_from_bytes(content: bytes) -> list[str]:
    df = pd.read_csv(io.BytesIO(content))
    if "Symbol" not in df.columns:
        raise ValueError("constituent CSV has no Symbol column")
    raw = df["Symbol"]
    if raw.isna().any():
        raise ValueError("constituent CSV has a blank Symbol")
    symbols = raw.astype(str).str.strip()
    invalid = ~symbols.str.fullmatch(r"[A-Za-z0-9&_.-]+")
    if invalid.any() or symbols.empty:
        bad = symbols[invalid].tolist()[:5]
        raise ValueError(f"constituent CSV has invalid Symbol value(s): {bad}")
    if symbols.duplicated().any():
        dupes = symbols[symbols.duplicated()].tolist()[:5]
        raise ValueError(f"constituent CSV has duplicate Symbol value(s): {dupes}")
    return symbols.tolist()


def _snapshot_path(slug: str, date: pd.Timestamp) -> Path:
    return CONSTITUENTS_HISTORY_DIR / slug / f"{date:%Y-%m-%d}.csv"


def sector_constituents(sector: str, *, refresh: bool = False,
                        getter=http_get, today=None) -> list[str]:
    slug = INDICES[sector][1]
    path = CONSTITUENTS_DIR / f"{slug}.csv"
    stale = (not path.exists()
             or time.time() - path.stat().st_mtime > CONSTITUENTS_MAX_AGE_DAYS * 86400)
    if refresh or stale:
        urls = [NSE_INDEX_URL.format(slug=slug)]
        official_url = INDEX_REGISTRY[sector].constituents_url
        if official_url and official_url not in urls:
            urls.append(official_url)
        errors = []
        for url in urls:
            try:
                candidate = getter(url)
                _constituents_from_bytes(candidate)
            except Exception as exc:  # one official host may block this IP
                errors.append(f"{url}: {exc}")
                continue
            content = candidate
            break
        else:
            raise RuntimeError(
                f"failed to fetch valid {sector} constituents from every "
                f"official endpoint: {'; '.join(errors)}")
        _atomic_write(path, content)
        time.sleep(FETCH_SLEEP)
    else:
        content = path.read_bytes()
    capture_date = (pd.Timestamp(today) if today is not None
                    else pd.Timestamp.today()).normalize()
    snap = _snapshot_path(slug, capture_date)
    if not snap.exists():
        _atomic_write(snap, content)
    return _constituents_from_bytes(content)


def sector_constituents_asof(sector: str, as_of) -> list[str]:
    """Return the newest immutable membership snapshot available by ``as_of``.

    This deliberately refuses to substitute today's membership for historical
    dates; doing so would introduce constituent look-ahead/survivorship bias.
    """
    slug = INDICES[sector][1]
    cutoff = pd.Timestamp(as_of).normalize()
    folder = CONSTITUENTS_HISTORY_DIR / slug
    candidates = []
    if folder.exists():
        for path in folder.glob("*.csv"):
            try:
                date = pd.Timestamp(path.stem)
            except ValueError:
                continue
            if date <= cutoff:
                candidates.append((date, path))
    if not candidates:
        raise NoConstituentSnapshot(f"{sector}: no constituent snapshot on or before {cutoff.date()}")
    _, path = max(candidates, key=lambda item: item[0])
    return _constituents_from_bytes(path.read_bytes())


def constituent_snapshot_dates(sector: str) -> list[pd.Timestamp]:
    slug = INDICES[sector][1]
    folder = CONSTITUENTS_HISTORY_DIR / slug
    dates = []
    if folder.exists():
        for path in folder.glob("*.csv"):
            try:
                dates.append(pd.Timestamp(path.stem))
            except ValueError:
                continue
    return sorted(dates)


def yahoo_symbol(nse_symbol: str) -> str:
    return f"{nse_symbol}.NS"


def _parse_bhav_frame(content: bytes) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Return the real session and EQ OHLCV/delivery rows from a bhavcopy.

    The date comes from DATE1 rather than the filename: NSE occasionally
    serves a previous session's file at a given date's URL.
    """
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True)
    df.columns = [c.strip() for c in df.columns]

    required = {"SYMBOL", "SERIES", "DATE1", "PREV_CLOSE", "OPEN_PRICE",
                "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "TTL_TRD_QNTY",
                "DELIV_PER"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"bhavcopy missing column(s): {sorted(missing)}")

    # One file must describe exactly one session. More than one date means the
    # payload is not what it claims, and silently taking the first row's date
    # would cache a mixture under a single day.
    sessions = pd.to_datetime(df["DATE1"].astype(str).str.strip(),
                              format="%d-%b-%Y").unique()
    if len(sessions) != 1:
        raise ValueError(f"bhavcopy spans {len(sessions)} session dates")
    date = pd.Timestamp(sessions[0])

    df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
    df.index = df["SYMBOL"].astype(str).str.strip()
    if df.index.duplicated().any():
        dupes = sorted(set(df.index[df.index.duplicated()]))[:5]
        raise ValueError(f"bhavcopy has duplicate EQ symbols: {dupes}")

    deliv = pd.to_numeric(df["DELIV_PER"], errors="coerce")
    if ((deliv < 0) | (deliv > 100)).any():
        raise ValueError("bhavcopy DELIV_PER outside [0, 100]")

    numeric_columns = ["PREV_CLOSE", "OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE",
                       "CLOSE_PRICE", "TTL_TRD_QNTY"]
    numeric = df[numeric_columns].apply(pd.to_numeric, errors="coerce")
    if numeric.isna().any().any() or not np.isfinite(numeric.to_numpy()).all():
        raise ValueError("bhavcopy has missing or non-numeric OHLCV values")
    prices = numeric[["OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE"]]
    if (prices <= 0).any().any() or (numeric["PREV_CLOSE"] <= 0).any():
        raise ValueError("bhavcopy has non-positive prices")
    if (numeric["TTL_TRD_QNTY"] < 0).any():
        raise ValueError("bhavcopy has negative volume")
    bad = ~(
        (prices["LOW_PRICE"] <= prices["OPEN_PRICE"])
        & (prices["OPEN_PRICE"] <= prices["HIGH_PRICE"])
        & (prices["LOW_PRICE"] <= prices["CLOSE_PRICE"])
        & (prices["CLOSE_PRICE"] <= prices["HIGH_PRICE"]))
    if bad.any():
        raise ValueError(
            f"bhavcopy has impossible OHLC for {sorted(df.index[bad])[:5]}")
    out = numeric.rename(columns={
        "PREV_CLOSE": "prev_close", "OPEN_PRICE": "open",
        "HIGH_PRICE": "high", "LOW_PRICE": "low", "CLOSE_PRICE": "close",
        "TTL_TRD_QNTY": "volume",
    })
    out["delivery_pct"] = deliv
    return date, out[["prev_close", "open", "high", "low", "close", "volume",
                      "delivery_pct"]]


def _parse_bhav(content: bytes) -> tuple[pd.Timestamp, pd.Series]:
    date, frame = _parse_bhav_frame(content)
    return date, frame["delivery_pct"]


def _quarantine(path: Path, marker: Path) -> None:
    """Move a poisoned cache file aside and leave a retry marker.

    Deleting would hide the evidence; leaving it in place made the day
    unfetchable forever. Quarantine keeps the file for inspection and lets the
    next refresh repair the session.
    """
    bad_dir = path.parent / "quarantine"
    bad_dir.mkdir(parents=True, exist_ok=True)
    try:
        path.replace(bad_dir / path.name)
    except OSError:
        path.unlink(missing_ok=True)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def _marker_expired(marker: Path) -> bool:
    age = time.time() - marker.stat().st_mtime
    return age >= MISSING_MARKER_TTL_HOURS * 3600


def _retry_recent(date: pd.Timestamp, dates: pd.DatetimeIndex,
                  refresh: bool) -> bool:
    return refresh and date in dates[-DELIVERY_RETRY_BDAYS:]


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
        retry_recent = _retry_recent(date, dates, refresh_today)
        marker_expired = marker.exists() and _marker_expired(marker)
        if (marker.exists() and not path.exists()
                and not retry_recent and not marker_expired):
            continue
        session, deliv = None, None
        if path.exists():
            try:
                session, deliv = _parse_bhav(path.read_bytes())
            except ValueError as exc:
                # A cached file that no longer validates is poison, not data.
                print(f"warning: quarantining invalid {name}: {exc}")
                _quarantine(path, marker)
                session, deliv = None, None
            else:
                if session != date:
                    # Previously this fell through to `continue` with no
                    # marker, so the day was skipped on every future run and
                    # rolling windows silently compressed across the hole.
                    print(f"warning: quarantining {name}: contains "
                          f"{session.date()}")
                    _quarantine(path, marker)
                    session, deliv = None, None
                elif marker.exists():
                    marker.unlink(missing_ok=True)
        need_fetch = session is None or (refresh_today and date == dates[-1])
        if need_fetch:
            try:
                content = getter(NSE_BHAV_URL.format(ddmmyyyy=date.strftime("%d%m%Y")))
                fetched_session, fetched_deliv = _parse_bhav(content)
                if fetched_session != date:
                    if session is None:
                        marker.parent.mkdir(parents=True, exist_ok=True)
                        marker.touch()
                elif len(fetched_deliv) < MIN_BHAV_ROWS:
                    print(f"warning: {name} has only {len(fetched_deliv)} EQ rows, "
                          f"refusing to cache a truncated payload")
                    if session is None:
                        marker.parent.mkdir(parents=True, exist_ok=True)
                        marker.touch()
                else:
                    _atomic_write(path, content)
                    marker.unlink(missing_ok=True)
                    session, deliv = fetched_session, fetched_deliv
            except RateLimited:
                # Temporary: no marker, so the day is retried next run.
                if session is None:
                    raise
            except NotFound:
                if session is None:
                    marker.parent.mkdir(parents=True, exist_ok=True)
                    marker.touch()
            except ValueError as exc:
                print(f"warning: rejecting invalid payload for {date.date()}: {exc}")
                if session is None:
                    marker.parent.mkdir(parents=True, exist_ok=True)
                    marker.touch()
            finally:
                time.sleep(FETCH_SLEEP)
        if session is None:
            continue
        rows[session] = deliv
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).T.sort_index()


def _split_adjust_from_prev_close(frame: pd.DataFrame) -> pd.DataFrame:
    """Link obvious split/bonus discontinuities using NSE's adjusted prev close."""
    out = frame.sort_index().copy()
    out["raw_close"] = out["close"]
    link = out["raw_close"].shift(1) / out["prev_close"]
    events = link.where((link >= 1.5) | (link <= (2.0 / 3.0)), 1.0).fillna(1.0)
    factor = events.shift(-1, fill_value=1.0).iloc[::-1].cumprod().iloc[::-1]
    for column in ("open", "high", "low", "close"):
        out[column] = out[column] / factor
    return out


def equity_ohlc_panel(symbols: list[str], *, days: int | None = None,
                      refresh_today: bool = False, getter=http_get,
                      today=None) -> dict[str, pd.DataFrame]:
    """Load constituent OHLCV from the official all-security bhavcopy cache."""
    days = days or EQUITY_LOOKBACK_BDAYS
    end = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    # Reuse the delivery downloader/validation path; the underlying CSV carries
    # OHLCV and delivery for every EQ security.
    delivery_panel(days=days, refresh_today=refresh_today,
                   getter=getter, today=end)
    requested = list(pd.bdate_range(end=end.normalize(), periods=days))
    cached = []
    for path in BHAV_DIR.glob("sec_bhavdata_full_????????.csv"):
        stamp = path.stem.rsplit("_", 1)[-1]
        try:
            date = pd.to_datetime(stamp, format="%d%m%Y")
        except ValueError:
            continue
        if date <= end.normalize():
            cached.append(date)
    dates = sorted(set(requested + cached))
    rows: dict[str, dict[pd.Timestamp, pd.Series]] = {s: {} for s in symbols}
    for date in dates:
        path = BHAV_DIR / f"sec_bhavdata_full_{date:%d%m%Y}.csv"
        if not path.exists():
            continue
        marker = BHAV_DIR / f"{path.name}.missing"
        try:
            session, frame = _parse_bhav_frame(path.read_bytes())
        except ValueError as exc:
            print(f"warning: quarantining invalid {path.name}: {exc}")
            _quarantine(path, marker)
            continue
        if session != date:
            print(f"warning: quarantining {path.name}: contains {session.date()}")
            _quarantine(path, marker)
            continue
        for symbol in symbols:
            if symbol in frame.index:
                rows[symbol][session] = frame.loc[symbol]
    frames = {}
    for symbol, values in rows.items():
        frame = pd.DataFrame.from_dict(values, orient="index").sort_index()
        frames[symbol] = (_split_adjust_from_prev_close(frame)
                          if not frame.empty else frame)
    return frames


def _parse_index_close(content: bytes) -> tuple[pd.Timestamp, pd.DataFrame]:
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True)
    df.columns = [c.strip() for c in df.columns]
    required = {"Index Name", "Index Date", "Open Index Value",
                "High Index Value", "Low Index Value", "Closing Index Value"}
    if not required <= set(df.columns):
        raise ValueError("index-close CSV is missing required columns")
    sessions = pd.to_datetime(df["Index Date"], dayfirst=True, errors="raise").dt.normalize()
    if sessions.nunique() != 1:
        raise ValueError("index-close CSV contains multiple session dates")
    session = sessions.iloc[0]
    names = df["Index Name"]
    if names.isna().any():
        raise ValueError("index-close CSV has a blank Index Name")
    names = names.astype(str).str.strip()
    if (names == "").any() or names.duplicated().any():
        raise ValueError("index-close CSV has blank or duplicate index names")
    out = df.set_index(names).rename(columns={
        "Open Index Value": "open", "High Index Value": "high",
        "Low Index Value": "low", "Closing Index Value": "close",
    })[["open", "high", "low", "close"]]
    # The all-index archive legitimately contains blank values for unrelated
    # indices.  Numeric validity is therefore enforced on the requested rows in
    # `_validate_index_rows`, not across the entire archive.
    return session, out.apply(pd.to_numeric, errors="coerce")


def _missing_index_names(frame: pd.DataFrame, symbols: list[str]) -> list[str]:
    return [INDEX_NAMES_BY_SYMBOL[s] for s in symbols
            if INDEX_NAMES_BY_SYMBOL[s] not in frame.index]


def _validate_index_rows(frame: pd.DataFrame, symbols: list[str]) -> None:
    missing = _missing_index_names(frame, symbols)
    if missing:
        raise ValueError(f"index-close CSV missing requested indices: {missing}")
    names = [INDEX_NAMES_BY_SYMBOL[s] for s in symbols]
    rows = frame.loc[names]
    if rows.isna().any().any() or not np.isfinite(rows.to_numpy()).all():
        raise ValueError("requested index rows have missing or non-numeric OHLC values")
    if (rows <= 0).any().any():
        raise ValueError("requested index rows have non-positive OHLC values")
    bad = ~(
        (rows["low"] <= rows["open"])
        & (rows["open"] <= rows["high"])
        & (rows["low"] <= rows["close"])
        & (rows["close"] <= rows["high"]))
    if bad.any():
        raise ValueError(f"requested index rows have impossible OHLC for "
                         f"{sorted(rows.index[bad])[:5]}")


def index_ohlc_panel(symbols: list[str], *, days: int | None = None,
                     refresh: bool = False, getter=http_get,
                     today=None) -> dict[str, pd.DataFrame]:
    """Load official price-index OHLC for several symbols in one archive pass."""
    unknown = [s for s in symbols if s not in INDEX_NAMES_BY_SYMBOL]
    if unknown:
        raise KeyError(f"no official NSE index name for: {unknown}")
    days = days or INDEX_LOOKBACK_BDAYS
    end = pd.Timestamp(today) if today is not None else pd.Timestamp.today()
    INDEX_CLOSE_DIR.mkdir(parents=True, exist_ok=True)
    requested = list(pd.bdate_range(end=end.normalize(), periods=days))
    # Keep using immutable older files accumulated by daily runs instead of
    # silently truncating validation history to the latest lookback window.
    cached = []
    for path in INDEX_CLOSE_DIR.glob("ind_close_all_????????.csv"):
        stamp = path.stem.rsplit("_", 1)[-1]
        try:
            date = pd.to_datetime(stamp, format="%d%m%Y")
        except ValueError:
            continue
        if date <= end.normalize():
            cached.append(date)
    dates = pd.DatetimeIndex(sorted(set(requested + cached)))
    rows: dict[str, dict[pd.Timestamp, pd.Series]] = {s: {} for s in symbols}
    for date in dates:
        name = f"ind_close_all_{date:%d%m%Y}.csv"
        path = INDEX_CLOSE_DIR / name
        marker = INDEX_CLOSE_DIR / f"{name}.missing"
        retry_recent = _retry_recent(date, dates, refresh)
        marker_expired = marker.exists() and _marker_expired(marker)
        if (marker.exists() and not path.exists()
                and not retry_recent and not marker_expired):
            continue
        session, frame = None, None
        if path.exists():
            try:
                session, frame = _parse_index_close(path.read_bytes())
                _validate_index_rows(frame, symbols)
            except ValueError as exc:
                print(f"warning: quarantining invalid {name}: {exc}")
                _quarantine(path, marker)
                session, frame = None, None
            else:
                if session != date:
                    print(f"warning: quarantining {name}: contains "
                          f"{session.date()}")
                    _quarantine(path, marker)
                    session, frame = None, None
                elif marker.exists():
                    marker.unlink(missing_ok=True)
        need_fetch = session is None or (refresh and date == dates[-1])
        if need_fetch:
            try:
                content = getter(NSE_INDEX_CLOSE_URL.format(ddmmyyyy=f"{date:%d%m%Y}"))
                fetched_session, fetched_frame = _parse_index_close(content)
                if fetched_session != date:
                    if session is None:
                        marker.touch()
                else:
                    _validate_index_rows(fetched_frame, symbols)
                    _atomic_write(path, content)
                    marker.unlink(missing_ok=True)
                    session, frame = fetched_session, fetched_frame
            except RateLimited:
                if session is None:
                    raise
            except NotFound:
                if session is None:
                    marker.touch()
            except ValueError as exc:
                print(f"warning: rejecting invalid {name}: {exc}")
                if session is None:
                    marker.touch()
            finally:
                time.sleep(INDEX_FETCH_SLEEP)
        if session is None:
            continue
        for symbol in symbols:
            index_name = INDEX_NAMES_BY_SYMBOL[symbol]
            if index_name in frame.index:
                rows[symbol][session] = frame.loc[index_name]
    return {symbol: pd.DataFrame.from_dict(values, orient="index").sort_index()
            for symbol, values in rows.items()}


def index_close_panel(symbols: list[str], **kwargs) -> pd.DataFrame:
    frames = index_ohlc_panel(symbols, **kwargs)
    return pd.DataFrame({symbol: frame["close"] for symbol, frame in frames.items()
                         if not frame.empty})
