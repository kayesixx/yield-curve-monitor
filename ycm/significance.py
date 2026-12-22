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

    for tenor in tenors:
        daily_moves = yields[tenor].dropna().sort_index().diff().dropna().mul(100)
        daily_moves.index = pd.to_datetime(daily_moves.index).normalize()
        if len(event_dates):  # same era only: 1980s volatility would swamp recent decisions
            daily_moves = daily_moves.loc[daily_moves.index >= event_dates.min()]
        ordinary = daily_moves.loc[~daily_moves.index.isin(event_dates)].abs().to_numpy()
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
    return out


def format_test(percentile: float, p_value: float, n: int) -> str:
    """Format a move's null percentile, empirical p-value, and ordinary-day n."""
    if np.isnan(percentile):
        return "no ordinary days to compare"
    p_text = f"{p_value:.4f}" if p_value >= 0.0001 else "<0.0001"
    return f"{ordinal(round(percentile))} pct, p={p_text}, n={n}"
