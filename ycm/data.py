"""Download and cache US Treasury yield and recession data from FRED.

Every series is a free public CSV from the St. Louis Fed. If a free FRED API
key is set (env FRED_API_KEY or ~/.config/ycm/fred_key), the official API is
used instead, which keeps working when the public CSV endpoint blocks scripts.
Downloads are cached in ``data/`` so the tool still works offline and does not
hit FRED more than it needs to.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

log = logging.getLogger(__name__)

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
FRED_API = (
    "https://api.stlouisfed.org/fred/series/observations"
    "?series_id={}&api_key={}&file_type=json"
)
KEY_FILE = Path.home() / ".config" / "ycm" / "fred_key"
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
STALE_AFTER_BUSINESS_DAYS = 4

# Daily constant-maturity Treasury yields (%), label -> (FRED id, maturity in years)
TENORS: dict[str, tuple[str, float]] = {
    "1m": ("DGS1MO", 1 / 12),
    "3m": ("DGS3MO", 0.25),
    "6m": ("DGS6MO", 0.5),
    "1y": ("DGS1", 1),
    "2y": ("DGS2", 2),
    "3y": ("DGS3", 3),
    "5y": ("DGS5", 5),
    "7y": ("DGS7", 7),
    "10y": ("DGS10", 10),
    "20y": ("DGS20", 20),
    "30y": ("DGS30", 30),
}

# Monthly series for the long-history recession model
MONTHLY = {
    "gs10": "GS10",    # 10-year Treasury, monthly average, since 1953
    "tb3ms": "TB3MS",  # 3-month T-bill, secondary market, discount basis, since 1934
    "usrec": "USREC",  # NBER recession indicator (1 = in recession)
}

# The two spreads the monitor tracks, as (long leg, short leg)
SPREADS = {
    "2s10s": ("10y", "2y"),
    "3m10y": ("10y", "3m"),
}


def business_days_since(observation_date: date, today: date | None = None) -> int:
    """Count US business days after an observation through today."""
    today = today or date.today()
    if observation_date >= today:
        return 0
    business_day = pd.offsets.CustomBusinessDay(calendar=USFederalHolidayCalendar())
    return len(pd.date_range(observation_date + timedelta(days=1), today, freq=business_day))


def is_stale(observation_date: date, today: date | None = None) -> bool:
    return business_days_since(observation_date, today) > STALE_AFTER_BUSINESS_DAYS


def api_key() -> str | None:
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text().strip()
    return key or None


def _api_to_csv(series_id: str, raw: bytes) -> bytes:
    """Turn a FRED API JSON response into the same CSV the cache stores."""
    obs = json.loads(raw)["observations"]
    lines = [f"observation_date,{series_id}"]
    lines += [f"{o['date']},{o['value']}" for o in obs]
    return ("\n".join(lines) + "\n").encode()


def _download(series_id: str, timeout: float = 60, attempts: int = 4) -> bytes:
    key = api_key()
    url = FRED_API.format(series_id, key) if key else FRED_CSV.format(series_id)
    # Python's default User-Agent: FRED's CDN stalls some custom agent strings.
    req = urllib.request.Request(url)
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            break
        except OSError as exc:  # timeouts and connection errors
            if attempt == attempts:
                raise
            wait = 2 ** attempt
            log.info("FRED %s attempt %d failed (%s); retrying in %ds", series_id, attempt, exc, wait)
            time.sleep(wait)
    if key:
        raw = _api_to_csv(series_id, raw)
    head = raw[:200].decode("utf-8", "replace").lower()
    if series_id.lower() not in head:
        # FRED sometimes answers with an HTML error page; never cache that.
        raise ValueError(f"FRED returned something that is not a CSV for {series_id}")
    return raw


def _read(path: Path, series_id: str) -> pd.Series:
    df = pd.read_csv(path, index_col=0, parse_dates=True, na_values=".")
    s = pd.to_numeric(df.iloc[:, 0], errors="coerce").dropna()
    s.name = series_id
    s.index.name = "date"
    return s.sort_index()


def fetch(series_id: str, max_age_hours: float = 12, offline: bool = False) -> pd.Series:
    """Return one FRED series, using the cache when it is fresh enough.

    If the download fails but a cached copy exists, the cached copy is used and
    a warning is logged, so a flaky connection never breaks the daily run.
    """
    path = DATA_DIR / f"{series_id}.csv"
    if path.exists():
        age_h = (time.time() - path.stat().st_mtime) / 3600
        if offline or age_h < max_age_hours:
            return _read(path, series_id)
    elif offline:
        raise FileNotFoundError(f"No cached data for {series_id}; run without --offline first")

    try:
        raw = _download(series_id)
    except Exception as exc:  # network error, timeout, bad response
        if path.exists():
            log.warning("Download of %s failed (%s); using cached copy", series_id, exc)
            return _read(path, series_id)
        raise
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)
    return _read(path, series_id)


def fetch_many(ids: list[str], **kw) -> dict[str, pd.Series]:
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = pool.map(lambda i: fetch(i, **kw), ids)
        return dict(zip(ids, results))


def daily_curve(**kw) -> pd.DataFrame:
    """Daily yields (%) with one column per tenor label, e.g. '2y', '10y'."""
    ids = [sid for sid, _ in TENORS.values()]
    got = fetch_many(ids, **kw)
    df = pd.DataFrame({label: got[sid] for label, (sid, _) in TENORS.items()})
    return df.sort_index()


def spreads(curve: pd.DataFrame) -> pd.DataFrame:
    """Daily spreads in basis points, including the near-term forward spread."""
    out = {name: (curve[long] - curve[short]) * 100 for name, (long, short) in SPREADS.items()}
    y18 = interpolate_cmt(curve["1y"], curve["2y"], 1.5)
    y21 = interpolate_cmt(curve["1y"], curve["2y"], 1.75)
    forward = (y21 * 1.75 - y18 * 1.5) / 0.25
    out["ntfs"] = (forward - curve["3m"]) * 100
    return pd.DataFrame(out)


def interpolate_cmt(y1, y2, maturity: float):
    """Linearly interpolate 1- and 2-year CMT yields at a maturity in years."""
    return y1 + (y2 - y1) * (maturity - 1)


def monthly(**kw) -> pd.DataFrame:
    """Monthly 10y yield, 3m bill, and NBER recession flag, aligned by month."""
    got = fetch_many(list(MONTHLY.values()), **kw)
    df = pd.DataFrame({name: got[sid] for name, sid in MONTHLY.items()})
    df.index = df.index.to_period("M").to_timestamp()
    return df.sort_index()
