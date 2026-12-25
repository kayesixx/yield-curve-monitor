"""The gap between US and Japanese 10-year yields since the Bank of Japan began raising rates."""

from __future__ import annotations

import pandas as pd

# Each date the Bank of Japan raised its policy rate, and the new level in percent.
# Source: https://www.boj.or.jp/en/mopo/mpmdeci/ ("Change in the Guideline for Money Market
# Operations"). The March 2024 level was a range of 0 to 0.1; before it the rate was -0.1.
# Add a line when it next moves.
BOJ_RISES = {
    "2024-03-19": 0.1,
    "2024-07-31": 0.25,
    "2025-01-24": 0.5,
    "2025-12-19": 0.75,
    "2026-06-16": 1.0,
    "2026-09-18": 1.25,
    "2026-12-18": 1.5,
}


def gap(us_10y: pd.Series, jgb_10y: pd.Series) -> pd.DataFrame:
    """US, Japan and US-minus-Japan 10-year yields (%), on days when both markets have a figure."""
    both = pd.concat({"us": us_10y, "japan": jgb_10y}, axis=1, sort=True).dropna()
    both["gap"] = both["us"] - both["japan"]
    return both


def since_first_rise(levels: pd.DataFrame) -> dict | None:
    """Change in basis points from the last shared day before the first rise to the latest one.

    ``gap`` always equals ``us`` minus ``japan``, so the two show which side did the moving.
    """
    before = levels.loc[levels.index < pd.Timestamp(min(BOJ_RISES))]
    if before.empty or levels.index[-1] <= before.index[-1]:
        return None
    start, end = before.iloc[-1], levels.iloc[-1]
    change = (end - start) * 100
    return {"from": before.index[-1], "to": levels.index[-1], "start": start["gap"], "end": end["gap"],
            "us": change["us"], "japan": change["japan"], "gap": change["gap"]}


def rises_in(levels: pd.DataFrame) -> list[pd.Timestamp]:
    """The rises that fall inside the data, for marking on the chart."""
    return [d for d in map(pd.Timestamp, BOJ_RISES) if levels.index[0] <= d <= levels.index[-1]]


def finding(levels: pd.DataFrame) -> str:
    s = since_first_rise(levels)
    if s is None:
        return ""
    n = len([d for d in rises_in(levels) if d > s["from"]])

    def moved(bp: float) -> str:
        return "did not move" if round(bp) == 0 else f"{'rose' if bp > 0 else 'fell'} {abs(bp):.0f}bp"

    return (f"On {s['from']:%-d %B %Y}, before the Bank of Japan's first rise, US 10-year yields were "
            f"<b>{s['start']:.2f} points</b> above Japan's. On {s['to']:%-d %B %Y}, after {n} "
            f"rise{'' if n == 1 else 's'}, the gap was <b>{s['end']:.2f} points</b>. Over that time "
            f"Japan's yield {moved(s['japan'])} and the US yield {moved(s['us'])}.")


def section(levels: pd.DataFrame) -> str:
    text = finding(levels)
    if not text:
        return ""
    return f"""
<h3 id="japan-gap">The gap with US yields</h3>
<figure><img src="us_japan_gap.png" alt="US minus Japanese 10-year yields, with Bank of Japan rate rises marked">
<figcaption>US minus Japanese 10-year government bond yields. Dotted lines are Bank of Japan rate rises.</figcaption></figure>
<p>{text}</p>
<p class="muted">A smaller gap gives investors less extra yield for holding US bonds instead of Japanese ones, before any
move in the yen or the cost of protecting against it. The dotted lines show when rates rose, not what caused each move: US news moves the gap too.
Sources: FRED, Japan Ministry of Finance, Bank of Japan.</p>
"""
