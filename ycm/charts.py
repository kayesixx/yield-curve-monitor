"""Static PNG charts for the README and the daily report."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.dates as mdates  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from . import analysis  # noqa: E402
from .data import TENORS  # noqa: E402

# Palette: validated categorical slots 1-3 plus neutral chrome (light surface)
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INVERTED = "#e34948"
RECESSION = "#ebeae4"

plt.rcParams.update({
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "font.family": "sans-serif",
    "font.size": 10,
    "text.color": INK,
    "axes.labelcolor": INK_2,
    "axes.edgecolor": AXIS,
    "axes.linewidth": 0.8,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.titlepad": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelcolor": INK_2,
    "ytick.labelcolor": INK_2,
    "legend.frameon": False,
    "legend.fontsize": 9,
})

SPREAD_TITLES = {
    "2s10s": "10-year minus 2-year (2s10s)",
    "3m10y": "10-year minus 3-month (3m10y)",
    "ntfs": "18-month forward 3-month rate minus current 3-month yield (NTFS)",
}


def _shade_recessions(ax, usrec: pd.Series, start=None) -> None:
    for s, e in analysis.recession_periods(usrec):
        e = e + pd.offsets.MonthEnd(0)
        if start is not None and e < start:
            continue
        ax.axvspan(s, e, color=RECESSION, lw=0, zorder=0)


def _source(fig, text: str) -> None:
    fig.text(0.01, 0.005, text, fontsize=8, color=MUTED, ha="left", va="bottom")


def spread_history(spreads: pd.DataFrame, usrec: pd.Series, path: Path) -> Path:
    cols = list(spreads.columns)
    fig, axes = plt.subplots(len(cols), 1, figsize=(11, 3.4 * len(cols)), sharex=True)
    axes = np.atleast_1d(axes)
    for ax, col in zip(axes, cols):
        s = spreads[col].dropna()
        _shade_recessions(ax, usrec, start=s.index[0])
        ax.fill_between(s.index, s.values, 0, where=s.values < 0, color=INVERTED,
                        alpha=0.35, lw=0, interpolate=True)
        ax.plot(s.index, s.values, color=BLUE, lw=1.1)
        ax.axhline(0, color=INK_2, lw=0.8)
        ax.set_title(SPREAD_TITLES.get(col, col))
        ax.set_ylabel("basis points")
        last_d, last_v = s.index[-1], s.iloc[-1]
        ax.plot([last_d], [last_v], "o", ms=5, color=BLUE, mec=SURFACE, mew=1.5)
        ax.annotate(f"{round(float(last_v), 1):+.0f} bp\n{last_d:%d %b %Y}", (last_d, last_v),
                    xytext=(8, 0), textcoords="offset points", va="center",
                    fontsize=9, color=INK)
    axes[0].legend(
        handles=[Line2D([], [], color=BLUE, lw=1.5, label="Spread"),
                 Patch(color=INVERTED, alpha=0.35, label="Inverted (spread < 0)"),
                 Patch(color=RECESSION, label="NBER recession")],
        loc="upper left", ncol=3, bbox_to_anchor=(0, 1.0))
    axes[-1].xaxis.set_major_locator(mdates.YearLocator(5))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[-1].set_xlim(right=spreads.index[-1] + pd.DateOffset(years=3))
    fig.suptitle("US Treasury yield-curve spreads", x=0.01, ha="left",
                 fontsize=14, fontweight="bold")
    _source(fig, "Source: FRED (DGS1, DGS2, DGS3MO, DGS10, USREC). Recessions dated by NBER.")
    fig.tight_layout(rect=(0, 0.02, 1, 0.98))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def gilt_slope(spreads_uk: pd.DataFrame, us_spreads: pd.DataFrame, path: Path) -> Path:
    """Compare UK gilt slopes with the US 10-year minus 3-month spread."""
    fig, ax = plt.subplots(figsize=(11, 4.8))
    lines = (
        (spreads_uk["10y-5y"], "UK 10y-5y", BLUE),
        (spreads_uk["20y-10y"], "UK 20y-10y", ORANGE),
        (us_spreads["3m10y"], "US 10y-3m", AQUA),
    )
    start = pd.Timestamp("2000-01-01")
    for series, label, color in lines:
        series = series.loc[series.index >= start].dropna()
        ax.plot(series.index, series.values, lw=1.1, color=color, label=label)
    ax.axhline(0, color=INK_2, lw=0.8)
    ax.set_xlim(left=start)
    ax.set_ylabel("basis points")
    ax.set_title("UK gilt and US Treasury yield-curve slopes")
    ax.legend(loc="upper left", ncol=3)
    ax.xaxis.set_major_locator(mdates.YearLocator(5))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _source(fig, "Source: Bank of England, FRED.")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def japan_curve(curve: pd.DataFrame, path: Path) -> Path:
    """Plot the Japanese 2-, 10-, and 30-year government bond yields."""
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for tenor, label, color in (("2y", "2-year JGB", BLUE), ("10y", "10-year JGB", ORANGE),
                                ("30y", "30-year JGB", AQUA)):
        series = curve.loc[curve.index >= pd.Timestamp("2000-01-01"), tenor].dropna()
        ax.plot(series.index, series.values, lw=1.1, color=color, label=label)
    ax.set_ylabel("yield (%)")
    ax.set_title("Japan: JGB yield curve")
    ax.legend(loc="upper left", ncol=3)
    ax.xaxis.set_major_locator(mdates.YearLocator(5))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _source(fig, "Source: Japan Ministry of Finance.")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def us_japan_gap(levels: pd.DataFrame, rises: list[pd.Timestamp], path: Path) -> Path:
    """Plot the US minus Japan 10-year yield gap since 2022, marking Bank of Japan rate rises."""
    fig, ax = plt.subplots(figsize=(11, 4.8))
    shown = levels.loc[levels.index >= pd.Timestamp("2022-01-01"), "gap"]
    ax.plot(shown.index, shown.values, lw=1.4, color=BLUE, label="US minus Japan, 10-year yield")
    for i, day in enumerate(rises):
        ax.axvline(day, color=ORANGE, lw=1, ls=":", label="Bank of Japan rate rise" if i == 0 else None)
    ax.set_ylim(bottom=min(0, shown.min()))
    ax.set_ylabel("percentage points")
    ax.set_title("US minus Japanese 10-year yields")
    ax.legend(loc="lower left", ncol=2)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _source(fig, "Source: FRED, Japan Ministry of Finance, Bank of Japan.")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def real_breakeven(yields: pd.DataFrame, path: Path) -> Path:
    """Plot 10-year real and breakeven yields with nominal yield overlaid."""
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for column, label, color, style in (
        ("real", "10y real yield (DFII10)", BLUE, "-"),
        ("breakeven", "10y breakeven inflation (T10YIE)", ORANGE, "-"),
        ("nominal", "10y nominal yield (DGS10)", INK_2, "--"),
    ):
        series = yields[column].dropna()
        ax.plot(series.index, series.values, lw=1.2, color=color, ls=style, label=label)
    ax.set_ylabel("yield (%)")
    ax.set_title("10-year Treasury yield: real yield and breakeven inflation")
    ax.legend(loc="upper left", ncol=3)
    ax.xaxis.set_major_locator(mdates.YearLocator(5))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _source(fig, "Source: FRED (DGS10, DFII10, T10YIE).")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def term_premium(history: pd.DataFrame, usrec: pd.Series, path: Path) -> Path:
    """Plot the Kim-Wright 10-year term premium since 1990."""
    series = history["term_premium"].dropna()
    fig, ax = plt.subplots(figsize=(11, 4.8))
    _shade_recessions(ax, usrec, start=series.index[0])
    ax.plot(series.index, series.values, lw=1.1, color=BLUE)
    ax.axhline(0, color=INK_2, lw=0.8)
    last_date, last_value = series.index[-1], series.iloc[-1]
    ax.plot([last_date], [last_value], "o", ms=5, color=BLUE, mec=SURFACE, mew=1.5)
    ax.annotate(f"{last_value:.2f}%\n{last_date:%d %b %Y}", (last_date, last_value),
                xytext=(8, 0), textcoords="offset points", va="center",
                fontsize=9, color=INK)
    ax.set_ylabel("percent")
    ax.set_title("10-year Treasury term premium (Kim-Wright)")
    ax.xaxis.set_major_locator(mdates.YearLocator(5))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(right=series.index[-1] + pd.DateOffset(years=2))
    ax.legend(handles=[Line2D([], [], color=BLUE, lw=1.5, label="Term premium"),
                       Patch(color=RECESSION, label="NBER recession")],
              loc="upper left", ncol=2)
    _source(fig, "Source: FRED (THREEFYTP10, THREEFY10). "
                 "Expectations component = THREEFY10 − THREEFYTP10. "
                 "Recessions dated by NBER.")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def curve_snapshots(curve: pd.DataFrame, spreads: pd.DataFrame, path: Path) -> Path:
    """Today's curve vs 1 and 2 years ago, plus the most inverted day on record."""
    labels = list(TENORS)
    x = np.arange(len(labels))
    full = curve.dropna(subset=labels)
    today = full.index[-1]

    def nearest(date):
        return full.index[full.index.get_indexer([date], method="pad")[0]]

    snaps = [
        (today, f"Latest ({today:%d %b %Y})", BLUE, 2.2),
        (nearest(today - pd.DateOffset(years=1)), "1 year earlier", ORANGE, 1.6),
        (nearest(today - pd.DateOffset(years=2)), "2 years earlier", AQUA, 1.6),
    ]
    deep = spreads.loc[full.index, "2s10s"].idxmin()
    snaps.append((deep, f"Deepest 2s10s inversion since 2001 ({deep:%b %Y})", MUTED, 1.2))

    fig, ax = plt.subplots(figsize=(10, 5.2))
    for date, label, color, lw in reversed(snaps):
        y = full.loc[date, labels].to_numpy(dtype=float)
        ax.plot(x, y, color=color, lw=lw, label=label, marker="o", ms=4,
                mec=SURFACE, mew=1)
        ax.annotate(f"{y[-1]:.2f}%", (x[-1], y[-1]), xytext=(8, 0),
                    textcoords="offset points", va="center", fontsize=9, color=INK_2)
    ax.set_xticks(x, labels)
    ax.set_xlim(-0.3, len(labels) - 0.3)
    ax.set_xlabel("maturity")
    ax.set_ylabel("yield (%)")
    ax.set_title("US Treasury yield curve: now vs. the past", pad=48)
    handles, lab = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], lab[::-1], loc="lower left", bbox_to_anchor=(0, 1.0),
              ncol=2, borderaxespad=0.2)
    _source(fig, "Source: FRED constant-maturity Treasury yields (DGS1MO to DGS30). "
                 "1-month bill data begins Aug 2001.")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def recession_probability(model: analysis.RecessionModel, usrec: pd.Series, path: Path) -> Path:
    d = model.data
    start = pd.Timestamp("1960-01-01")
    d = d.loc[start:]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    _shade_recessions(ax, usrec, start=start)
    ax.plot(d.index, d["prob_insample"] * 100, color=MUTED, lw=1,
            label="Fitted on full history (in-sample)")
    ax.plot(d.index, d["prob_realtime"] * 100, color=BLUE, lw=1.6,
            label=f"Real-time: refitted each month on data known then (from {model.realtime_from:%Y})")
    ax.plot(d.index, d["prob_walk_forward"] * 100, color=BLUE, lw=1.4, ls="--",
            label="Out of sample")
    ax.axhline(30, color=INK_2, lw=0.8)
    ax.annotate("30% reference level", (d.index[0], 30),
                xytext=(4, 4), textcoords="offset points", fontsize=8, color=INK_2)
    last = d["prob_realtime"].dropna()
    ld, lv = last.index[-1], last.iloc[-1] * 100
    ax.plot([ld], [lv], "o", ms=5, color=BLUE, mec=SURFACE, mew=1.5)
    target = ld + pd.DateOffset(months=model.horizon)
    ax.annotate(f"{lv:.0f}%\nfor {target:%b %Y}", (ld, lv), xytext=(8, 0),
                textcoords="offset points", va="center", fontsize=9)
    ax.set_ylim(0, 100)
    ax.set_xlim(right=d.index[-1] + pd.DateOffset(years=4))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.set_title(f"Probability of a US recession {model.horizon} months ahead, "
                 "from the 3m10y spread (probit model)")
    ax.legend(handles=ax.get_legend_handles_labels()[0] + [Patch(color=RECESSION, label="NBER recession")],
              loc="upper left", ncol=1)
    _source(fig, "Monthly GS10 minus TB3MS (bill converted to bond-equivalent yield). "
                 "Method follows Estrella & Mishkin (1996) / NY Fed.")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def lead_times(episodes_by_spread: dict[str, list[analysis.Episode]], path: Path) -> Path:
    """One bar per inversion episode: months until the next recession began."""
    names = list(episodes_by_spread)
    fig, axes = plt.subplots(1, len(names), figsize=(11, 4.6), sharex=True)
    axes = np.atleast_1d(axes)
    xmax = max((e.lead_months or 0) for eps in episodes_by_spread.values() for e in eps) + 8
    for ax, name in zip(axes, names):
        eps = episodes_by_spread[name]
        y = np.arange(len(eps))[::-1]
        for yi, e in zip(y, eps):
            label = f"{e.start:%b %Y}"
            if e.outcome == "recession":
                ax.barh(yi, e.lead_months, height=0.55, color=BLUE)
                ax.annotate(f"{e.lead_months:.0f} mo", (e.lead_months, yi), xytext=(4, 0),
                            textcoords="offset points", va="center", fontsize=9)
            else:
                ax.annotate(e.outcome, (0, yi), xytext=(4, 0), textcoords="offset points",
                            va="center", fontsize=9, color=INVERTED if e.outcome == "no recession" else MUTED,
                            fontweight="bold")
            ax.text(-0.02, yi, label, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=9, color=INK_2)
        ax.set_yticks([])
        ax.set_ylim(-0.6, len(eps) - 0.4)
        ax.grid(axis="y", visible=False)
        ax.set_xlim(0, xmax)
        ax.set_xlabel("months from first inversion to recession start")
        ax.set_title({"ntfs": "Near-term forward (NTFS)"}.get(name, SPREAD_TITLES.get(name, name)), fontsize=11)
    fig.suptitle("How far ahead did each inversion warn?", x=0.01, ha="left",
                 fontsize=14, fontweight="bold")
    _source(fig, "Episode = inversions at least 10 trading days long, merged if under 60 days apart. "
                 "Recession must start within 36 months.")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    fig.subplots_adjust(wspace=0.3)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
