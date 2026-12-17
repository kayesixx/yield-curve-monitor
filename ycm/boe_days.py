"""UK gilt yield moves around changes to the Bank of England Bank Rate."""

from __future__ import annotations

import pandas as pd

from . import preview

GILT_COLUMNS = ("5y", "10y", "20y")
BOE_SERIES_NAMES = {
    "Bank Rate": "bank_rate",
    "Gilt 5y": "5y",
    "Gilt 10y": "10y",
    "Gilt 20y": "20y",
}


def calculate_boe_days(bank_rate: pd.Series, gilts: pd.DataFrame) -> pd.DataFrame:
    """Calculate gilt yield moves from the last observation before to the first after each decision."""
    bank_rate = bank_rate.dropna().copy()
    bank_rate.index = pd.to_datetime(bank_rate.index)
    bank_rate = bank_rate.sort_index()
    gilts = gilts.loc[:, list(GILT_COLUMNS)].dropna().copy()
    gilts.index = pd.to_datetime(gilts.index)
    gilts = gilts.sort_index()

    rows = []
    for i in range(1, len(bank_rate)):
        previous_rate, new_rate = bank_rate.iloc[i - 1], bank_rate.iloc[i]
        if new_rate == previous_rate:
            continue

        decision_date = bank_rate.index[i]
        before = gilts.loc[gilts.index < decision_date]
        after = gilts.loc[gilts.index > decision_date]
        if before.empty or after.empty:
            continue

        before_date, after_date = before.index[-1], after.index[0]
        change = (after.iloc[0] - before.iloc[-1]) * 100
        rows.append({
            "date": decision_date,
            "move_bp": (new_rate - previous_rate) * 100,
            "before_date": before_date,
            "after_date": after_date,
            "5y_change_bp": change["5y"],
            "10y_change_bp": change["10y"],
            "20y_change_bp": change["20y"],
            "5s20s_change_bp": change["20y"] - change["5y"],
        })

    columns = [
        "date", "move_bp", "before_date", "after_date", "5y_change_bp",
        "10y_change_bp", "20y_change_bp", "5s20s_change_bp",
    ]
    return (
        pd.DataFrame(rows, columns=columns)
        .sort_values("date", ascending=False)
        .reset_index(drop=True)
    )


def summarise(df: pd.DataFrame) -> list[str]:
    """Describe the latest five Bank Rate decisions and associated gilt moves."""
    latest = df.sort_values("date", ascending=False).head(5)
    summaries = []
    for _, row in latest.iterrows():
        move = row["move_bp"]
        decision = "hike" if move > 0 else "cut"
        curve = row["5s20s_change_bp"]
        if curve > 0:
            curve_summary = f"curve steepened {curve:g}bp"
        elif curve < 0:
            curve_summary = f"curve flattened {abs(curve):g}bp"
        else:
            curve_summary = "curve unchanged"
        summaries.append(
            f"{pd.Timestamp(row['date']):%Y-%m-%d}: {move:+g}bp {decision}, "
            f"5y {row['5y_change_bp']:+g}bp, 10y {row['10y_change_bp']:+g}bp, "
            f"20y {row['20y_change_bp']:+g}bp, {curve_summary}"
        )
    return summaries


def load(offline: bool = False) -> tuple[pd.Series, pd.DataFrame]:
    """Load Bank Rate and gilt yields via the BoE fetcher in ``preview``."""
    if offline:
        raise FileNotFoundError(
            "No cached BoE Bank Rate data is available; run once with network access first"
        )

    try:
        series = preview.boe()
    except Exception as exc:
        raise RuntimeError(f"Could not load BoE Bank Rate and gilt data: {exc}") from exc

    observations = {}
    for item in series:
        name = BOE_SERIES_NAMES.get(item.name)
        if name is None or not item.points:
            continue
        index, values = zip(*item.points)
        observations[name] = pd.Series(
            values, index=pd.to_datetime(index, dayfirst=True), dtype=float
        ).sort_index()

    missing = set(("bank_rate", *GILT_COLUMNS)) - observations.keys()
    if missing:
        names = ", ".join(sorted(missing))
        raise FileNotFoundError(f"BoE data is missing required series: {names}")

    bank_rate = observations["bank_rate"]
    gilts = pd.concat({column: observations[column] for column in GILT_COLUMNS}, axis=1)
    return bank_rate, gilts
