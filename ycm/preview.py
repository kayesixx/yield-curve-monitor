"""UK release preview: everything you need to form a view before a UK data release.

``ycm preview`` pulls the latest UK inflation and labour data (ONS), Bank Rate and
gilt yields (Bank of England), and sterling and Brent prices (Yahoo Finance), and
reads each recent move as upward or downward pressure on the next CPI print.

``ycm call`` records your own call against consensus before a release, and
``ycm calls`` scores past calls once the ONS has published the actual number.
All sources are free and need no API key.
"""

from __future__ import annotations

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from .data import PROJECT_DIR

UA = {"User-Agent": "Mozilla/5.0"}  # ons.gov.uk and Yahoo refuse Python's default agent
ONS = "https://www.ons.gov.uk/{path}/timeseries/{sid}/{ds}/data"
BOE = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes"
       "&Datefrom={start}&Dateto=now&SeriesCodes={codes}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
BOE_GILT_CACHE = PROJECT_DIR / "data" / "boe_gilts.csv"
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=3mo&interval=1d"
CALLS = PROJECT_DIR / "state" / "calls.json"

# label -> (ONS path, series id, dataset). The CPI ones are the annual rates.
ONS_SERIES = {
    "CPI headline": ("economy/inflationandpriceindices", "d7g7", "mm23"),
    "CPI core": ("economy/inflationandpriceindices", "dko8", "mm23"),
    "CPI services": ("economy/inflationandpriceindices", "d7nn", "mm23"),
    "CPI food": ("economy/inflationandpriceindices", "d7g8", "mm23"),
    "Pay growth (total, 3m y/y)": ("employmentandlabourmarket/peopleinwork/earningsandworkinghours",
                                   "kac3", "lms"),
    "Pay growth (regular, 3m y/y)": ("employmentandlabourmarket/peopleinwork/earningsandworkinghours",
                                     "kai9", "lms"),
    "Unemployment rate": ("employmentandlabourmarket/peoplenotinwork/unemployment", "mgsx", "lms"),
}
# Series a `ycm call` can be scored against
CALLABLE = {"cpi": "CPI headline", "core": "CPI core", "services": "CPI services",
            "pay": "Pay growth (regular, 3m y/y)", "unemployment": "Unemployment rate"}

BOE_SERIES = {"IUDBEDR": "Bank Rate", "IUDSNZC": "Gilt 5y", "IUDMNZC": "Gilt 10y",
              "IUDLNZC": "Gilt 20y"}
BOE_GILT_SERIES = ("IUDSNZC", "IUDMNZC", "IUDLNZC")
MARKETS = {"GBPUSD=X": "GBP/USD", "BZ=F": "Brent ($)"}

# Monetary Policy Committee decision dates, used for "Coming up" and to spot decisions where
# Bank Rate was held. 2027 dates are confirmed; add 2028 once they stop being provisional:
# https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates
MPC_DATES = (
    date(2020, 1, 30), date(2020, 3, 26), date(2020, 5, 7), date(2020, 6, 18),
    date(2020, 8, 6), date(2020, 9, 17), date(2020, 11, 5), date(2020, 12, 17),
    date(2021, 2, 4), date(2021, 3, 18), date(2021, 5, 6), date(2021, 6, 24),
    date(2021, 8, 5), date(2021, 9, 23), date(2021, 11, 4), date(2021, 12, 16),
    date(2022, 2, 3), date(2022, 3, 17), date(2022, 5, 5), date(2022, 6, 16),
    date(2022, 8, 4), date(2022, 9, 22), date(2022, 11, 3), date(2022, 12, 15),
    date(2023, 2, 2), date(2023, 3, 23), date(2023, 5, 11), date(2023, 6, 22),
    date(2023, 8, 3), date(2023, 9, 21), date(2023, 11, 2), date(2023, 12, 14),
    date(2024, 2, 1), date(2024, 3, 21), date(2024, 5, 9), date(2024, 6, 20),
    date(2024, 8, 1), date(2024, 9, 19), date(2024, 11, 7), date(2024, 12, 19),
    date(2025, 2, 6), date(2025, 3, 20), date(2025, 5, 8), date(2025, 6, 19),
    date(2025, 8, 7), date(2025, 9, 18), date(2025, 11, 6), date(2025, 12, 18),
    date(2026, 2, 5), date(2026, 3, 19), date(2026, 4, 30), date(2026, 6, 18),
    date(2026, 7, 30), date(2026, 9, 17), date(2026, 11, 5), date(2026, 12, 17),
    date(2027, 2, 4), date(2027, 3, 18), date(2027, 4, 29), date(2027, 6, 17),
    date(2027, 7, 29), date(2027, 9, 16), date(2027, 11, 4), date(2027, 12, 16),
)

# How a rise in each input tends to push the next CPI print or the BoE's view of it
PRESSURE = {"CPI services": +1, "CPI core": +1, "CPI food": +1, "Pay growth (total, 3m y/y)": +1,
            "Pay growth (regular, 3m y/y)": +1, "Unemployment rate": -1, "Brent ($)": +1,
            "GBP/USD": -1}  # a stronger pound makes imports cheaper


@dataclass
class Series:
    name: str
    points: list[tuple[str, float]]  # (label, value), oldest first
    next_release: str | None = None
    source: str = ""

    @property
    def last(self) -> float:
        return self.points[-1][1]

    def change(self, back: int) -> float | None:
        return self.last - self.points[-1 - back][1] if len(self.points) > back else None


def _get(url: str, timeout: float = 25) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


# ONS dates every three-month average to a single month, but not the same one: unemployment to
# the middle month, pay growth to the last. Months from the labelled month to the period's end:
ROLLING_QUARTER_END = {"Unemployment rate": 1, "Pay growth (total, 3m y/y)": 0,
                       "Pay growth (regular, 3m y/y)": 0}


def period(s: Series) -> str:
    """The months the latest figure covers: 'Aug–Oct 2026' for a three-month average."""
    label = pd.to_datetime(s.points[-1][0], format="%Y %b")
    if s.name not in ROLLING_QUARTER_END:
        return f"{label:%b %Y}"
    end = label + pd.DateOffset(months=ROLLING_QUARTER_END[s.name])
    start = end - pd.DateOffset(months=2)
    first = f"{start:%b}" if start.year == end.year else f"{start:%b %Y}"
    return f"{first}–{end:%b %Y}"


def ons(name: str) -> Series:
    path, sid, ds = ONS_SERIES[name]
    d = json.loads(_get(ONS.format(path=path, sid=sid, ds=ds)))
    pts = [(m["date"].title(), float(m["value"])) for m in d["months"] if m.get("value")]
    return Series(name, pts[-13:], d["description"].get("nextRelease"), "ONS")


def boe() -> list[Series]:
    start = (date.today() - timedelta(days=100)).strftime("%d/%b/%Y")
    rows = _get(BOE.format(start=start, codes=",".join(BOE_SERIES))).decode().strip().splitlines()
    head = rows[0].split(",")
    out = {c: [] for c in head[1:]}
    for row in rows[1:]:
        cells = row.split(",")
        for c, v in zip(head[1:], cells[1:]):
            if v.strip():
                out[c].append((cells[0], float(v)))
    return [Series(BOE_SERIES[c], pts, None, "Bank of England") for c, pts in out.items() if pts]


def parse_boe_gilt_csv(raw: bytes | str) -> pd.DataFrame:
    """Parse BoE zero-coupon gilt yields into daily spreads in basis points."""
    from io import BytesIO, StringIO

    source = BytesIO(raw) if isinstance(raw, bytes) else StringIO(raw)
    yields = pd.read_csv(source, index_col=0, na_values=".")
    missing = set(BOE_GILT_SERIES) - set(yields.columns)
    if missing:
        raise ValueError(f"BoE CSV is missing gilt series: {', '.join(sorted(missing))}")
    yields = yields.loc[:, list(BOE_GILT_SERIES)].apply(pd.to_numeric, errors="coerce")
    yields.index = pd.to_datetime(yields.index, dayfirst=True)
    yields = yields.sort_index()
    return pd.DataFrame({
        "10y-5y": (yields["IUDMNZC"] - yields["IUDSNZC"]) * 100,
        "20y-10y": (yields["IUDLNZC"] - yields["IUDMNZC"]) * 100,
    }, index=yields.index).dropna(how="all")


def gilt_spreads(offline: bool = False, max_age_hours: float = 12) -> pd.DataFrame:
    """Return daily UK gilt curve spreads since 2000, using a local CSV cache."""
    path = BOE_GILT_CACHE
    if path.exists():
        age_h = (time.time() - path.stat().st_mtime) / 3600
        if offline or age_h < max_age_hours:
            return parse_boe_gilt_csv(path.read_bytes())
    elif offline:
        raise FileNotFoundError("No cached BoE gilt data; run once with network access first")

    try:
        start = date(2000, 1, 1).strftime("%d/%b/%Y")
        raw = _get(BOE.format(start=start, codes=",".join(BOE_GILT_SERIES)))
        spreads = parse_boe_gilt_csv(raw)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(path)
        return spreads
    except Exception:
        if path.exists():
            return parse_boe_gilt_csv(path.read_bytes())
        raise


def yahoo(ticker: str) -> Series:
    r = json.loads(_get(YAHOO.format(t=ticker)))["chart"]["result"][0]
    closes = r["indicators"]["quote"][0]["close"]
    pts = [(datetime.fromtimestamp(t).strftime("%d %b %Y"), c)
           for t, c in zip(r["timestamp"], closes) if c is not None]
    live = r["meta"].get("regularMarketPrice")
    if live is not None and pts:
        pts[-1] = (pts[-1][0], live)
    return Series(MARKETS[ticker], pts, None, "Yahoo Finance")


def fetch_all() -> dict[str, Series]:
    jobs = {n: (ons, n) for n in ONS_SERIES} | {t: (yahoo, t) for t in MARKETS}
    out: dict[str, Series] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(8) as ex:
        futs = {n: ex.submit(f, a) for n, (f, a) in jobs.items()}
        futs["boe"] = ex.submit(boe)
        for n, fut in futs.items():
            try:
                res = fut.result()
            except Exception as e:  # one dead source shouldn't sink the preview
                errors.append(f"{n}: {e}")
                continue
            for s in res if isinstance(res, list) else [res]:
                out[s.name] = s
    if errors:
        out["_errors"] = errors  # type: ignore[assignment]
    return out


def signal(s: Series, back: int) -> int:
    """+1 if the latest move adds to inflation pressure, -1 if it eases it, 0 if flat or n/a."""
    sign = PRESSURE.get(s.name)
    ch = s.change(back)
    if not sign or ch is None:
        return 0
    tol = 0.005 if s.name == "GBP/USD" else 0.05 if "$" not in s.name else 1.0
    return 0 if abs(ch) < tol else sign * (1 if ch > 0 else -1)


# Total pay includes regular pay, so counting both would count nearly the same news twice.
NOT_COUNTED = {"CPI headline", "Pay growth (total, 3m y/y)"}


def tally(data: dict) -> tuple[int, int]:
    """How many separate clues point to more inflation, and how many to less."""
    signals = [signal(s, 21 if n in MARKETS.values() else 1) for n, s in data.items()
               if isinstance(s, Series) and n not in NOT_COUNTED]
    return signals.count(1), signals.count(-1)


ARROW = {1: "↑ pressure", -1: "↓ pressure", 0: "  neutral"}


def _fmt(v: float | None, pct: bool = True) -> str:
    if v is None:
        return "   –"
    return f"{v:+.2f}" if not pct else f"{v:+.1f}"


def render(data: dict[str, Series], today: date | None = None) -> str:
    today = today or date.today()
    lines: list[str] = []
    cpi = data.get("CPI headline")
    pay = data.get("Unemployment rate")
    mpc = next((d for d in MPC_DATES if d >= today), None)
    lines.append(f"UK release preview — {today:%a %d %b %Y}")
    lines.append("")
    lines.append("Coming up")
    if pay and pay.next_release:
        lines.append(f"  Labour market (pay, unemployment)  {pay.next_release}")
    if cpi and cpi.next_release:
        lines.append(f"  CPI inflation                      {cpi.next_release}  (07:00)")
    lines.append(f"  BoE decision                       {mpc:%d %B %Y} (12:00)" if mpc
                 else "  BoE decision                       add the next date to MPC_DATES")

    lines.append("")
    lines.append("Inflation (ONS, annual rate %)        last 4 months          1m     3m   read")
    for n in ("CPI headline", "CPI core", "CPI services", "CPI food"):
        if s := data.get(n):
            hist = "  ".join(f"{v:.1f}" for _, v in s.points[-4:])
            lines.append(f"  {n:<14} {s.points[-1][0]:>9}  {hist:<22} {_fmt(s.change(1)):>5}  "
                         f"{_fmt(s.change(3)):>5}   {ARROW[signal(s, 1)] if n != 'CPI headline' else ''}")

    lines.append("")
    lines.append("Labour market (ONS)                    last 4 months          1m     3m   read")
    for n in ("Pay growth (regular, 3m y/y)", "Pay growth (total, 3m y/y)", "Unemployment rate"):
        if s := data.get(n):
            hist = "  ".join(f"{v:.1f}" for _, v in s.points[-4:])
            lines.append(f"  {n[:28]:<28}{s.points[-1][0][-3:]:>4}  {hist:<22} "
                         f"{_fmt(s.change(1)):>5}  {_fmt(s.change(3)):>5}   {ARROW[signal(s, 1)]}")

    lines.append("")
    lines.append("Markets                         latest      1w       1m   read")
    for n in ("Bank Rate", "Gilt 5y", "Gilt 10y", "Gilt 20y", "GBP/USD", "Brent ($)"):
        if s := data.get(n):
            fx = n == "GBP/USD"
            val = f"{s.last:.4f}" if fx else f"{s.last:.2f}"
            w, m = s.change(5), s.change(21)
            if n.startswith(("Gilt", "Bank")):
                ws = "     –" if w is None else f"{w * 100:+5.0f}bp"
                ms = "     –" if m is None else f"{m * 100:+5.0f}bp"
            else:
                base = s.points[-22][1] if len(s.points) > 21 else None
                wb = s.points[-6][1] if len(s.points) > 5 else None
                ws = "     –" if wb is None else f"{(s.last / wb - 1) * 100:+5.1f}%"
                ms = "     –" if base is None else f"{(s.last / base - 1) * 100:+5.1f}%"
            rd = ARROW[signal(s, 21)] if n in PRESSURE else ""
            lines.append(f"  {n:<14} {s.points[-1][0]:>12}  {val:>8}  {ws:>7}  {ms:>7}   {rd}")

    ups, downs = tally(data)
    lines.append("")
    lines.append(f"Tally: {ups} inputs pointing to more inflation pressure, {downs} to less.")
    lines.append("This is a checklist, not a forecast. Prices only move on the surprise, so compare")
    lines.append("your read with consensus (Investing.com calendar 'Forecast' column, Reuters poll),")
    lines.append("then log it:  ycm call cpi --consensus 3.6 --mine 3.7 --why \"services sticky, pay hot\"")
    if open_calls := [c for c in load_calls() if c.get("actual") is None]:
        lines.append("")
        lines.append("Open calls")
        for c in open_calls:
            lines.append(f"  {c['made']}  {c['what']}: consensus {c['consensus']}, you {c['mine']}"
                         f" — {c['why']}")
    if errs := data.get("_errors"):
        lines.append("")
        lines.extend(f"(source failed: {e})" for e in errs)  # type: ignore[union-attr]
    lines.append("")
    lines.append("Sources: ONS, Bank of England, Yahoo Finance.")
    return "\n".join(lines)


# ---- calls -------------------------------------------------------------------------------

def load_calls() -> list[dict]:
    return json.loads(CALLS.read_text()) if CALLS.exists() else []


def save_calls(calls: list[dict]) -> None:
    CALLS.parent.mkdir(exist_ok=True)
    CALLS.write_text(json.dumps(calls, indent=2))


def add_call(what: str, consensus: float, mine: float, why: str, today: date | None = None) -> dict:
    name = CALLABLE[what]
    s = ons(name)
    call = {"what": what, "series": name, "made": str(today or date.today()),
            "last_period": s.points[-1][0], "consensus": consensus, "mine": mine, "why": why,
            "actual": None}
    calls = load_calls() + [call]
    save_calls(calls)
    return call


def score(call: dict) -> str:
    a, c, m = call["actual"], call["consensus"], call["mine"]
    if m == c:
        return "no view (matched consensus)"
    if a == c:
        return "MISS: came in on consensus"
    right_side = (m > c) == (a > c)
    return "HIT: right side of consensus" if right_side else "MISS: wrong side of consensus"


def update_calls(fetch=ons) -> list[dict]:
    """Fill in actuals for open calls whose next print has been published."""
    calls = load_calls()
    cache: dict[str, Series] = {}
    for c in calls:
        if c["actual"] is not None:
            continue
        s = cache.setdefault(c["series"], fetch(c["series"]))
        labels = [p for p, _ in s.points]
        if c["last_period"] in labels and labels.index(c["last_period"]) < len(labels) - 1:
            period, value = s.points[labels.index(c["last_period"]) + 1]
            c["actual"], c["period"] = value, period
    save_calls(calls)
    return calls


def render_calls(calls: list[dict]) -> str:
    if not calls:
        return "No calls yet. Log one before a release:  ycm call cpi --consensus 3.6 --mine 3.7 --why \"...\""
    lines = ["Your calls"]
    for c in calls:
        res = "pending" if c["actual"] is None else f"actual {c['actual']} ({c['period']}) → {score(c)}"
        lines.append(f"  {c['made']}  {c['what']:<8} consensus {c['consensus']}  you {c['mine']}  {res}")
        lines.append(f"      why: {c['why']}")
    done = [c for c in calls if c["actual"] is not None and c["mine"] != c["consensus"]]
    if done:
        hits = sum(score(c).startswith("HIT") for c in done)
        lines.append(f"Record: {hits}/{len(done)} on the right side of consensus.")
    return "\n".join(lines)
