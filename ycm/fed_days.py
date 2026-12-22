"""Treasury yield moves around changes to the Fed's target range."""

from __future__ import annotations

import pandas as pd

from . import data, significance


# FRED's DFEDTARU changes the day after the announcement, except for these two hikes,
# which it records on the announcement day itself.
SAME_DAY_CHANGES = frozenset({pd.Timestamp("2015-12-16"), pd.Timestamp("2016-12-14")})


def calculate_fed_days(target_upper: pd.Series, yields: pd.DataFrame) -> pd.DataFrame:
    """Calculate yield changes from the prior close through the announcement-day close."""
    target_upper = target_upper.dropna().sort_index()
    yields = yields[["2y", "10y"]].dropna().sort_index()
    decisions = target_upper[target_upper.ne(target_upper.shift())].iloc[1:]
    rows = []

    for effective_date, new_rate in decisions.items():
        previous_rate = target_upper.loc[:effective_date].iloc[-2]
        if effective_date in SAME_DAY_CHANGES:
            announcement_date = effective_date
            effective_date += pd.Timedelta(days=1)
        else:
            announcement_date = effective_date - pd.Timedelta(days=1)
        before = yields.loc[yields.index < announcement_date]
        after = yields.loc[yields.index >= announcement_date]
        if before.empty or after.empty:
            continue

        before_date, after_date = before.index[-1], after.index[0]
        before_yields, after_yields = before.iloc[-1], after.iloc[0]
        change = (after_yields - before_yields) * 100
        rows.append({
            "date": announcement_date,
            "effective_date": effective_date,
            "move_bp": (new_rate - previous_rate) * 100,
            "before_date": before_date,
            "after_date": after_date,
            "2y_change_bp": change["2y"],
            "10y_change_bp": change["10y"],
            "2s10s_change_bp": change["10y"] - change["2y"],
        })

    columns = [
        "date", "effective_date", "move_bp", "before_date", "after_date",
        "2y_change_bp", "10y_change_bp", "2s10s_change_bp",
    ]
    results = (
        pd.DataFrame(rows, columns=columns)
        .sort_values("date", ascending=False)
        .reset_index(drop=True)
    )
    return significance.add_ordinary_day_significance(results, yields, ("2y", "10y"))


def fetch_fed_days(offline: bool = False, max_age_hours: float = 12) -> pd.DataFrame:
    """Fetch cached FRED series and calculate decision-day yield moves."""
    series_ids = ["DFEDTARU", "DGS2", "DGS10"]
    fetched = data.fetch_many(series_ids, offline=offline, max_age_hours=max_age_hours)
    yields = pd.DataFrame({"2y": fetched["DGS2"], "10y": fetched["DGS10"]})
    return calculate_fed_days(fetched["DFEDTARU"], yields)


def summary_line(results: pd.DataFrame) -> str:
    """Summarize average 2-year and 2s10s moves for hikes and cuts."""
    summaries = []
    for label, direction in (("hikes", results["move_bp"] > 0),
                             ("cuts", results["move_bp"] < 0)):
        subset = results.loc[direction]
        if subset.empty:
            summaries.append(f"{label}: no decisions")
        else:
            summaries.append(
                f"{label}: 2y {subset['2y_change_bp'].mean():+.1f} bp, "
                f"2s10s {subset['2s10s_change_bp'].mean():+.1f} bp"
            )
    return "Average yield moves — " + "; ".join(summaries) + "."


def markdown_report(results: pd.DataFrame) -> str:
    """Render decisions, ordinary-day comparisons, and average hike/cut moves."""
    columns = [
        ("date", "Announcement date"),
        ("effective_date", "Effective date"),
        ("move_bp", "Rate move (bp)"),
        ("before_date", "Before"),
        ("after_date", "After"),
        ("2y_change_bp", "2y change (bp)"),
        ("2y_percentile", "2y percentile"),
        ("2y_pvalue", "2y p-value"),
        ("2y_n", "2y ordinary n"),
        ("10y_change_bp", "10y change (bp)"),
        ("10y_percentile", "10y percentile"),
        ("10y_pvalue", "10y p-value"),
        ("10y_n", "10y ordinary n"),
        ("2s10s_change_bp", "2s10s change (bp)"),
    ]
    lines = [
        "| " + " | ".join(title for _, title in columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for _, row in results.iterrows():
        values = []
        for key, _ in columns:
            value = row[key]
            if key.endswith("_date") or key == "date":
                values.append(pd.Timestamp(value).strftime("%Y-%m-%d"))
            elif key.endswith("_pvalue"):
                values.append(f"{value:.4f}")
            elif key.endswith("_percentile"):
                values.append(f"{value:.0f}")
            elif key.endswith("_n"):
                values.append(str(int(value)))
            else:
                values.append(f"{value:+.1f}")
        lines.append("| " + " | ".join(values) + " |")
    lines.extend([
        "",
        "Window is announcement-day close versus the prior close; daily data means it "
        "includes other news that day.",
        "Percentiles and two-sided empirical p-values compare absolute moves with 10,000 "
        "resamples of ordinary business-day moves for the same tenor since the first decision listed; n is the number of "
        "ordinary daily moves. Many tests are being run, so a few low p-values are expected by chance.",
        "",
        summary_line(results),
        "",
    ])
    return "\n".join(lines)
