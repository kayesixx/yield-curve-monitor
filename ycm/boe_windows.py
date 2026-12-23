"""How much of a gilt move on a Bank of England decision day came from the announcement itself.

Uses the UK Monetary Policy Event-Study Database (UKMPD): moves in a short window around each
announcement and press conference. The spreadsheet is downloaded at run time and kept in the
git-ignored ``data/`` folder. Never commit it or its rows: licensed market data sits underneath.
Only averages and R-squared go on the website.

Braun, Miranda-Agrippino and Saha, "Measuring Monetary Policy in the UK: the UK Monetary Policy
Event-Study Database", Journal of Monetary Economics (2024).
"""

from __future__ import annotations

import logging
import time
import warnings
from io import BytesIO

import numpy as np
import pandas as pd

from . import preview
from .data import DATA_DIR

log = logging.getLogger(__name__)

URL = ("https://www.bankofengland.co.uk/-/media/boe/files/working-paper/2023/"
       "measuring-monetary-policy-in-the-uk-the-ukmpesd.xlsx")
PAGE = "https://www.bankofengland.co.uk/working-paper/2023/measuring-monetary-policy-in-the-uk-ukmpd"
CITATION = ("Braun, Miranda-Agrippino and Saha, “Measuring Monetary Policy in the UK: the UK Monetary Policy "
            "Event-Study Database”, Journal of Monetary Economics (2024)")
CACHE = DATA_DIR / "ukmpd.xlsx"
COLUMNS = {"5y": "GB5YT=RR", "10y": "GB10YT=RR"}
START = "2015-08-01"  # the Bank began publishing the decision, minutes and report together


def parse(raw: bytes) -> pd.DataFrame:
    """Read the ``surprises`` sheet: one row per window, gilt moves in percentage points."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sheet = pd.read_excel(BytesIO(raw), sheet_name="surprises")
    missing = {"Datetime", "isMPC", *COLUMNS.values()} - set(sheet.columns)
    if missing:
        raise ValueError(f"UKMPD file is missing columns: {', '.join(sorted(missing))}")
    sheet = sheet[["Datetime", "isMPC", *COLUMNS.values()]].copy()
    sheet["Datetime"] = pd.to_datetime(sheet["Datetime"])
    return sheet.dropna(subset=["Datetime"])


def load(offline: bool = False, max_age_hours: float = 24 * 7) -> pd.DataFrame:
    """Return the windows, downloading at most weekly. A failed download falls back to the saved copy."""
    cached = CACHE.exists()
    fresh = cached and (time.time() - CACHE.stat().st_mtime) / 3600 < max_age_hours
    if not cached and offline:
        raise FileNotFoundError("No cached UKMPD file; run once with network access first")
    if not (offline or fresh):
        try:
            raw = preview._get(URL, timeout=60)
            windows = parse(raw)  # an error page or a changed layout must not replace a good copy
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE.with_suffix(".tmp")
            tmp.write_bytes(raw)
            tmp.replace(CACHE)
            return windows
        except Exception as exc:
            if not cached:
                raise RuntimeError(f"Could not load the UKMPD file: {exc}") from exc
            log.warning("UKMPD download failed (%s); using the saved copy", exc)
    return parse(CACHE.read_bytes())


def split_days(windows: pd.DataFrame, gilts: pd.DataFrame, start: str = START) -> pd.DataFrame:
    """One row per decision day, in basis points: announcement windows, everything else, whole day.

    ``isMPC`` is true for the announcement and false for the press conference; both count as the
    announcement here. Days without a window or a gilt observation are dropped, never filled in.
    """
    day = windows["Datetime"].dt.normalize()
    decision_days = set(day[windows["isMPC"].astype(bool)])
    daily = gilts.sort_index().loc[:, list(COLUMNS)].diff() * 100
    out = pd.DataFrame(index=pd.DatetimeIndex(sorted(decision_days), name="date"))
    for tenor, column in COLUMNS.items():
        is_mpc = windows["isMPC"].astype(bool)
        main = (windows.loc[is_mpc, column] * 100).groupby(day[is_mpc]).sum(min_count=1)
        press = (windows.loc[~is_mpc, column] * 100).groupby(day[~is_mpc]).sum(min_count=1)
        window = main.reindex(out.index) + press.reindex(out.index).fillna(0)
        total = daily[tenor].reindex(out.index)
        out[f"{tenor}_window_bp"] = window
        out[f"{tenor}_other_bp"] = total - window
        out[f"{tenor}_day_bp"] = total
    return out.loc[out.index >= pd.Timestamp(start)].dropna()


def r_squared(x, y) -> float:
    return float(np.corrcoef(x, y)[0, 1] ** 2)


def explain(days: pd.DataFrame, draws: int = 2000, seed: int = 1) -> dict[str, dict]:
    """R-squared of the whole-day move on the window move, with a bootstrap 95% range over days."""
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(days), size=(draws, len(days)))
    result = {}
    for tenor in COLUMNS:
        x, y = days[f"{tenor}_window_bp"].to_numpy(), days[f"{tenor}_day_bp"].to_numpy()
        boots = [r_squared(x[p], y[p]) for p in picks]
        low, high = np.nanpercentile(boots, [2.5, 97.5])
        result[tenor] = {"r2": r_squared(x, y), "low": float(low), "high": float(high),
                         "window": float(np.abs(x).mean()), "day": float(np.abs(y).mean())}
    return result


def ends_early(windows: pd.DataFrame, today=None) -> pd.Timestamp | None:
    """The file's last date, if a decision has happened since then."""
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    past = [pd.Timestamp(d) for d in preview.MPC_DATES if pd.Timestamp(d) <= today]
    last = windows["Datetime"].dt.normalize().max()
    return last if past and max(past) > last else None


def sentence(days: pd.DataFrame, stats: dict) -> str:
    s = stats["5y"]
    return (f"The announcement explains about {s['r2']:.0%} of the differences in 5-year gilt moves across "
            f"{len(days)} decision days (likely range {s['low']:.0%} to {s['high']:.0%}). "
            f"The rest is other news that day, plus the gap between the two ways of measuring the move.")


def report(days: pd.DataFrame, windows: pd.DataFrame, last: int = 8) -> str:
    """Text for ``ycm boe-windows``."""
    stats = explain(days)
    table = days.tail(last).iloc[::-1].round(1)
    table.index = table.index.strftime("%Y-%m-%d")
    lines = [table.to_string(), "", sentence(days, stats)]
    lines += [f"{tenor}: R2 {s['r2']:.2f} (95% range {s['low']:.2f} to {s['high']:.2f}), "
              f"average move {s['window']:.1f}bp in the window, {s['day']:.1f}bp over the day"
              for tenor, s in stats.items()]
    lines.append(f"Sample: {days.index.min():%Y-%m-%d} to {days.index.max():%Y-%m-%d}, n = {len(days)}.")
    end = ends_early(windows)
    if end is not None:
        lines.append(f"The Bank's file ends on {end:%Y-%m-%d}: later decisions aren't covered yet.")
    lines.append(f"Source: {CITATION}.")
    return "\n".join(lines)
