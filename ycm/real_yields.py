"""10-year nominal, real, and breakeven Treasury yields."""

from __future__ import annotations

import pandas as pd

from . import data

SERIES = {
    "nominal": "DGS10",
    "real": "DFII10",
    "breakeven": "T10YIE",
}
START = pd.Timestamp("2003-01-01")


def calculate(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float | str]]:
    """Return complete yield observations since 2003 and a latest-period summary."""
    columns = list(SERIES)
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing yield columns: {', '.join(sorted(missing))}")

    yields = frame.loc[:, columns].sort_index().loc[START:].dropna()
    if yields.empty:
        raise ValueError("No complete real-yield observations since 2003")

    latest_date = yields.index[-1]
    latest = {name: float(yields[name].iloc[-1]) for name in columns}
    summary: dict[str, float | str] = dict(latest)
    for period, months in (("1m", 1), ("1y", 12)):
        target = latest_date - pd.DateOffset(months=months)
        position = yields.index.searchsorted(target, side="right") - 1
        if position < 0:
            raise ValueError(f"Insufficient history for a {period} change")
        for name in columns:
            change = (latest[name] - float(yields[name].iloc[position])) * 100
            summary[f"{name}_chg_{period}_bp"] = change

    real_change = float(summary["real_chg_1m_bp"])
    breakeven_change = float(summary["breakeven_chg_1m_bp"])
    if abs(real_change) > abs(breakeven_change):
        summary["driver_1m"] = "real yields"
    elif abs(breakeven_change) > abs(real_change):
        summary["driver_1m"] = "breakeven inflation"
    else:
        summary["driver_1m"] = "both components equally"
    return yields, summary


def fetch(**kwargs) -> tuple[pd.DataFrame, dict[str, float | str]]:
    """Fetch the FRED series and calculate their levels and changes."""
    fetched = data.fetch_many(list(SERIES.values()), **kwargs)
    frame = pd.DataFrame({name: fetched[series_id] for name, series_id in SERIES.items()})
    return calculate(frame)


def format_summary(summary: dict[str, float | str]) -> str:
    """Format the latest levels and the component driving the monthly move."""
    driver = str(summary["driver_1m"])
    if driver == "real yields":
        driver_change = float(summary["real_chg_1m_bp"])
    elif driver == "breakeven inflation":
        driver_change = float(summary["breakeven_chg_1m_bp"])
    else:
        return (
            f"10y at {float(summary['nominal']):.2f}%: "
            f"real {float(summary['real']):.2f}% + "
            f"breakeven {float(summary['breakeven']):.2f}%. "
            f"Last month's {float(summary['nominal_chg_1m_bp']):+.0f}bp "
            "was split equally between real yields and breakeven inflation"
        )
    return (
        f"10y at {float(summary['nominal']):.2f}%: "
        f"real {float(summary['real']):.2f}% + "
        f"breakeven {float(summary['breakeven']):.2f}%. "
        f"Last month's {float(summary['nominal_chg_1m_bp']):+.0f}bp came mostly "
        f"from {driver} ({driver_change:+.0f}bp)"
    )
