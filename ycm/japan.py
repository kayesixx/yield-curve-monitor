"""Download and cache Japan's daily government bond yields from the MOF."""

from __future__ import annotations

import csv
import io
import logging
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path

import pandas as pd

from .data import DATA_DIR

JGB_URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/jgbcm.csv"
JGB_HISTORY_URL = "https://www.mof.go.jp/jgbs/reference/interest_rate/data/jgbcm_all.csv"
JGB_CACHE = DATA_DIR / "japan_jgb.csv"
log = logging.getLogger(__name__)


def _decode(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    return raw.decode("cp932")


def _tenor(header: str) -> str | None:
    normalized = header.strip().lower().replace(" ", "")
    match = re.fullmatch(r"(2|10|30)(?:y|yr|years?)?", normalized)
    if match:
        return f"{match.group(1)}y"
    match = re.fullmatch(r"(2|10|30)年", normalized)
    return f"{match.group(1)}y" if match else None


def _date(value: str) -> pd.Timestamp:
    value = value.strip()
    era = re.fullmatch(r"([RHS])(\d+)\.(\d+)\.(\d+)", value, re.IGNORECASE)
    if era:
        base_year = {"R": 2018, "H": 1988, "S": 1925}[era.group(1).upper()]
        value = f"{base_year + int(era.group(2))}-{int(era.group(3)):02}-{int(era.group(4)):02}"
    else:
        gregorian = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", value)
        if gregorian:
            value = f"{int(gregorian.group(1)):04}-{int(gregorian.group(2)):02}-{int(gregorian.group(3)):02}"
    return pd.Timestamp(datetime.fromisoformat(value.replace("/", "-")))


def parse_jgb_csv(raw: bytes | str) -> pd.DataFrame:
    """Parse MOF daily yields into a date-indexed 2y, 10y, and 30y frame."""
    text = _decode(raw) if isinstance(raw, bytes) else raw.lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(text)))
    header_index = None
    columns = {}
    for i, row in enumerate(rows):
        labels = {tenor: j for j, cell in enumerate(row) if (tenor := _tenor(cell))}
        date_column = next(
            (j for j, cell in enumerate(row) if cell.strip().lower() in {"date", "基準日"}), None
        )
        if date_column is not None and {"2y", "10y", "30y"} <= labels.keys():
            header_index, columns = i, {"date": date_column, **labels}
            break
    if header_index is None:
        raise ValueError("MOF CSV is missing the date, 2y, 10y, or 30y column")

    observations = []
    for row in rows[header_index + 1:]:
        if len(row) <= max(columns.values()) or not row[columns["date"]].strip():
            continue
        if row[columns["date"]].lstrip().startswith("※"):
            continue
        try:
            observation_date = _date(row[columns["date"]])
        except ValueError:
            continue
        values = {}
        for tenor in ("2y", "10y", "30y"):
            value = row[columns[tenor]].strip().replace(",", "")
            values[tenor] = pd.to_numeric(value, errors="coerce") if value else float("nan")
        observations.append((observation_date, values))

    if not observations:
        raise ValueError("MOF CSV contains no JGB yield observations")
    result = pd.DataFrame(
        [values for _, values in observations],
        index=pd.DatetimeIndex([day for day, _ in observations], name="date"),
    )
    return result.sort_index().loc[lambda frame: ~frame.index.duplicated(keep="last")]


def _download(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                               "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def _read_cache() -> pd.DataFrame:
    return pd.read_csv(JGB_CACHE, index_col=0, parse_dates=True).rename_axis("date")


def daily_curve(max_age_hours: float = 12, offline: bool = False) -> pd.DataFrame:
    """Return MOF's historical JGB curve, updating and merging its current-month data."""
    if JGB_CACHE.exists():
        age_h = (time.time() - JGB_CACHE.stat().st_mtime) / 3600
        if offline or age_h < max_age_hours:
            return _read_cache()
    elif offline:
        raise FileNotFoundError("No cached Japan JGB data; run once with network access first")

    cached = _read_cache() if JGB_CACHE.exists() else None
    feeds = []
    errors = []
    for label, url in (("historical", JGB_HISTORY_URL), ("current-month", JGB_URL)):
        try:
            feeds.append(parse_jgb_csv(_download(url)))
        except Exception as exc:
            log.warning("Japan JGB %s download failed (%s)", label, exc)
            errors.append(exc)

    if errors and cached is not None:
        log.warning("Using cached Japan JGB data after MOF download failure")
        return cached
    if not feeds:
        raise errors[0]

    curve = pd.concat(feeds).sort_index()
    curve = curve.loc[~curve.index.duplicated(keep="last")]
    JGB_CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = JGB_CACHE.with_suffix(".tmp")
    curve.to_csv(tmp)
    tmp.replace(JGB_CACHE)
    return curve
