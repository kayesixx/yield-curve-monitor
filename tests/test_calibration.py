from types import SimpleNamespace

import pandas as pd

from ycm import analysis


def test_calibration_matches_odds_with_what_happened_later():
    months = pd.date_range("1985-01-01", periods=6, freq="MS")
    model = SimpleNamespace(horizon=2, data=pd.DataFrame(
        {"prob_realtime": [0.05, 0.15, 0.30, 1.0, 0.9, 0.9]}, index=months))
    usrec = pd.Series([0, 0, 0, 1, 1, 0], index=months, dtype=float)

    rows = analysis.calibration(model, usrec)

    # The last two months are left out: their outcome isn't known yet.
    assert [r["months"] for r in rows] == [1, 1, 2]
    assert [r["share"] for r in rows] == [0.0, 1.0, 0.5]


def test_calibration_with_an_empty_range():
    months = pd.date_range("1985-01-01", periods=3, freq="MS")
    model = SimpleNamespace(horizon=1, data=pd.DataFrame({"prob_realtime": [0.05] * 3}, index=months))
    rows = analysis.calibration(model, pd.Series(0.0, index=months))
    assert [r["share"] for r in rows] == [0.0, None, None]
