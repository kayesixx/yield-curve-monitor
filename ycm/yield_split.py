"""What is behind long bond yields: the real yield, or the inflation priced in?

nominal yield = real yield (from inflation-linked bonds) + priced-in inflation

US yields come from FRED. UK yields come from the Bank of England's fitted curves, which are zip
files of spreadsheets: a small one for the current month and a large archive for everything before.
Japan has no official daily real yield, so the latest 10-year inflation-indexed auction is used.
"""

from __future__ import annotations

import html
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from zipfile import ZipFile

import pandas as pd

from . import data, japan, preview
from .data import DATA_DIR

log = logging.getLogger(__name__)

US_SERIES = {10: ("DGS10", "DFII10"), 30: ("DGS30", "DFII30")}
UK_MATURITIES = (5, 10, 30)
BOE_PAGE = "https://www.bankofengland.co.uk/statistics/yield-curves"
BOE_FILES = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/"
BOE_LATEST = BOE_FILES + "latest-yield-curve-data.zip"
BOE_ARCHIVE = {"nominal": BOE_FILES + "glcnominalddata.zip", "real": BOE_FILES + "glcrealddata.zip"}
UK_CACHE = DATA_DIR / "uk_nominal_real.csv"
UK_HISTORY_DAYS = 800  # how far back to read the archive
MOF_CALENDAR = "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/{:%y%m}e.htm"
JAPAN_CACHE = DATA_DIR / "japan_real_auction.json"


@dataclass(frozen=True)
class Move:
    """Changes in basis points between two observed dates. The parts add up to the total."""

    start: pd.Timestamp
    end: pd.Timestamp
    nominal: float
    real: float
    inflation: float


def split_move(yields: pd.DataFrame, start, end, maturity: int) -> Move:
    """Split a yield change using the last day, on or before each date, when both yields exist."""
    pair = yields[[f"nominal_{maturity}", f"real_{maturity}"]].dropna().sort_index()
    used = []
    for wanted in (pd.Timestamp(start), pd.Timestamp(end)):
        position = pair.index.searchsorted(wanted, side="right") - 1
        if position < 0:
            raise ValueError(f"No {maturity}-year yields on or before {wanted:%Y-%m-%d}")
        used.append(pair.index[position])
    nominal, real = (pair.loc[used[1]] - pair.loc[used[0]]) * 100
    return Move(used[0], used[1], float(nominal), float(real), float(nominal - real))


# --- sources -------------------------------------------------------------------------------------

def us_yields(**kwargs) -> pd.DataFrame:
    fetched = data.fetch_many([sid for pair in US_SERIES.values() for sid in pair], **kwargs)
    return pd.DataFrame({f"{kind}_{years}": fetched[sid] for years, pair in US_SERIES.items()
                         for kind, sid in zip(("nominal", "real"), pair)}).sort_index()


def parse_spot_curve(raw: bytes, kind: str) -> pd.DataFrame:
    """Read sheet '4. spot curve': dates down the side, maturities in years along the 'years:' row."""
    sheet = pd.read_excel(BytesIO(raw), sheet_name="4. spot curve", header=None)
    labels = sheet[0].astype(str).str.strip().str.lower()
    header = labels.index[labels.str.startswith("years")]
    if header.empty:
        raise ValueError("Bank of England sheet has no 'years:' row")
    years = pd.to_numeric(sheet.loc[header[0]], errors="coerce")
    columns = {}
    for maturity in UK_MATURITIES:
        found = years.index[years == maturity]
        if found.empty:
            raise ValueError(f"Bank of England sheet has no {maturity}-year column")
        columns[found[0]] = f"{kind}_{maturity}"
    body = sheet.loc[header[0] + 1:]
    body = body[body[0].map(lambda v: isinstance(v, (pd.Timestamp, date)))]
    out = body[list(columns)].rename(columns=columns).apply(pd.to_numeric, errors="coerce")
    out.index = pd.DatetimeIndex(body[0], name="date")
    return out.dropna(how="all").sort_index()


def _curve_from_zip(raw: bytes, kind: str, since: pd.Timestamp) -> pd.DataFrame:
    """Read the spreadsheets for ``kind``, newest first, stopping once ``since`` is covered."""
    parts = []
    with ZipFile(BytesIO(raw)) as archive:
        names = sorted((n for n in archive.namelist() if f"GLC {kind}".lower() in n.lower()),
                       key=lambda n: re.findall(r"\d{4}", n)[:1], reverse=True)
        if not names:
            raise ValueError(f"No {kind} curve in the Bank of England file")
        for name in names:
            parts.append(parse_spot_curve(archive.read(name), kind))
            if parts[-1].index.min() <= since:
                break
    return pd.concat(parts).sort_index()


def _both(raw_nominal: bytes, raw_real: bytes, since: pd.Timestamp) -> pd.DataFrame:
    return pd.concat([_curve_from_zip(raw_nominal, "nominal", since),
                      _curve_from_zip(raw_real, "real", since)], axis=1).sort_index()


def _read_uk_cache() -> pd.DataFrame | None:
    return pd.read_csv(UK_CACHE, index_col="date", parse_dates=True) if UK_CACHE.exists() else None


def uk_yields(offline: bool = False, max_age_hours: float = 12) -> pd.DataFrame:
    """Current month plus saved history. The 65 MB archive is fetched only to fill a gap."""
    cached = _read_uk_cache()
    if offline and cached is None:
        raise FileNotFoundError("No cached UK real yields; run once with network access first")
    if cached is not None and (
            offline or (time.time() - UK_CACHE.stat().st_mtime) / 3600 < max_age_hours):
        return cached
    try:
        since = pd.Timestamp.today().normalize() - pd.Timedelta(days=UK_HISTORY_DAYS)
        raw = preview._get(BOE_LATEST, timeout=60)
        latest = _both(raw, raw, pd.Timestamp.max)
        first = latest.index.min()
        earlier = None if cached is None else cached.loc[cached.index < first]
        if earlier is None or earlier.empty or (first - earlier.index.max()).days > 7:
            earlier = _both(preview._get(BOE_ARCHIVE["nominal"], timeout=180),
                            preview._get(BOE_ARCHIVE["real"], timeout=180), since)
            earlier = earlier.loc[(earlier.index >= since) & (earlier.index < first)]
        curve = pd.concat([earlier, latest]).sort_index().rename_axis("date")
    except Exception as exc:
        if cached is None:
            raise RuntimeError(f"Could not load UK real yields: {exc}") from exc
        log.warning("UK real yields download failed (%s); using the saved copy", exc)
        return cached
    UK_CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = UK_CACHE.with_suffix(".tmp")
    curve.to_csv(tmp)
    tmp.replace(UK_CACHE)
    return curve


def _cells(row: str) -> list[str]:
    return [html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()
            for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)]


def _rows(page: str) -> list[str]:
    return re.findall(r"<tr\b.*?</tr>", page, re.S | re.I)


def find_auction_result(page: str) -> str | None:
    """The newest inflation-indexed result link on a Ministry of Finance calendar page."""
    links = [link for row in _rows(page) if "inflation-indexed" in row.lower()
             for link in re.findall(r'href="\s*([^"]*/eresul\d{8}\.htm)"', row)]
    return max(links, key=lambda link: re.search(r"\d{8}", link).group()) if links else None


def parse_auction(page: str) -> dict:
    """Date and 'Yield at the Lowest Accepted Price' from a result page."""
    head = None
    for row in _rows(page):
        cells = [re.sub(r"\s+", " ", c) for c in _cells(row)]
        if "Auction Date" in cells and "Yield at the Lowest Accepted Price" in cells:
            head = cells
        elif head and len(cells) == len(head) and "inflation-indexed" in cells[0].lower():
            when = pd.to_datetime(cells[head.index("Auction Date")], format="%m/%d/%Y")
            value = cells[head.index("Yield at the Lowest Accepted Price")]
            return {"date": f"{when:%Y-%m-%d}", "real": float(value.rstrip("%"))}
    raise ValueError("No inflation-indexed auction yield on the Ministry of Finance page")


def japan_auction(offline: bool = False, max_age_hours: float = 12, today: date | None = None) -> dict:
    """The latest 10-year inflation-indexed auction, looking back up to seven months."""
    cached = json.loads(JAPAN_CACHE.read_text()) if JAPAN_CACHE.exists() else None
    if offline and cached is None:
        raise FileNotFoundError("No cached Japan auction; run once with network access first")
    if cached and (offline or (time.time() - JAPAN_CACHE.stat().st_mtime) / 3600 < max_age_hours):
        return cached
    try:
        month = pd.Timestamp(today or date.today()).to_period("M")
        for back in range(8):
            page = japan._download(MOF_CALENDAR.format((month - back).to_timestamp())).decode("utf-8", "replace")
            link = find_auction_result(page)
            if link:
                found = {**parse_auction(japan._download(link).decode("utf-8", "replace")), "url": link}
                break
        else:
            raise ValueError("no inflation-indexed auction in the last eight months")
    except Exception as exc:
        if cached is None:
            raise RuntimeError(f"Could not load Japan's inflation-indexed auction: {exc}") from exc
        log.warning("Japan auction download failed (%s); using the saved copy", exc)
        return cached
    JAPAN_CACHE.parent.mkdir(parents=True, exist_ok=True)
    JAPAN_CACHE.write_text(json.dumps(found))
    return found


# --- words and tables ----------------------------------------------------------------------------

def _bp(value: float) -> str:
    return f"{value:+.0f}bp".replace("-", "−") if round(value) else "0bp"


def _moved(value: float) -> str:
    size = f"{abs(value):.0f}bp"
    return f"rose {size}" if round(value) > 0 else f"fell {size}" if round(value) < 0 else "did not move"


def sentence(name: str, maturity: int, move: Move) -> str:
    """One plain sentence saying which part did more. It works from the rounded figures on show."""
    total, real, inflation = round(move.nominal), round(move.real), round(move.inflation)
    start = f"The {name} {maturity}-year yield {_moved(move.nominal)}"
    parts = f"the real yield {_moved(move.real)} and priced-in inflation {_moved(move.inflation)}"
    if real * inflation < 0:
        if abs(real) == abs(inflation):
            return f"{start}: {parts}, which cancelled out."
        bigger = "the real yield" if abs(real) > abs(inflation) else "priced-in inflation"
        return f"{start}: {parts}, so {bigger} did more."
    if real == inflation == 0:
        return f"{start}, and neither did either part."
    if abs(real) == abs(inflation):
        return f"{start}, split evenly between the real yield and priced-in inflation ({_bp(real)} each)."
    bigger, size = ("the real yield", real) if abs(real) > abs(inflation) else ("priced-in inflation", inflation)
    if 0 in (real, inflation):
        return f"{start}, all of it {bigger}."
    return f"{start}, more of it from {bigger} ({_bp(size)} of {_bp(total)})."


def past_year(yields: pd.DataFrame, maturity: int) -> Move:
    end = yields[[f"nominal_{maturity}", f"real_{maturity}"]].dropna().index.max()
    if pd.isna(end):
        raise ValueError(f"No {maturity}-year yields")
    return split_move(yields, end - pd.DateOffset(years=1), end, maturity)


def moves(us: pd.DataFrame | None, uk: pd.DataFrame | None) -> list[tuple[str, int, Move]]:
    """Past-year moves for every country and maturity that has data. Gaps are left out."""
    found = []
    for name, yields, maturities in (("US", us, US_SERIES), ("UK", uk, UK_MATURITIES)):
        for maturity in maturities if yields is not None else ():
            try:
                found.append((name, maturity, past_year(yields, maturity)))
            except (KeyError, ValueError) as exc:
                log.warning("%s %d-year split unavailable (%s)", name, maturity, exc)
    return found


def side_by_side(us, uk, auction: dict | None, jgb: pd.DataFrame | None) -> list[dict]:
    """10-year nominal and real yields. Japan's pair is from its auction day, so the two match."""
    rows = []
    for name, yields in (("US", us), ("UK", uk)):
        if yields is not None:
            pair = yields[["nominal_10", "real_10"]].dropna()
            if not pair.empty:
                rows.append({"name": name, "date": pair.index[-1], "nominal": float(pair.iloc[-1, 0]),
                             "real": float(pair.iloc[-1, 1]), "auction": False})
    if auction is not None:
        when = pd.Timestamp(auction["date"])
        nominal = None
        if jgb is not None:
            earlier = jgb["10y"].dropna().loc[:when]
            if not earlier.empty and (when - earlier.index[-1]).days <= 7:
                nominal = float(earlier.iloc[-1])
        rows.append({"name": "Japan", "date": when, "nominal": nominal, "real": auction["real"], "auction": True})
    return rows


def finding(us, uk, auction, jgb) -> str:
    """One line for the top of the page: 10-year real yields by country."""
    levels = side_by_side(us, uk, auction, jgb)
    if not levels:
        return ""
    each = ", ".join(f"{r['name']} <b>{r['real']:.2f}%</b>" for r in levels)
    dated = "; ".join(f"{r['name']} {'auction ' if r['auction'] else ''}{r['date']:%-d %b}" for r in levels)
    return f"<b>10-year yields after inflation:</b> {each} ({dated}). UK bonds use a different inflation measure, so its figure isn't like for like."


def section(us, uk, auction, jgb) -> str:
    """The page section, or an empty string when no source worked."""
    split, levels = moves(us, uk), side_by_side(us, uk, auction, jgb)
    if not split and not levels:
        return ""
    out = ['<h2 id="real">5. Real yield or inflation?</h2>',
           '<p class="muted">A bond\'s yield has two parts: the return after inflation (the real yield), and '
           'cover for the inflation investors expect. Which part moved?</p>']
    if split:
        rows = "".join(
            f"<tr><td><b>{n} {y}-year</b><span class=why>{m.start:%-d %b %Y} to {m.end:%-d %b %Y}</span></td>"
            f"<td class=n>{_bp(m.nominal)}</td><td class=n>{_bp(m.real)}</td><td class=n>{_bp(m.inflation)}</td></tr>"
            for n, y, m in split)
        said = " ".join(sentence(n, y, m) for n, y, m in split if y == 10)
        out.append('<div class="card"><h3>The past year</h3><div class="scroll"><table><tr><th>Bond</th>'
                   '<th class=n>Yield</th><th class=n>Real yield</th><th class=n>Priced-in inflation</th></tr>'
                   f'{rows}</table></div><p>{said}</p></div>')
    if levels:
        rows = "".join(
            f"<tr><td><b>{r['name']}</b><span class=why>{'auction on ' if r['auction'] else ''}{r['date']:%-d %b %Y}</span></td>"
            f"<td class=n>{'–' if r['nominal'] is None else format(r['nominal'], '.2f') + '%'}</td>"
            f"<td class=n>{r['real']:.2f}%</td></tr>" for r in levels)
        out.append('<div class="card"><h3>10-year yields side by side</h3><div class="scroll"><table><tr>'
                   f'<th>Country</th><th class=n>Yield</th><th class=n>Real yield</th></tr>{rows}</table></div></div>')
    absent = [name for name, missing in (("US", us is None), ("UK", uk is None), ("Japan", auction is None)) if missing]
    gone = f" Unavailable today: {', '.join(absent)}." if absent else ""
    out.append(
        '<p class="muted"><small>Parts may differ from the total by 1bp because of rounding. Priced-in inflation is not a pure '
        'forecast: it includes a premium for inflation risk and a discount because inflation-linked bonds are harder to '
        'trade. UK bonds are linked to RPI, which has run above CPI, so UK and US real yields can\'t be compared directly. '
        f'Japan has no official daily real yield, so its row is the latest auction.{gone} Sources: FRED, '
        f'<a href="{BOE_PAGE}">Bank of England</a>, Japan Ministry of Finance.</small></p>')
    return "\n".join(out)


def load_all(offline: bool = False, max_age_hours: float = 12) -> tuple:
    """Each source on its own, so one failure never takes the others down."""
    loaded = []
    for name, load in (("US", us_yields), ("UK", uk_yields), ("Japan", japan_auction)):
        try:
            loaded.append(load(offline=offline, max_age_hours=max_age_hours))
        except Exception as exc:
            log.warning("%s real yields unavailable (%s)", name, exc)
            loaded.append(None)
    return tuple(loaded)


def report(us, uk, start=None, end=None) -> str:
    """Text for ``ycm split``: the past year, or any two dates."""
    lines = []
    for name, yields, maturities in (("US", us, US_SERIES), ("UK", uk, UK_MATURITIES)):
        if yields is None:
            lines.append(f"{name}: unavailable")
            continue
        for years in maturities:
            try:
                move = (split_move(yields, start, end or yields.index.max(), years) if start
                        else past_year(yields, years))
            except (KeyError, ValueError) as exc:
                lines.append(f"{name} {years}-year: {exc}")
                continue
            lines.append(f"{name} {years:>2}-year  {move.start:%Y-%m-%d} to {move.end:%Y-%m-%d}  "
                         f"yield {_bp(move.nominal):>6}  real {_bp(move.real):>6}  inflation {_bp(move.inflation):>6}")
    return "\n".join(lines)
