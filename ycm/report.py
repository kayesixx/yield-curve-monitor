"""Markdown findings report, also spliced into the README between markers."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import analysis, boe_days
from .data import PROJECT_DIR
from .formatting import ordinal

START, END = "<!-- FINDINGS:START -->", "<!-- FINDINGS:END -->"


def _fmt_bp(v):
    return "–" if v is None else f"{v:+.0f}"


def _md_table(rows: list[list], header: list[str]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def findings(curve: pd.DataFrame, spreads: pd.DataFrame, episodes: dict[str, list[analysis.Episode]],
             model: analysis.RecessionModel, usrec: pd.Series,
             gilt_curve: pd.DataFrame | None = None) -> str:
    lines = []
    states = {n: analysis.current_state(spreads[n]) for n in spreads.columns}
    as_of = max(st["date"] for st in states.values())
    lines.append(f"_Data as of {as_of:%d %B %Y}. Regenerate with `ycm run`._\n")

    move = analysis.curve_regime(curve, 21)
    lines.append("### Past month’s 2s10s move\n")
    if move is None:
        lines.append("Not enough data to classify the curve move.\n")
    else:
        lines.append(f"**{move['label']}**: 2y {move['d_short_bp']:+.0f} bp, "
                     f"10y {move['d_long_bp']:+.0f} bp, "
                     f"2s10s {move['d_spread_bp']:+.0f} bp.\n")

    lines.append("### UK gilt curve moves\n")
    if gilt_curve is None:
        lines.append("UK gilt curve data is unavailable.\n")
    else:
        for days, period in ((5, "past week"), (21, "past month")):
            gilt_move, short = boe_days.gilt_regime(gilt_curve, days)
            if gilt_move is None:
                lines.append(f"**UK gilts: {period}:** not enough data.\n")
            else:
                short_label = "2s10s" if short == "2y" else "5s10s (shortest available)"
                lines.append(
                    f"**UK gilts: {period} — {short_label}, {gilt_move['label']}**: "
                    f"{short} {gilt_move['d_short_bp']:+.0f} bp, "
                    f"10y {gilt_move['d_long_bp']:+.0f} bp, "
                    f"spread {gilt_move['d_spread_bp']:+.0f} bp.\n"
                )

    lines.append("### Where the curve is now\n")
    rows = []
    for n, st in states.items():
        regime = "**inverted**" if st["inverted"] else "positive"
        rows.append([n, f"{st['bp']:+.0f} bp", _fmt_bp(st["chg_1w_bp"]), _fmt_bp(st["chg_1m_bp"]),
                     _fmt_bp(st["chg_1y_bp"]), f"{regime} since {st['regime_since']:%b %Y}",
                     ordinal(round(st["percentile"]))])
    lines.append(_md_table(rows, ["Spread", "Level", "1w Δ", "1m Δ", "1y Δ", "Regime",
                                  "Percentile vs history"]))

    rt = model.data["prob_realtime"].dropna()
    target = rt.index[-1] + pd.DateOffset(months=model.horizon)
    peak = rt.loc["2022":]
    lines.append(
        f"\n**Recession probability ({model.horizon} months ahead):** {rt.iloc[-1]:.0%} for "
        f"{target:%B %Y} (real-time probit on the 3m10y spread). This cycle's peak was "
        f"{peak.max():.0%} in {peak.idxmax():%B %Y}.\n")

    lines.append("### Track record of inversions\n")
    for n, eps in episodes.items():
        hr = analysis.hit_rate(eps)
        first = spreads[n].dropna().index[0]
        missed = analysis.missed_recessions(eps, usrec, first)
        lead = hr["median_lead_months"]
        lines.append(
            f"**{n}** (daily data since {first:%Y}): {hr['followed_by_recession']} of {hr['judged']} "
            f"inversion episodes were followed by a recession within 36 months, calling "
            f"{hr['recessions_called']} separate recessions"
            + (f"; median warning {lead:.0f} months (range {hr['min_lead_months']:.0f}–"
               f"{hr['max_lead_months']:.0f})" if lead is not None else "")
            + (f". Missed: {', '.join(f'{m:%b %Y}' for m in missed)}." if missed else ". No recession missed.")
            + "\n")
        rows = [[f"{e.start:%b %Y}", f"{e.end:%b %Y}", e.inverted_days, f"{e.deepest_bp:+.0f} bp",
                 f"{e.recession_start:%b %Y}" if e.recession_start is not None else "–",
                 f"{e.lead_months:.0f}" if e.lead_months is not None else "–", e.outcome]
                for e in eps]
        lines.append(_md_table(rows, ["Inverted from", "to", "Inverted days", "Deepest",
                                      "Recession began", "Lead (months)", "Outcome"]))
        lines.append("")

    f = model.fit
    lines.append("### Recession model\n")
    lines.append(
        f"Probit: P(recession in t+{model.horizon}) = Φ({f.alpha:.2f} {f.beta:+.2f} × spread), "
        f"spread in percentage points; slope t-stat {f.beta / f.se_beta:.1f} (overstated: neighbouring months are nearly the same observation), "
        f"McFadden pseudo-R² {f.pseudo_r2:.2f}, n = {f.n} months. "
        f"Ranking skill (AUC): {model.auc_insample:.2f} in-sample, "
        f"{model.auc_walk_forward:.2f} walk-forward out of sample, and "
        f"{model.auc_realtime:.2f} real-time since {model.realtime_from:%Y} "
        f"(0.5 = coin flip, 1 = perfect).")

    # Verify (not assume) how the 30% line has behaved before past recessions
    m = model.data
    rows = []
    for s, _ in analysis.recession_periods(usrec):
        if s < model.realtime_from + pd.DateOffset(months=model.horizon):
            continue
        window = m.loc[s - pd.DateOffset(months=model.horizon + 12): s - pd.DateOffset(months=1), "prob_realtime"]
        if window.dropna().empty:
            continue
        rows.append([f"{s:%b %Y}", f"{window.max():.0%}", "yes" if window.max() >= 0.30 else "no"])
    if rows:
        lines.append("\nPeak real-time probability in the 2 years before each recession:\n")
        lines.append(_md_table(rows, ["Recession began", "Peak probability", "Crossed 30%?"]))
    return "\n".join(lines) + "\n"


def write(text: str, out: Path = PROJECT_DIR / "reports" / "latest.md",
          readme: Path = PROJECT_DIR / "README.md") -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("# Yield curve monitor: latest findings\n\n" + text)
    if readme.exists():
        body = readme.read_text()
        if START in body and END in body:
            new = re.sub(re.escape(START) + r".*?" + re.escape(END),
                         lambda _: f"{START}\n{text}{END}", body, flags=re.S)
            readme.write_text(new)
    return out
