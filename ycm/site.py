"""Static website (docs/index.html) served by GitHub Pages.

One page, written for someone new to markets: the US yield curve and what it says
about recession risk, then the UK release preview, each with plain-English notes.
Rebuilt by ``ycm run`` every evening, so the page is never more than a day old.
"""

from __future__ import annotations

import html
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from . import analysis, boe_days, boe_windows, japan_gap, preview, significance
from .data import PROJECT_DIR, is_stale
from .formatting import ordinal

OUT = PROJECT_DIR / "docs" / "index.html"
REPO = "https://github.com/kayesixx/yield-curve-monitor"
SITE = "https://kayesixx.github.io/yield-curve-monitor/"
DESCRIPTION = ("A Python project that rebuilds itself every trading day: a tested US recession model, "
               "a UK inflation checklist, and bond yields for the US, UK and Japan.")

e = html.escape

WHY = {
    "CPI headline": "Prices across the whole economy vs a year ago. The Bank of England's target is 2%.",
    "CPI core": "Inflation without food and energy, which jump around. Shows the underlying trend.",
    "CPI services": "Haircuts, rent, restaurants. Driven by wages, so it is slow to fall. The BoE watches it most.",
    "CPI food": "Food prices. Cooling food inflation drags the headline number down.",
    "Pay growth (regular, 3m y/y)": "How fast wages are rising, without bonuses. Fast pay growth feeds services inflation.",
    "Pay growth (total, 3m y/y)": "Wages including bonuses. Left out of the tally, because regular pay is most of it.",
    "Unemployment rate": "Share of the labour force (people in work or looking for it) without a job. Low unemployment means workers can push for higher pay.",
    "Bank Rate": "The Bank of England's interest rate. Everything else in UK borrowing keys off it.",
    "Gilt 5y": "Interest rate on 5-year UK government debt. Falls when traders expect rate cuts.",
    "Gilt 10y": "Interest rate on 10-year UK government debt. Also carries the 'fiscal premium' when the budget worries people.",
    "Gilt 20y": "Long-term UK borrowing cost. Most sensitive to worries about government debt.",
    "GBP/USD": "Dollars per pound. A weaker pound makes imports (oil, electronics) dearer, which pushes inflation up.",
    "Brent ($)": "Oil price per barrel. Cheaper oil means cheaper fuel and transport, which pulls inflation down.",
}

GLOSSARY = [
    ("Yield", "The interest rate you earn for lending to a government by buying its bonds."),
    ("Basis point (bp)", "0.01 percentage points. 25bp is a quarter of a percent."),
    ("Yield curve", "Yields on government debt plotted from short loans (3 months) to long ones (30 years). "
                    "Normally it slopes up: lending for longer pays more."),
    ("Spread", "The gap between two yields. 2s10s is the 10-year yield minus the 2-year yield."),
    ("Inversion", "When short-term yields are above long-term ones (spread below zero). Markets are betting "
                  "rates will have to fall, usually because the economy is expected to weaken."),
    ("Gilt", "A UK government bond."),
    ("Real yield", "The return on a bond after inflation, read from bonds whose payments rise with prices."),
    ("CPI", "Consumer Prices Index: the official UK inflation measure, published by the ONS."),
    ("Consensus", "The average forecast from economists before a release. Markets only move on the gap "
                  "between the actual number and consensus: the surprise."),
    ("Hawkish / dovish", "Hawkish: leaning towards higher rates to fight inflation. Dovish: leaning towards cuts."),
    ("Probit model", "A statistical model that turns one number (here the 3m10y spread) into a probability "
                     "(here, that the US will be in recession 12 months from now)."),
]

CSS = """
:root{--bg:#fbfaf7;--card:#fff;--ink:#1d1d1b;--muted:#6b6a65;--line:#e6e3dc;--up:#b4532a;--down:#2f7a55;
--accent:#2b5c8a;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
@media(prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1d;--ink:#ecebe6;--muted:#a3a29c;
--line:#33322f;--up:#e08a62;--down:#6cc195;--accent:#8db8e0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);line-height:1.55;font-size:16px}
main{max-width:860px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:1.75rem;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:1.3rem;margin:44px 0 6px}
h3{font-size:1.05rem;margin:26px 0 8px}p{margin:8px 0}.muted{color:var(--muted)}small{font-size:.85rem}
nav{display:flex;gap:14px;flex-wrap:wrap;margin:14px 0 6px;font-size:.92rem}
a{color:var(--accent)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin:14px 0}
.tldr li{margin:6px 0}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:14px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.stat .k{font-size:.8rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.stat .v{font-size:1.6rem;font-weight:650;margin:2px 0;font-variant-numeric:tabular-nums}
.stat .s{font-size:.85rem;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:.92rem;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;font-weight:600}
td.n{text-align:right;white-space:nowrap}th.n{text-align:right}
.why{display:block;color:var(--muted);font-size:.83rem;margin-top:2px}
.up{color:var(--up);font-weight:600}.down{color:var(--down);font-weight:600}.flat{color:var(--muted)}
.scroll{overflow-x:auto}
details{margin:14px 0}summary{cursor:pointer;color:var(--accent);font-weight:600}
.decision-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:14px}
figure{margin:18px 0}figure img{width:100%;border-radius:10px;border:1px solid var(--line);background:#fff}
figcaption{font-size:.9rem;color:var(--muted);margin-top:6px}
.dates td:first-child{font-weight:600}
dl{margin:0}dt{font-weight:650;margin-top:12px}dd{margin:2px 0 0;color:var(--muted)}
footer{margin-top:50px;font-size:.85rem;color:var(--muted)}
.stale-banner{background:#fff3cd;color:#664d03;border:1px solid #ffecb5;border-radius:8px;
padding:10px 14px;margin:12px 0;font-weight:600}
"""


def _arrow(sig: int) -> str:
    return {1: '<span class="up">↑ more inflation</span>', -1: '<span class="down">↓ less inflation</span>',
            0: '<span class="flat">– neutral</span>'}[sig]


def _num(v: float | None, fmt: str = "{:+.1f}") -> str:
    return "–" if v is None else fmt.format(v)


def _pct_change(s: preview.Series, back: int) -> float | None:
    return (s.last / s.points[-1 - back][1] - 1) * 100 if len(s.points) > back else None


def us_section(curve: pd.DataFrame, spreads: pd.DataFrame, monthly: pd.DataFrame,
               episodes: dict, model: analysis.RecessionModel) -> tuple[str, list[str], str]:
    states = {n: analysis.current_state(spreads[n]) for n in spreads.columns}
    as_of = max(st["date"] for st in states.values())
    rt = model.data["prob_realtime"].dropna()
    prob = rt.iloc[-1]
    target = rt.index[-1] + pd.DateOffset(months=model.horizon)
    peak = rt.loc["2022":]
    peak_month = peak.idxmax()
    peak_target = peak_month + pd.DateOffset(months=model.horizon)
    known = monthly["usrec"].dropna()
    miss = f"Its recent peak was {peak.max():.0%}, reached in {peak_month:%B %Y} for {peak_target:%B %Y}"
    if peak_target in known.index and not known.loc[peak_month:peak_target].any():
        miss += "; no recession came"
    miss += "."
    any_inv = any(st["inverted"] for st in states.values())

    tldr = [f"<b>US yield curve:</b> {'<span class=up>inverted</span>, a classic recession warning' if any_inv else 'the normal way round (not inverted)'}. "
            f"The model puts the chance that the US is in recession in {target:%B %Y} at <b>{prob:.0%}</b>. {miss}"]

    cards = []
    for n, st in states.items():
        description = {
            "2s10s": "10-year minus 2-year yield",
            "3m10y": "10-year minus 3-month yield",
            "ntfs": "18-month forward 3-month rate minus current 3-month yield",
        }[n]
        cards.append(
            f'<div class="stat"><div class="k">{n} spread</div><div class="v">{st["bp"]:+.0f}bp</div>'
            f'<div class="s">{description}. {"Inverted" if st["inverted"] else "Positive"} since '
            f'{st["regime_since"]:%b %Y}. {_num(st["chg_1m_bp"], "{:+.0f}")}bp this month. '
            f'{ordinal(round(st["percentile"]))} percentile vs history.</div></div>')
    cards.append(f'<div class="stat"><div class="k">Recession odds</div><div class="v">{prob:.0%}</div>'
                 f'<div class="s">Chance the US is in recession in {target:%b %Y}, from the 3m10y spread. The chance of one at '
                 f'any point by then is at least as high.</div></div>')

    leads = sorted({round(h["median_lead_months"]) for h in map(analysis.hit_rate, episodes.values())
                    if h["median_lead_months"] is not None})
    warning = f"{leads[0]} to {leads[-1]} months" if len(leads) > 1 else f"{leads[0]} months" if leads else "some months"

    last = curve.dropna(how="all").iloc[-1]
    yrow = "".join(f'<td class="n">{last[t]:.2f}%</td>' for t in ("3m", "2y", "5y", "10y", "30y") if t in last)
    yhead = "".join(f'<th class="n">{t}</th>' for t in ("3m", "2y", "5y", "10y", "30y") if t in last)

    def curve_move(days: int, period: str) -> str:
        move = analysis.curve_regime(curve, days)
        if move is None:
            return f"<p><b>{period}:</b> not enough data</p>"

        def bp(value: float) -> str:
            return f"{value:+.0f}".replace("-", "−")

        return (f"<p><b>{period}: {e(move['label'])}</b>: "
                f"2y {bp(move['d_short_bp'])} bp, 10y {bp(move['d_long_bp'])} bp, "
                f"2s10s {bp(move['d_spread_bp'])} bp</p>")

    rows = []
    for n, eps in episodes.items():
        hr = analysis.hit_rate(eps)
        lead = hr["median_lead_months"]
        gone = analysis.missed_recessions(eps, monthly["usrec"], spreads[n].dropna().index[0])
        missed = ", ".join(f"{m:%b %Y}" for m in gone) or "none"
        rows.append(f"<tr><td><b>{n}</b></td><td class=n>{hr['followed_by_recession']} of {hr['judged']}</td>"
                    f"<td class=n>{hr['recessions_called']}</td><td>{missed}</td>"
                    f"<td class=n>{'–' if lead is None else f'{lead:.0f} months'}</td></tr>")
    eps_rows = "".join(
        f"<tr><td>{ep.start:%b %Y}</td><td>{ep.end:%b %Y}</td><td class=n>{ep.deepest_bp:+.0f}bp</td>"
        f"<td>{'–' if ep.recession_start is None else f'{ep.recession_start:%b %Y}'}</td>"
        f"<td class=n>{'–' if ep.lead_months is None else f'{ep.lead_months:.0f}'}</td><td>{e(ep.outcome)}</td></tr>"
        for ep in episodes["2s10s"])

    bands = analysis.calibration(model, monthly["usrec"])
    band_rows = "".join(
        f"<tr><td>{'under ' + format(b['high'], '.0%') if b['low'] == 0 else format(b['low'], '.0%') + ' or more' if b['high'] == 1 else format(b['low'], '.0%') + ' to ' + format(b['high'], '.0%')}</td>"
        f"<td class=n>{b['months']}</td><td class=n>{'–' if b['share'] is None else format(b['share'], '.0%')}</td></tr>" for b in bands)
    calibrated = (
        "<h3>Can you trust the percentage?</h3>"
        '<div class="scroll"><table><tr><th>Model said</th><th class=n>Months</th>'
        f"<th class=n>In recession {model.horizon} months later</th></tr>{band_rows}</table></div>"
        '<p class="muted"><small>Every month since 1985 whose outcome is known, with the model refitted each time on earlier months only. If the odds '
        "were exact, the last column would fall inside the range in the first. Few recessions, so treat it as a rough check.</small></p>")
    premium = ("" if not (OUT.parent / "term_premium.png").exists() else
               '<figure><img src="term_premium.png" alt="US 10-year term premium">'
               '<figcaption>The term premium: the extra yield investors want for holding a 10-year bond instead of a run of short ones '
               '(Kim-Wright model, Federal Reserve). When it is very low, the curve can invert without a recession being expected. '
               'It is an estimate, and other models give different levels.</figcaption></figure>\n')

    body = f"""
<h2 id="us">1. US yield curve: is a recession coming?</h2>
<p class="muted">Data as of {as_of:%d %B %Y}. Source: FRED (St. Louis Fed), NBER recession dates.</p>
<div class="card"><b>Why this matters.</b> Normally, lending to the US government for 10 years pays more than lending
for 3 months. When that flips (the curve <i>inverts</i>), investors usually expect the Fed to cut rates
because the economy is heading for trouble. It can also happen when they accept unusually little extra pay for lending long. Most US recessions since the 1970s came after an inversion, typically {warning} later.</div>
<div class="stats">{''.join(cards)}</div>
<h3>Today's US yields</h3>
<div class="scroll"><table><tr>{yhead}</tr><tr>{yrow}</tr></table></div>
<h3>Recent 2s10s curve moves</h3>
{curve_move(5, "Past week")}
{curve_move(21, "Past month")}
<p class="muted"><small>Bull/bear describes whether yields fell/rose on average; steepener/flattener describes whether the 2s10s spread widened/narrowed.</small></p>
<figure><img src="spread_history.png" alt="Spread history with recessions shaded">
<figcaption>The 2s10s, 3m10y and near-term forward spreads. Grey bands are recessions. Look for a line dipping below zero
before each band.</figcaption></figure>
<figure><img src="curve_snapshots.png" alt="Yield curve snapshots">
<figcaption>The whole curve today vs earlier dates. Upward sloping is normal; downward sloping is inverted.</figcaption></figure>
<figure><img src="recession_probability.png" alt="Recession probability">
<figcaption>The model's recession odds over time. Past recessions (grey) tend to follow spikes above 30%.</figcaption></figure>
<p>Its in-sample AUC is {model.auc_insample:.2f}; the annual walk-forward out-of-sample AUC is
{model.auc_walk_forward:.2f}. The first measures how well the model fits the history it learned from; the second
tests forecasts made using only information available at the time. 0.5 is chance, and 1.0 is perfect.</p>
{premium}<figure><img src="lead_times.png" alt="Lead times">
<figcaption>How many months each inversion gave before the recession started.</figcaption></figure>
{calibrated}
<h3>Track record</h3>
<div class="scroll"><table><tr><th>Spread</th><th class=n>Inversions followed by recession</th><th class=n>Separate recessions</th><th>Recessions missed</th><th class=n>Typical warning</th></tr>
{''.join(rows)}</table></div>
<p class="muted"><small>Two inversions can come before the same recession, so the number of separate recessions is the fairer count.</small></p>
<h3>Every 2s10s inversion</h3>
<div class="scroll"><table><tr><th>Inverted from</th><th>to</th><th class=n>Deepest</th><th>Recession began</th>
<th class=n>Lead (months)</th><th>Outcome</th></tr>{eps_rows}</table></div>
<p class="muted"><small>An inversion counts as a hit if a recession starts within 36 months. The 2022–24 inversion was
the deepest since the early 1980s, and no recession came in that window.</small></p>
"""
    return body, tldr, f"{as_of:%d %b %Y}"


def uk_section(data: dict, gilt_curve: pd.DataFrame | None = None) -> tuple[str, list[str]]:
    S = {k: v for k, v in data.items() if isinstance(v, preview.Series)}
    cpi, jobs = S.get("CPI headline"), S.get("Unemployment rate")
    mpc = next((d for d in preview.MPC_DATES if d >= datetime.now().date()), None)
    dates = []
    if jobs and jobs.next_release:
        dates.append(("Labour market", jobs.next_release, "Wages and unemployment"))
    if cpi and cpi.next_release:
        dates.append(("CPI inflation", cpi.next_release + ", 07:00", "The month's inflation figure"))
    if mpc:
        dates.append(("Bank of England decision", f"{mpc.day} {mpc:%B %Y}, 12:00", "Interest rate decision"))
    date_rows = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td class=muted>{e(c)}</td></tr>" for a, b, c in dates)

    def ons_rows(names):
        out = []
        for n in names:
            if not (s := S.get(n)):
                continue
            hist = " → ".join(f"{v:.1f}" for _, v in s.points[-4:])
            read = "" if n == "CPI headline" else _arrow(preview.signal(s, 1))
            out.append(f"<tr><td><b>{e(n)}</b><span class=why>{e(WHY[n])}</span></td>"
                       f"<td class=n>{s.last:.1f}%<span class=why>{e(preview.period(s))}</span></td>"
                       f"<td class=n>{hist}</td><td class=n>{_num(s.change(1))}</td><td>{read}</td></tr>")
        return "".join(out)

    mk = []
    for n in ("Bank Rate", "Gilt 5y", "Gilt 10y", "Gilt 20y", "GBP/USD", "Brent ($)"):
        if not (s := S.get(n)):
            continue
        if n in ("GBP/USD", "Brent ($)"):
            val = f"{s.last:.4f}" if n == "GBP/USD" else f"${s.last:.2f}"
            w, m = _num(_pct_change(s, 5), "{:+.1f}%"), _num(_pct_change(s, 21), "{:+.1f}%")
            read = _arrow(preview.signal(s, 21))
        else:
            val = f"{s.last:.2f}%"
            w = _num(None if s.change(5) is None else s.change(5) * 100, "{:+.0f}bp")
            m = _num(None if s.change(21) is None else s.change(21) * 100, "{:+.0f}bp")
            read = ""
        mk.append(f"<tr><td><b>{e(n)}</b><span class=why>{e(WHY[n])}</span></td><td class=n>{val}</td>"
                  f"<td class=n>{w}</td><td class=n>{m}</td><td>{read}</td></tr>")

    ups, downs = preview.tally(S)
    lean = ("more clues point to <b>easing</b> inflation" if downs > ups else
            "more clues point to <b>rising</b> inflation" if ups > downs else "the clues are <b>evenly split</b>")
    tldr = []
    if cpi:
        tldr.append(f"<b>UK inflation</b> is {cpi.last:.1f}% ({preview.period(cpi)}), vs the Bank of England's 2% target. "
                    f"Of the clues below, {downs} point down and {ups} point up: {lean}.")
    if dates:
        tldr.append("<b>Coming up:</b> " + "; ".join(f"{a} on {b.split(',')[0]}" for a, b, _ in dates) + ".")
    errs = data.get("_errors") or []
    err_html = "".join(f"<p class=muted><small>Source unavailable today: {e(x)}</small></p>" for x in errs)

    gilt_regimes = []
    if gilt_curve is not None:
        for days, period in ((5, "past week"), (21, "past month")):
            move, short = boe_days.gilt_regime(gilt_curve, days)
            if move is None:
                gilt_regimes.append(f"<p><b>UK gilts: {period}:</b> not enough data</p>")
            else:
                short_label = "2s10s" if short == "2y" else "5s10s (shortest available)"
                gilt_regimes.append(
                    f"<p><b>UK gilts: {period} — {short_label}, {e(move['label'])}</b>: "
                    f"{short} {move['d_short_bp']:+.0f} bp, 10y {move['d_long_bp']:+.0f} bp, "
                    f"spread {move['d_spread_bp']:+.0f} bp</p>"
                )

    body = f"""
<h2 id="uk">2. UK release preview: where is inflation heading?</h2>
<p class="muted">Sources: ONS (inflation, wages, jobs), Bank of England (Bank Rate, gilt yields), Yahoo Finance (pound, oil).</p>
<div class="card"><b>How to read this.</b> Each row is a clue about the next inflation number. The arrow says which way
the latest move pushes it. The tally is <i>not</i> a forecast: markets only react to the <b>surprise</b>, the gap between
the actual number and what economists expected (the consensus). So check the consensus (the "Forecast" column on
Investing.com's economic calendar), decide whether the clues point above or below it, and write down why.</div>
<h3>Coming up</h3>
<div class="scroll"><table class="dates">{date_rows}</table></div>
<h3>Inflation</h3>
<div class="scroll"><table><tr><th>Measure</th><th class=n>Latest</th><th class=n>Last 4 months</th>
<th class=n>1m change</th><th>Pushes CPI</th></tr>{ons_rows(["CPI headline", "CPI core", "CPI services", "CPI food"])}</table></div>
<h3>Jobs and wages</h3>
<div class="scroll"><table><tr><th>Measure</th><th class=n>Latest</th><th class=n>Last 4 months</th>
<th class=n>1m change</th><th>Pushes CPI</th></tr>{ons_rows(["Pay growth (regular, 3m y/y)", "Pay growth (total, 3m y/y)", "Unemployment rate"])}</table></div>
<h3>Markets</h3>
<div class="scroll"><table><tr><th>Market</th><th class=n>Latest</th><th class=n>1 week</th><th class=n>1 month</th>
<th>Pushes CPI</th></tr>{''.join(mk)}</table></div>
<h3>UK gilt yield curve</h3>
<p>A negative gilt slope means longer-term yields are below shorter-term yields, often because investors expect
interest rates to fall as the economy weakens.</p>
<figure><img src="gilt_slope.png" alt="UK gilt and US Treasury yield-curve slopes since 2000">
<figcaption>UK 10-year minus 5-year and 20-year minus 10-year gilt yields, compared with the US 10-year minus
3-month Treasury spread. Values below zero are inverted.</figcaption></figure>
{''.join(gilt_regimes)}
<div class="card"><b>Tally:</b> {downs} clues point to less inflation, {ups} to more. {lean[0].upper() + lean[1:]}.
Gilt yields are left out of the tally: they mostly follow what traders expect Bank Rate to do, but also move with the
 extra return investors want for lending for longer.</div>
{err_html}
"""
    return body, tldr


def _decision_verdict(results: pd.DataFrame | None, bank: str, tenors: tuple[str, ...],
                      what: str) -> str:
    """The answer first: one row per tenor, then a plain-English reading of it."""
    overall = {} if results is None else results.attrs.get("overall") or {}
    found = [(t, r) for t in tenors if (r := overall.get(t))]
    if not found:
        return ""
    rows = "".join(
        f"<tr><td><b>{e(t)}</b></td><td class=n>{r['mean']:.1f}bp</td>"
        f"<td class=n>{r['ordinary_mean']:.1f}bp</td><td class=n>{e(significance.p_text(r['pvalue']))}</td></tr>" for t, r in found)
    clear = [t for t, r in found if r["pvalue"] < 0.01]
    weak = [t for t, r in found if 0.01 <= r["pvalue"] < 0.05]
    reading = (f"<b>Yes for the {' and '.join(clear)}:</b> bigger moves than on nearby ordinary days, more than "
               "chance easily explains." if clear else "" if weak else "<b>No clear sign</b> of bigger moves than on nearby ordinary days.")
    if weak:
        reading += f" Weaker evidence for the {' and '.join(weak)}."
    hikes = results.loc[results["move_bp"] > 0, f"{tenors[0]}_change_bp"].dropna()
    fell = (f" The {e(tenors[0])} yield <b>fell</b> on {int((hikes < 0).sum())} of {len(hikes)} rises in rates: "
            "what moves it is the surprise. A smaller rise than feared, or hints of fewer to come, can pull yields down." if len(hikes) and (hikes < 0).any() else "")
    return (f'<div class="card"><h3>{e(bank)}: {len(results)} {what}, since {results["date"].min():%b %Y}</h3>'
            '<div class="scroll"><table><tr><th>Yield</th><th class=n>Average move</th>'
            f'<th class=n>Nearby ordinary day</th><th class=n>p-value</th></tr>{rows}</table></div><p>{reading}{fell}</p></div>')


def _announcement_split(split: tuple[pd.DataFrame, pd.Timestamp | None] | None) -> str:
    """How much of the day's gilt move was the announcement. Averages only: the rows are licensed data."""
    if split is None or len(split[0]) < 30:
        return ""
    days, end = split
    stats = boe_windows.explain(days)
    rows = "".join(f"<tr><td><b>{e(t)}</b></td><td class=n>{s['window']:.1f}bp</td><td class=n>{s['day']:.1f}bp</td>"
                   f"<td class=n>{s['r2']:.0%}<span class=why>{s['low']:.0%} to {s['high']:.0%}</span></td></tr>"
                   for t, s in stats.items())
    late = f" The Bank's file ends on {end:%-d %B %Y}, so later decisions aren't covered yet." if end is not None else ""
    return (f'<div class="card"><h3>Was it the announcement, or other news that day?</h3><p>{e(boe_windows.sentence(days, stats))}</p>'
            '<div class="scroll"><table><tr><th>Yield</th><th class=n>Average move around the announcement</th>'
            f'<th class=n>Average move over the whole day</th><th class=n>Share explained (R²)</th></tr>{rows}</table></div>'
            f'<p class="muted"><small>{len(days)} decision days, {days.index.min():%B %Y} to {days.index.max():%B %Y}.{late} '
            'The first column covers short windows around the announcement and the press conference, using a traded bond. '
            'The second is the daily change in the Bank\'s fitted yield curve, so the two never match exactly. '
            f'Source: {e(boe_windows.CITATION)}, <a href="{boe_windows.PAGE}">Bank of England</a>.</small></p></div>')


def decision_days_section(fed_results: pd.DataFrame | None,
                          boe_results: pd.DataFrame | None,
                          boe_split: tuple[pd.DataFrame, pd.Timestamp | None] | None = None) -> str:
    def table(results: pd.DataFrame | None, title: str, tenors: tuple[str, ...],
              rate_label: str, date_column: str) -> str:
        if results is None:
            return f'<div class="card"><h3>{title}</h3><p class="muted">Data unavailable.</p></div>'
        heads = "".join(f'<th class=n>{e(tenor)}</th>' for tenor in tenors)
        rows = []
        for _, row in results.iterrows():
            yields = []
            for tenor in tenors:
                change = row[f"{tenor}_change_bp"]
                test = significance.format_test(
                    row[f"{tenor}_percentile"], row[f"{tenor}_pvalue"], row[f"{tenor}_n"]
                )
                yields.append(
                    f'<td class=n>{change:+.1f}bp<span class=why>{e(test)}</span></td>'
                )
            rows.append(
                f"<tr><td>{pd.Timestamp(row[date_column]):%Y-%m-%d}</td>"
                f'<td class=n>{row["move_bp"]:+.1f}bp {e(rate_label)}</td>'
                + "".join(yields) + "</tr>"
            )
        return (
            f'<div class="card"><h3>{e(title)}</h3><div class="scroll"><table><tr>'
            f"<th>Date</th><th class=n>Policy move</th>{heads}</tr>{''.join(rows)}"
            "</table></div></div>"
        )

    return f"""
<h2 id="decisions">3. Do yields move more on central-bank decision days?</h2>
<p class="muted">Average size of the move, up or down, from the close before to the close on the day.</p>
{_decision_verdict(fed_results, "Federal Reserve", ("2y", "10y"), "rate changes")}
{_decision_verdict(boe_results, "Bank of England", ("5y", "10y", "20y"), "decisions (rate changes, plus every meeting from 2020)")}
{_announcement_split(boe_split)}
<p class="muted"><small>Decisions bunch in jumpy periods such as 2008 and 2022–23, so each one is compared only with
ordinary days up to 60 trading days either side. The p-value is how often 10,000 random picks of those days average a move
at least as big. Meetings not counted above are treated as ordinary days, and closing yields include any other news that
day.</small></p>
<details><summary>Every decision, with its own test</summary>
<p class="muted">Each move is compared with 10,000 resamples of ordinary business-day moves in the same tenor since the
first decision listed; n is the number of ordinary daily moves. Many tests are being run, so a few low p-values are
expected by chance.</p>
<div class="decision-grid">
{table(fed_results, "Federal Reserve", ("2y", "10y"), "Fed", "date")}
{table(boe_results, "Bank of England", ("5y", "10y", "20y"), "Bank Rate", "date")}
</div></details>
"""


def about_section(model: analysis.RecessionModel | None, episodes: dict) -> str:
    """What was built and how well it holds up, for a reader with one minute."""
    if model is None:
        return ""
    judged = analysis.hit_rate(episodes["3m10y"])
    return f"""
<div class="card"><b>How it was tested</b><ul>
<li><b>Question:</b> does the gap between 10-year and 3-month US yields warn of a recession a year ahead?</li>
<li><b>Test:</b> a one-variable probit model, refitted year by year on only what had already happened by then.</li>
<li><b>Result:</b> it ranks recession months above calm ones {model.auc_walk_forward:.0%} of the time on data it had not
seen, against {model.auc_insample:.0%} on data it had and 50% for guessing. {judged['followed_by_recession']} of {judged['judged']}
inversions of that gap were followed by a recession within 36 months (counting {judged["recessions_called"]} separate recession{"" if judged["recessions_called"] == 1 else "s"}).</li>
<li><b>Limits:</b> few recessions to learn from, one input, and it gave high odds for 2024, when no recession came.
<a href="{REPO}/blob/main/docs/method.md">Full method</a> · <a href="{REPO}">Code and tests</a></li></ul></div>
"""


def japan_section(curve: pd.DataFrame) -> tuple[str, str]:
    slope = (curve["10y"] - curve["2y"]).mul(100)
    history = slope.loc[slope.index >= pd.Timestamp("2000-01-01")].dropna()
    if history.empty:
        raise ValueError("Japan JGB data contains no complete 2y-10y observations since 2000")
    current = history.iloc[-1]
    percentile = (history < current).mean() * 100
    finding = (f"Japan's current 10y-2y JGB slope is <b>{current:+.0f}bp</b>, at the "
               f"<b>{ordinal(round(percentile))} percentile</b> since 2000.")
    body = f"""
<h2 id="japan">4. Japan: JGB curve</h2>
<p class="muted">Daily 2-year, 10-year and 30-year Japanese government bond yields. Source: Japan Ministry of Finance.</p>
<figure><img src="japan_curve.png" alt="Japanese government bond yields at 2, 10, and 30 years since 2000">
<figcaption>The 2-year, 10-year and 30-year JGB yields over time.</figcaption></figure>
<p>{finding}</p>
"""
    return body, finding


def _gap_with_us(curve: pd.DataFrame, japan_curve: pd.DataFrame) -> str:
    try:
        return japan_gap.section(japan_gap.gap(curve["10y"], japan_curve["10y"]))
    except (KeyError, IndexError, ValueError):  # keep the rest of the Japan section
        return ""


def render(us: tuple[str, list[str], str] | None, uk: tuple[str, list[str]] | None,
           as_of: date, stale: bool = False,
           japan: tuple[str, str] | None = None, decisions: str = "", about: str = "",
           real: str = "", real_finding: str = "") -> str:
    now = datetime.now(timezone.utc)
    tldr = (us[1] if us else []) + (uk[1] if uk else []) + ([japan[1]] if japan else []) + ([real_finding] if real_finding else [])
    gloss = "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in GLOSSARY)
    stale_banner = (f'<div class="stale-banner" role="status">Data may be stale: last observation '
                    f'{as_of:%d %B %Y}</div>' if stale else "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Macro Monitor: US, UK and Japan yields</title>
<meta name="description" content="{DESCRIPTION}">
<link rel="canonical" href="{SITE}"><meta property="og:type" content="website"><meta property="og:url" content="{SITE}">
<meta property="og:title" content="Macro Monitor: US, UK and Japan yields"><meta property="og:description" content="{DESCRIPTION}">
<meta property="og:image" content="{SITE}recession_probability.png"><meta name="twitter:card" content="summary_large_image">
<style>{CSS}</style></head><body><main>
<h1>Macro Monitor</h1>
<p>{DESCRIPTION}</p>
<p class="muted">Data as of {as_of:%d %B %Y} · built {now:%d %b %Y, %H:%M UTC}</p>
{stale_banner}
<nav><a href="#us">US yield curve</a><a href="#uk">UK preview</a><a href="#decisions">Decision days</a><a href="#japan">Japan JGB curve</a>
{'<a href="#real">Real yields</a>' if real else ""}
<a href="#glossary">Glossary</a><a href="{REPO}">Code</a></nav>
<div class="card tldr"><b>The 30-second version</b><ul>{''.join(f'<li>{t}</li>' for t in tldr)}</ul></div>
{about}
{us[0] if us else '<p class=muted>US data unavailable today.</p>'}
{uk[0] if uk else '<p class=muted>UK data unavailable today.</p>'}
{decisions}
{japan[0] if japan else '<p class=muted>Japan JGB data unavailable today.</p>'}
{real}
<h2 id="glossary">Glossary</h2><div class="card"><dl>{gloss}</dl></div>
<footer>Built by <code>ycm site</code> from <a href="{REPO}">kayesixx/yield-curve-monitor</a>.
For learning, not investment advice. Data: FRED, NBER, ONS, Bank of England, MOF Japan, Yahoo Finance.</footer>
</main></body></html>
"""


def build(curve, spreads, monthly, episodes, model, out: Path = OUT,
          japan_curve: pd.DataFrame | None = None,
          gilt_curve: pd.DataFrame | None = None,
          fed_decisions: pd.DataFrame | None = None,
          boe_decisions: pd.DataFrame | None = None,
          boe_split: tuple[pd.DataFrame, pd.Timestamp | None] | None = None,
          real_section: str = "", real_finding: str = "") -> Path:
    us = us_section(curve, spreads, monthly, episodes, model)
    as_of = curve.dropna(how="all").index[-1].date()
    try:
        uk = uk_section(preview.fetch_all(), gilt_curve)
    except Exception:  # the US half still publishes if every UK source is down
        uk = None
    japan = None
    stale = False
    if japan_curve is not None:
        try:
            japan = japan_section(japan_curve)
            japan = japan[0] + _gap_with_us(curve, japan_curve), japan[1]
            japan_as_of = japan_curve.dropna(subset=["2y", "10y"]).index[-1].date()
            stale = is_stale(japan_as_of)
        except (IndexError, ValueError):
            japan = None
    out.parent.mkdir(exist_ok=True)
    decisions = decision_days_section(fed_decisions, boe_decisions, boe_split)
    out.write_text(render(us, uk, as_of, stale or is_stale(as_of), japan, decisions,
                          about_section(model, episodes), real_section, real_finding))
    (out.parent / ".nojekyll").touch()
    return out
