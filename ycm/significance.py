"""Empirical ordinary-day comparisons for central-bank decision moves."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .formatting import ordinal


def add_ordinary_day_significance(
    events: pd.DataFrame,
    yields: pd.DataFrame,
    tenors: tuple[str, ...],
    *,
    draws: int = 10_000,
    seed: int = 42,
) -> pd.DataFrame:
    """Add per-event absolute-move percentiles and two-sided empirical p-values."""
    out = events.copy()
    rng = np.random.default_rng(seed)
    event_dates = pd.to_datetime(out["after_date"]).dt.normalize() if not out.empty else pd.Series(
        dtype="datetime64[ns]"
    )

    overall = {}
    for tenor in tenors:
        daily_moves = yields[tenor].dropna().sort_index().diff().dropna().mul(100)
        daily_moves.index = pd.to_datetime(daily_moves.index).normalize()
        if len(event_dates):  # same era only: 1980s volatility would swamp recent decisions
            daily_moves = daily_moves.loc[daily_moves.index >= event_dates.min()]
        ordinary_days = daily_moves.loc[~daily_moves.index.isin(event_dates)].abs()
        ordinary = ordinary_days.to_numpy()
        percentiles, p_values, sample_sizes = [], [], []
        for move in out[f"{tenor}_change_bp"].to_numpy(dtype=float):
            if not len(ordinary) or not np.isfinite(move):
                percentiles.append(np.nan)
                p_values.append(np.nan)
                sample_sizes.append(len(ordinary))
                continue
            null = rng.choice(ordinary, size=draws, replace=True)
            magnitude = abs(move)
            percentiles.append(float(np.mean(null <= magnitude) * 100))
            p_values.append(float((np.count_nonzero(null >= magnitude) + 1) / (draws + 1)))
            sample_sizes.append(len(ordinary))
        out[f"{tenor}_percentile"] = percentiles
        out[f"{tenor}_pvalue"] = p_values
        out[f"{tenor}_n"] = sample_sizes
        overall[tenor] = compare_with_nearby(
            pd.Series(out[f"{tenor}_change_bp"].to_numpy(dtype=float), index=event_dates),
            ordinary_days, draws=draws, seed=seed)
    out.attrs["overall"] = overall
    return out


def compare_with_nearby(events: pd.Series, ordinary: pd.Series, *, window: int = 60,
                        draws: int = 10_000, seed: int = 42) -> dict | None:
    """One test per tenor: is the average decision-day move bigger than a nearby ordinary day's?

    Decisions bunch in volatile spells (2008, 2022-23), so comparing them with every ordinary
    day would flatter the effect. Each decision is matched instead with ordinary days up to
    ``window`` trading days either side of it. Each draw picks one such day per decision; the
    p-value is the share of draws whose average absolute move is at least as large.
    ``events`` and ``ordinary`` hold moves indexed by date, ``ordinary`` sorted.
    """
    events, ordinary = events.dropna().abs(), ordinary.abs()
    if events.empty or ordinary.empty:
        return None
    rng = np.random.default_rng(seed)
    total, means = np.zeros(draws), []
    for day in events.index:
        at = ordinary.index.searchsorted(day)
        pool = ordinary.iloc[max(0, at - window):at + window].to_numpy()
        total += rng.choice(pool, size=draws, replace=True)
        means.append(pool.mean())
    mean = float(events.mean())
    return {
        "n": len(events),
        "mean": mean,
        "ordinary_mean": float(np.mean(means)),
        "pvalue": float((np.count_nonzero(total / len(events) >= mean - 1e-9) + 1) / (draws + 1)),
    }


def p_text(p_value: float) -> str:
    return "p < 0.001" if p_value < 0.001 else f"p = {p_value:.3f}" if p_value < 0.1 else f"p = {p_value:.2f}"


def format_test(percentile: float, p_value: float, n: int) -> str:
    """Format a move's null percentile, empirical p-value, and ordinary-day n."""
    if np.isnan(percentile):
        return "no ordinary days to compare"
    shown = f"{p_value:.4f}" if p_value >= 0.0001 else "<0.0001"
    return f"{ordinal(round(percentile))} pct, p={shown}, n={n}"
