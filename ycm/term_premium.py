"""Kim-Wright 10-year term premium and expectations component."""

from __future__ import annotations

import pandas as pd

from . import data

TERM_PREMIUM_SERIES = "THREEFYTP10"
ZERO_COUPON_YIELD_SERIES = "THREEFY10"
START_DATE = pd.Timestamp("1990-01-01")


def calculate(term_premium: pd.Series, zero_coupon_yield: pd.Series) -> pd.DataFrame:
    """Align the FRED series and return term premium and expected short rates."""
    frame = pd.concat(
        [term_premium.rename("term_premium"),
         zero_coupon_yield.rename("zero_coupon_yield")],
        axis=1,
        join="inner",
    ).dropna()
    frame = frame.loc[frame.index >= START_DATE]
    frame["expectations"] = frame["zero_coupon_yield"] - frame["term_premium"]
    return frame[["term_premium", "expectations"]]


def load(**kwargs) -> pd.DataFrame:
    """Fetch and calculate the Kim-Wright term premium since 1990."""
    term_premium = data.fetch(TERM_PREMIUM_SERIES, **kwargs)
    zero_coupon_yield = data.fetch(ZERO_COUPON_YIELD_SERIES, **kwargs)
    return calculate(term_premium, zero_coupon_yield)


def summary(history: pd.DataFrame) -> dict:
    """Summarize latest levels, changes, and the term premium's historical rank."""
    history = history.dropna(subset=["term_premium", "expectations"])
    if history.empty:
        raise ValueError("No term-premium observations available since 1990")

    latest = history.iloc[-1]

    def change(column: str, observations: int) -> float | None:
        if len(history) <= observations:
            return None
        return round(float(latest[column] - history[column].iloc[-1 - observations]) * 100, 1)

    premium = history["term_premium"]
    return {
        "date": history.index[-1],
        "term_premium": round(float(latest["term_premium"]), 3),
        "expectations": round(float(latest["expectations"]), 3),
        "term_premium_1m_bp": change("term_premium", 21),
        "term_premium_1y_bp": change("term_premium", 252),
        "expectations_1m_bp": change("expectations", 21),
        "expectations_1y_bp": change("expectations", 252),
        "percentile": round(float((premium < latest["term_premium"]).mean() * 100), 1),
    }
