"""UK gilt yield moves around changes to the Bank of England Bank Rate."""

from __future__ import annotations

from datetime import date
from io import BytesIO

import pandas as pd

from . import analysis, preview, significance

GILT_COLUMNS = ("5y", "10y", "20y")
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
)


def calculate_boe_days(bank_rate: pd.Series, gilts: pd.DataFrame) -> pd.DataFrame:
    """Calculate gilt yield moves from the last observation before to the first after each decision."""
    bank_rate = bank_rate.dropna().copy()
    bank_rate.index = pd.to_datetime(bank_rate.index)
    bank_rate = bank_rate.sort_index()
    gilts = gilts.loc[:, list(GILT_COLUMNS)].dropna().copy()
    gilts.index = pd.to_datetime(gilts.index)
    gilts = gilts.sort_index()

    rate_changes = bank_rate.index[bank_rate.ne(bank_rate.shift())]
    decision_dates = sorted(set(rate_changes[1:]) | set(pd.to_datetime(MPC_DATES)))
    rows = []
    for decision_date in decision_dates:
        before_rates = bank_rate.loc[bank_rate.index < decision_date]
        after_rates = bank_rate.loc[bank_rate.index <= decision_date]
        if before_rates.empty or after_rates.empty:
            continue
        previous_rate, new_rate = before_rates.iloc[-1], after_rates.iloc[-1]

        before = gilts.loc[gilts.index < decision_date]
        after = gilts.loc[gilts.index >= decision_date]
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
    results = (
        pd.DataFrame(rows, columns=columns)
        .sort_values("date", ascending=False)
        .reset_index(drop=True)
    )
    return significance.add_ordinary_day_significance(results, gilts, GILT_COLUMNS)


def summarise(df: pd.DataFrame) -> list[str]:
    """Describe the latest five Bank Rate decisions and associated gilt moves."""
    latest = df.sort_values("date", ascending=False).head(5)
    summaries = []
    for _, row in latest.iterrows():
        move = row["move_bp"]
        decision = "hike" if move > 0 else "cut" if move < 0 else "hold"
        curve = row["5s20s_change_bp"]
        if curve > 0:
            curve_summary = f"curve steepened {curve:g}bp"
        elif curve < 0:
            curve_summary = f"curve flattened {abs(curve):g}bp"
        else:
            curve_summary = "curve unchanged"
        summaries.append(
            f"{pd.Timestamp(row['date']):%Y-%m-%d}: {move:+g}bp {decision}, "
            + ", ".join(
                f"{tenor} {row[f'{tenor}_change_bp']:+g}bp "
                f"({significance.format_test(row[f'{tenor}_percentile'], row[f'{tenor}_pvalue'], row[f'{tenor}_n'])})"
                for tenor in GILT_COLUMNS
            )
            + f", {curve_summary}"
        )
    return summaries


def gilt_regime(gilts: pd.DataFrame, days: int) -> tuple[dict | None, str]:
    """Classify the UK 2s10s move, falling back transparently to available 5s10s data."""
    short = "2y" if "2y" in gilts else "5y"
    return analysis.curve_regime(gilts, days, short=short, long="10y"), short


def load(offline: bool = False) -> tuple[pd.Series, pd.DataFrame]:
    """Load Bank Rate and gilt yields since 2008 via the BoE fetcher in ``preview``."""
    if offline:
        raise FileNotFoundError(
            "No cached long-history BoE Bank Rate data is available; run once with network access first"
        )

    try:
        raw = preview._get(preview.BOE.format(
            start=date(2008, 1, 1).strftime("%d/%b/%Y"),
            codes=",".join(preview.BOE_SERIES),
        ))
    except Exception as exc:
        raise RuntimeError(f"Could not load BoE Bank Rate and gilt data: {exc}") from exc

    data = pd.read_csv(BytesIO(raw), index_col=0, na_values=".")
    missing = set(preview.BOE_SERIES) - set(data.columns)
    if missing:
        raise FileNotFoundError(f"BoE data is missing required series: {', '.join(sorted(missing))}")

    data = data.loc[:, list(preview.BOE_SERIES)].apply(pd.to_numeric, errors="coerce")
    data.index = pd.to_datetime(data.index, dayfirst=True)
    data = data.sort_index()
    bank_rate = data["IUDBEDR"].dropna()
    gilts = data[["IUDSNZC", "IUDMNZC", "IUDLNZC"]].rename(
        columns={"IUDSNZC": "5y", "IUDMNZC": "10y", "IUDLNZC": "20y"}
    )
    return bank_rate, gilts
