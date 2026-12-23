"""The site must state what the model and the statistics releases actually say."""

from datetime import date

import pandas as pd
import pytest

from ycm import analysis, boe_days, preview, site
from ycm.preview import Series


@pytest.mark.parametrize("name, label, expected", [
    ("Unemployment rate", "2026 Sep", "Aug–Oct 2026"),        # ONS dates it to the middle month
    ("Pay growth (regular, 3m y/y)", "2026 Oct", "Aug–Oct 2026"),  # and pay to the last month
    ("Unemployment rate", "2026 Dec", "Nov 2026–Jan 2027"),
    ("CPI headline", "2026 Nov", "Nov 2026"),
])
def test_period_names_the_months_covered(name, label, expected):
    assert preview.period(Series(name, [(label, 4.7)])) == expected


def test_mpc_dates_are_shared_sorted_and_cover_2027():
    dates = preview.MPC_DATES
    assert boe_days.MPC_DATES is dates
    assert list(dates) == sorted(set(dates))
    assert [d for d in dates if d.year == 2027][0] == date(2027, 2, 4)
    assert sum(d.year == 2027 for d in dates) == 8


def test_future_mpc_dates_do_not_create_decisions():
    days = pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-18"])
    rate = pd.Series([4.0, 4.0, 4.0], index=days)
    gilts = pd.DataFrame({t: [4.0, 4.1, 4.1] for t in ("5y", "10y", "20y")}, index=days)
    assert list(boe_days.calculate_boe_days(rate, gilts)["date"]) == [pd.Timestamp("2026-12-17")]


def _us_html(monthly_model_frame):
    curve, spreads, monthly = monthly_model_frame
    model = analysis.recession_model(monthly)
    episodes = {n: analysis.inversion_episodes(spreads[n], monthly["usrec"], n) for n in spreads}
    return site.us_section(curve, spreads, monthly, episodes, model)


@pytest.fixture
def monthly_model_frame():
    months = pd.date_range("1960-01-01", "2026-11-01", freq="MS")
    phase = pd.Series(range(len(months)), index=months) % 96
    spread = 2.0 - 3.0 * (phase.between(60, 71)).astype(float)
    usrec = phase.between(72, 83).astype(float)
    usrec.loc["2022":] = 0.0
    monthly = pd.DataFrame({"gs10": 3.0 + spread, "tb3ms": 3.0, "usrec": usrec})
    days = pd.bdate_range("1976-01-01", "2026-12-18")
    s = spread.reindex(days, method="ffill") * 100
    spreads = pd.DataFrame({"2s10s": s, "3m10y": s, "ntfs": s})
    curve = pd.DataFrame({t: 4.0 for t in ("3m", "2y", "5y", "10y", "30y")}, index=days)
    return curve, spreads, monthly


def test_recession_odds_are_for_one_month_not_a_window(monthly_model_frame):
    body, tldr, _ = _us_html(monthly_model_frame)
    assert "in recession in November 2027" in tldr[0]
    assert "recession by" not in tldr[0]
    assert "within 12 months" not in body
    assert not any("within 12 months" in text for _, text in site.GLOSSARY)
